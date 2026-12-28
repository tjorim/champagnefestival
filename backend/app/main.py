"""FastAPI application entry point."""

import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from fastmcp.utilities.lifespan import combine_lifespans
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import settings
from app.core.errors import handle_http_exception, handle_unhandled_exception, handle_validation_error
from app.core.forwarded_proto import ForwardedProtoMiddleware
from app.core.logging import LOG_FORMAT
from app.core.request_limits import RateLimitHeadersMiddleware
from app.db.session import create_tables
from app.mcp.capabilities import MCP_CAPABILITY_CONTRACT_VERSION, get_mcp_capabilities
from app.mcp.server import build_keycloak_auth, create_mcp_server
from app.middleware.request_id import RequestIdMiddleware
from app.middleware.request_timing import RequestTimingMiddleware
from app.middleware.setup import (
    GeneralRateLimiter,
    GeneralRateLimitExceeded,
    add_cors_middleware,
    add_trusted_host_middleware,
)
from app.routers import (
    announcements,
    areas,
    audit,
    auth,
    check_in,
    composer,
    contact,
    content_pages,
    edition_artwork,
    editions,
    email_categories,
    email_consent,
    event_categories,
    events,
    faq,
    health,
    integration_clients,
    layouts,
    live,
    me,
    member_mail,
    members,
    my_organizations,
    news,
    news_images,
    organization_logos,
    organizations,
    outbox,
    people,
    photo_album_files,
    photo_albums,
    policies,
    poll_options,
    poll_questions,
    press_kit,
    product_categories,
    products,
    public_pages,
    push,
    registrations,
    rooms,
    signage,
    signage_video,
    stamp_cards,
    table_types,
    tables,
    venue_plan,
    venues,
    visitor_auth,
    volunteer_ops,
    volunteer_self,
    volunteers,
    waitlist,
)
from app.routers import (
    settings as settings_router,
)
from app.schemas import McpCapabilitiesOut
from app.services.errors import ApiHTTPException
from app.services.live.listener import pg_live_listener
from app.services.live.render_cache_listener import pg_render_cache_listener
from app.version import APP_VERSION

# Configure logging before any other module uses a logger.
logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
logger = logging.getLogger(__name__)

_mcp = create_mcp_server(auth=build_keycloak_auth()) if settings.mcp_resource_url else None
_mcp_app = _mcp.http_app(path="/", stateless_http=True) if _mcp is not None else None


if settings.sentry_dsn:
    try:
        import sentry_sdk  # ty: ignore[import-not-found]

        sentry_sdk.init(
            dsn=settings.sentry_dsn,
            environment=settings.environment,
            traces_sample_rate=settings.sentry_traces_sample_rate,
        )
        logger.info(
            "✓ Sentry error tracking initialized (traces_sample_rate=%s)",
            settings.sentry_traces_sample_rate,
        )
    except ImportError:
        logger.warning("SENTRY_DSN configured but sentry-sdk is not installed — install sentry-sdk[fastapi]")


async def _ensure_content_pages() -> None:
    """Start History and Practical information as unpublished drafts when the database has no row for them yet
    (migration 025 seeds them on PostgreSQL; a SQLite development instance has no migration)."""
    from app.db.session import async_session_factory
    from app.services import content_pages_service

    async with async_session_factory() as db:
        await content_pages_service.ensure_pages(db)


@asynccontextmanager
async def _app_lifespan(app: FastAPI) -> AsyncGenerator[None]:
    # Startup
    logger.info("=" * 60)
    logger.info("Champagnefestival API — starting up")
    logger.info("=" * 60)

    settings.log_configuration()

    try:
        await create_tables()
        logger.info("✓ Database tables verified / created")
        await _ensure_content_pages()
    except Exception as exc:
        logger.error(f"❌ Database initialisation failed: {exc}")
        raise

    # LISTEN/NOTIFY is PostgreSQL only. A SQLite dev instance (see app.db.sqlite_compat) has no
    # live-update stream and no proactive render-cache invalidation.
    listen = not settings.database_url.startswith("sqlite")

    # Cross-worker live-update fan-out. start() logs connection failures; a failed
    # LISTEN connection degrades to no live-update delivery, not a startup crash.
    if listen:
        await pg_live_listener.start(settings.database_url)

    # Proactive render-cache invalidation for GET / and GET /privacy
    # uses a separate
    # channel/connection from the live bus above, not a second consumer of it.
    if listen:
        await pg_render_cache_listener.start(settings.database_url)

    logger.info("=" * 60)
    logger.info("Startup complete — server ready to accept connections")
    logger.info("=" * 60)

    from app.db.session import async_session_factory
    from app.services.signage_video import run as reconcile_video

    video_task = asyncio.create_task(reconcile_video(async_session_factory))
    try:
        yield
    finally:
        video_task.cancel()
        with suppress(asyncio.CancelledError):
            await video_task

    # Shutdown
    logger.info("Champagnefestival API shutting down...")
    if listen:
        await pg_live_listener.stop()
        await pg_render_cache_listener.stop()


lifespan = combine_lifespans(_app_lifespan, _mcp_app.lifespan) if _mcp_app is not None else _app_lifespan

# The gallery's photos are many small files per page view (a page can show dozens), so they would exhaust
# the per-visitor allowance of the API on their own; they are cached for an hour and cheap to serve (#1807).
general_rate_limiter = GeneralRateLimiter(
    settings,
    exempt_routes=(check_in.lookup_check_in, check_in.check_in_registration, photo_album_files.get_album_photo),
)


def operation_id(route: APIRoute) -> str:
    """The OpenAPI operation ID is the route's name: its handler, or ``name=`` when one handler serves two routes.

    Paths, prefixes, tags and modules are left out, so moving a route keeps its ID (``tests/test_operation_ids.py``).
    """
    return route.name


app = FastAPI(
    dependencies=[Depends(general_rate_limiter)],
    title="Champagnefestival API",
    version=APP_VERSION,
    description=(
        "Backend for the VIP reservation and check-in system. "
        "See the /docs endpoint for the interactive OpenAPI explorer."
    ),
    lifespan=lifespan,
    generate_unique_id_function=operation_id,
)

add_cors_middleware(app, settings, mcp_enabled=_mcp_app is not None)
app.state.limiter = general_rate_limiter
app.add_middleware(RateLimitHeadersMiddleware, owner=app, check_before_body=general_rate_limiter)


@app.exception_handler(GeneralRateLimitExceeded)
async def general_rate_limit_exceeded(request: Request, exc: GeneralRateLimitExceeded) -> JSONResponse:
    message = f"Rate limit exceeded: {exc.detail}"
    # ``error`` is what existing clients read; ``detail`` and ``code`` make the body the shared error shape.
    return JSONResponse(
        {"error": message, "detail": message, "code": "rate_limited"},
        status_code=429,
        headers={**exc.rate_headers, "Cache-Control": "no-store"},
    )


# Request id, access log and metrics middleware is registered next-to-last so it is close to
# outermost and captures every request, including those short-circuited by CORS, rate
# limiting, or OIDC auth.
app.add_middleware(RequestIdMiddleware)

# Sets Server-Timing and logs slow requests by route template (apps#246); it
# wraps everything except the two registrations below.
app.add_middleware(RequestTimingMiddleware)

# Host header validation rejects requests with an unrecognised Host before any
# middleware registered above runs.
add_trusted_host_middleware(app, settings)

# Registered last so it is outermost: redirects (the Host validation's included),
# mounted apps and url_for all see the public scheme.
app.add_middleware(ForwardedProtoMiddleware, trusted_proxy=settings.rate_limit_trusted_proxy_ip)


# Postgres SQLSTATE codes worth naming, each with a stable ``code`` clients can translate. The catch-all used to
# describe every constraint failure as a foreign-key problem, which sent admins looking for related records after what
# was really a duplicate value.
_INTEGRITY_ERRORS = {
    "23502": (
        "required_field_missing",
        "Cannot complete this operation because a required field is missing.",
    ),
    "23503": (
        "related_records_exist",
        "Cannot complete this operation because related records exist.",
    ),
    "23505": (
        "duplicate_value",
        "Cannot complete this operation because another record already uses one of these values.",
    ),
    "23514": (
        "constraint_violation",
        "Cannot complete this operation because a value fails a database constraint.",
    ),
}
_INTEGRITY_FALLBACK = (
    "constraint_violation",
    "Cannot complete this operation because it violates a database constraint.",
)


@app.exception_handler(IntegrityError)
async def integrity_error_handler(request: Request, exc: IntegrityError) -> JSONResponse:
    # The asyncpg dialect copies the driver's SQLSTATE onto the wrapped error as
    # both pgcode and sqlstate; psycopg only sets pgcode.
    sqlstate = getattr(exc.orig, "pgcode", None) or getattr(exc.orig, "sqlstate", None)
    # Log the route template, never the raw path: a path can carry a credential (an access or check-in token).
    route = getattr(request.scope.get("route"), "path", None)
    logger.warning(
        "IntegrityError (%s) on %s: %s",
        sqlstate or "no sqlstate",
        route if isinstance(route, str) else "unmatched",
        exc.orig,
    )
    code, detail = _INTEGRITY_ERRORS.get(sqlstate or "", _INTEGRITY_FALLBACK)
    return JSONResponse(status_code=409, content={"detail": detail, "code": code})


@app.exception_handler(ApiHTTPException)
async def api_http_exception_handler(request: Request, exc: ApiHTTPException) -> JSONResponse:
    """Render ``{"detail", "code"}``: the code is what clients translate (see ApiHTTPException)."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "code": exc.code},
        headers=exc.headers,
    )


# A framework or dependency ``HTTPException`` (unknown route, wrong method, a bare 401/403) keeps its detail and headers
# and gains a stable code; ``ApiHTTPException`` above and the rate limiter keep theirs (the most specific handler wins).
app.add_exception_handler(StarletteHTTPException, handle_http_exception)
# A 422 keeps FastAPI's ``detail`` list (``type``, ``loc``, ``msg``) without the submitted ``input`` and ``ctx``.
app.add_exception_handler(RequestValidationError, handle_validation_error)
# An exception nothing answered gets the JSON 500 (``RequestIdMiddleware`` builds the same body for what is raised below
# it); Starlette's outermost middleware calls this one for what is raised outside it.
app.add_exception_handler(Exception, handle_unhandled_exception)

app.include_router(registrations.router)
app.include_router(announcements.router)
app.include_router(signage_video.router)
app.include_router(signage.router)
app.include_router(signage.assets_router)
app.include_router(auth.router)
app.include_router(audit.router)
app.include_router(members.router)
app.include_router(email_categories.router)
app.include_router(email_consent.router)
app.include_router(member_mail.router)
app.include_router(event_categories.router)
app.include_router(product_categories.router)
app.include_router(events.router)
app.include_router(stamp_cards.router)
app.include_router(check_in.router)
app.include_router(composer.router)
app.include_router(contact.router)
app.include_router(waitlist.router)
app.include_router(outbox.router)
app.include_router(tables.router)
app.include_router(table_types.router)
app.include_router(venues.router)
app.include_router(rooms.router)
app.include_router(layouts.router)
app.include_router(organizations.router)
app.include_router(organization_logos.router)
app.include_router(edition_artwork.router)
app.include_router(editions.router)
app.include_router(people.router)
app.include_router(products.router)
app.include_router(poll_options.router)
app.include_router(poll_questions.router)
app.include_router(push.router)
app.include_router(volunteers.router)
app.include_router(volunteer_ops.router)
app.include_router(volunteer_self.router)
app.include_router(areas.router)
app.include_router(venue_plan.router)
app.include_router(me.router)
app.include_router(me.pebble_router)
app.include_router(visitor_auth.router)
app.include_router(my_organizations.router)
app.include_router(live.router)
app.include_router(health.router)
app.include_router(faq.router)
app.include_router(news.router)
app.include_router(news_images.router)
app.include_router(press_kit.router)
app.include_router(photo_albums.router)
app.include_router(photo_album_files.router)
app.include_router(content_pages.router)
app.include_router(policies.router)
app.include_router(settings_router.router)
app.include_router(public_pages.router)
app.include_router(integration_clients.router)


@app.get("/api/mcp/capabilities", response_model=McpCapabilitiesOut)
async def get_mcp_capability_manifest() -> dict[str, object]:
    """Public capabilities manifest for the MCP server (issue #807).

    Reports whether the MCP server is mounted and, when it is, the live
    registered tool set with each tool's required role tier — generated
    directly from the local provider so it can never drift from what's
    actually registered (see ``app.mcp.capabilities.get_mcp_capabilities``).
    """
    if _mcp is None:
        return {
            "contract_version": MCP_CAPABILITY_CONTRACT_VERSION,
            "enabled": False,
            "mount_path": "/mcp",
            "version": None,
            "tools": [],
            "resources": [],
            "prompts": [],
        }
    manifest = await get_mcp_capabilities(_mcp)
    return {"enabled": True, "mount_path": "/mcp", "version": _mcp.version, **manifest}


if _mcp_app is not None:
    app.mount("/mcp", _mcp_app)
    logger.info("✓ MCP server mounted at /mcp")
