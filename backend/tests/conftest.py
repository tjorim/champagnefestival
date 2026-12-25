"""Shared pytest fixtures for backend integration tests."""

from __future__ import annotations

import os

import pytest
from fastapi import Request
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

import app.core.ratelimit as ratelimit_module
import app.services.public_page_document as public_page_document_module
from app.core.auth import get_actor_id, get_current_claims, require_admin, require_volunteer
from app.db import sqlite_compat
from app.db.base import Base
from app.db.member_email_index import POSTGRES_MEMBER_EMAIL_STATEMENTS, SQLITE_MEMBER_EMAIL_STATEMENTS
from app.db.operational_search import (
    OPERATIONAL_SEARCH_SCHEMA_STATEMENTS,
    OPERATIONAL_SEARCH_SQLITE_STATEMENTS,
)
from app.db.payment_ledger import PAYMENT_LEDGER_SCHEMA_STATEMENTS
from app.db.session import get_db
from app.main import app
from app.models import EmailCategory, EventCategory, ProductCategory
from app.services.email_categories_service import DEFAULT_EMAIL_CATEGORIES
from app.services.public_render_cache import public_render_cache
from app.services.users_service import get_or_create_user
from app.services.visitor_session import get_current_user, get_current_user_with_claims

TEST_DATABASE_URL = os.environ["TEST_DATABASE_URL"]  # set by backend/conftest.py
IS_SQLITE = TEST_DATABASE_URL.startswith("sqlite")

# Fake claims injected by the `volunteer_client` and `me_client` fixtures.
VOLUNTEER_CLAIMS = {"sub": "vol-sub", "realm_access": {"roles": ["volunteer"]}}
VISITOR_CLAIMS = {"sub": "visitor-sub", "realm_access": {"roles": ["visitor"]}}
ADMIN_HEADERS = {"Authorization": "Bearer admin-token"}


@pytest.fixture(autouse=True)
def reset_rate_limiter(monkeypatch):
    """Reset the in-memory rate limiter before every test for isolation."""
    monkeypatch.setattr(ratelimit_module, "_rate_limit_buckets", {})


@pytest.fixture(autouse=True)
def reset_general_rate_limiter():
    """Reset the general rate limiter's storage before every test for isolation."""
    app.state.limiter.reset()


@pytest.fixture(autouse=True)
def reset_public_render_cache():
    """Reset the #992 render cache and shell-file cache before every test.

    Both are process-global singletons (see app.services.public_render_cache
    and app.services.public_page_document._shell_cache); without a reset, a test that
    changes settings.frontend_dist_path or seeds different FAQ/edition data
    could see another test's cached render instead of its own.
    """
    # `invalidate()` keeps the stale values as last-known-good, which a later test
    # with a missing shell would be served instead of its own 404.
    public_render_cache.clear()
    public_page_document_module._shell_cache._content = None
    public_page_document_module._shell_cache._mtime = None


def _assert_test_database_url(url: str) -> None:
    """Raise RuntimeError if *url* does not look like a safe test database.

    We require the database name to contain the word "test" OR the host to be
    localhost/127.0.0.1 — as a last-resort guard against accidentally running
    drop_all() against a production database.
    """
    from sqlalchemy.engine.url import make_url

    parsed = make_url(url)
    host = (parsed.host or "").lower()
    dbname = (parsed.database or "").lower()

    is_local = host in ("localhost", "127.0.0.1", "::1")
    is_test_db = "test" in dbname
    if not (is_local or is_test_db):
        raise RuntimeError(
            f"TEST_DATABASE_URL ({url!r}) does not appear to be a safe test database. "
            "The host must be localhost or the database name must contain 'test'. "
            "Refusing to run drop_all() to protect production data."
        )


@pytest.fixture(scope="session")
async def engine():
    """Session-scoped engine: create schema once, drop after all tests."""
    _assert_test_database_url(TEST_DATABASE_URL)
    _engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    if IS_SQLITE:
        sqlite_compat.configure_engine(_engine)
        sqlite_compat.prepare_metadata(Base.metadata)
    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        if not IS_SQLITE:
            # A migrated database has these from revision 000; an xdist worker's own database starts empty.
            for extension in ("unaccent", "pg_trgm", "fuzzystrmatch"):
                await conn.execute(text(f"CREATE EXTENSION IF NOT EXISTS {extension}"))
        await conn.run_sync(Base.metadata.create_all)
        for statement in SQLITE_MEMBER_EMAIL_STATEMENTS if IS_SQLITE else POSTGRES_MEMBER_EMAIL_STATEMENTS:
            await conn.execute(text(statement))
        if IS_SQLITE:
            for statement in OPERATIONAL_SEARCH_SQLITE_STATEMENTS:
                await conn.execute(text(statement))
        else:
            for statement in OPERATIONAL_SEARCH_SCHEMA_STATEMENTS:
                await conn.execute(text(statement))
            for statement in PAYMENT_LEDGER_SCHEMA_STATEMENTS:
                await conn.execute(text(statement))
    yield _engine
    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await _engine.dispose()


@pytest.fixture(scope="session", autouse=True)
async def pg_live_listener(engine):
    """Run the real cross-worker LISTEN relay for the whole test session.

    Mutation routes only call ``notify_live_event`` (a transactional Postgres
    NOTIFY) now, never ``live_bus.publish`` directly (#932) — tests that
    subscribe to ``live_bus`` need this listener actually running to see
    anything, the same way it runs in production via ``app.main``'s lifespan.
    ``ASGITransport`` (used by the ``client`` fixture) never invokes that
    lifespan, so it's started here instead, once per test session.
    """
    if IS_SQLITE:  # LISTEN/NOTIFY is PostgreSQL only
        yield
        return
    from app.services.live.listener import pg_live_listener as listener

    await listener.start(TEST_DATABASE_URL)
    yield
    await listener.stop()


@pytest.fixture(scope="session", autouse=True)
async def pg_render_cache_listener(engine):
    """Run the real #992 render-cache invalidation LISTEN relay for the whole
    test session — same rationale as ``pg_live_listener`` above."""
    if IS_SQLITE:
        yield
        return
    from app.services.live.render_cache_listener import pg_render_cache_listener as listener

    await listener.start(TEST_DATABASE_URL)
    yield
    await listener.stop()


DEFAULT_TEST_CATEGORIES = {
    key: key.capitalize()
    for key in ("tasting", "vip", "party", "breakfast", "exchange", "general", "ceremony", "social", "other")
}


DEFAULT_TEST_PRODUCT_CATEGORIES = {"champagne": "Champagne", "food": "Food", "other": "Other"}


@pytest.fixture()
async def db_session(engine):
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        # The categories every installation starts with (migration 006 seeds the same keys).
        for model, rows in (
            (EventCategory, [{"key": key, "label_nl": label} for key, label in DEFAULT_TEST_CATEGORIES.items()]),
            (
                ProductCategory,
                [{"key": key, "label_nl": label} for key, label in DEFAULT_TEST_PRODUCT_CATEGORIES.items()],
            ),
            (EmailCategory, [dict(category) for category in DEFAULT_EMAIL_CATEGORIES]),
        ):
            # An upsert: a test that writes through its own session can leave a category behind.
            statement = (sqlite.insert if IS_SQLITE else postgresql.insert)(model)
            updates = {name: statement.excluded[name] for name in rows[0] if name != "key"}
            await session.execute(statement.on_conflict_do_update(index_elements=["key"], set_=updates), rows)
        await session.commit()
        yield session
    async with engine.begin() as conn:
        # Opt this transaction out of the payment_transactions append-only
        # trigger (#1019) — this blanket between-test cleanup is exactly the
        # administrative exception that trigger's bypass exists for.
        tables = reversed(Base.metadata.sorted_tables)
        if IS_SQLITE:
            for table in tables:
                await conn.execute(table.delete())
        else:
            await conn.execute(text("SET LOCAL champagnefestival.allow_ledger_mutation = 'on'"))
            # One round trip instead of one per table: this runs after every test.
            deletes = " ".join(f'DELETE FROM "{table.name}";' for table in tables)
            await conn.execute(text(f"DO $$ BEGIN {deletes} END $$"))


@pytest.fixture()
async def client(db_session):
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[require_admin] = lambda: None
    app.dependency_overrides[require_volunteer] = lambda: None
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
async def unauth_client(db_session):
    """Client that simulates unauthenticated requests.

    ``require_admin`` is overridden with a function that always raises 401,
    mimicking what it does for a request with a missing or invalid OIDC
    Bearer token.  Use this fixture in tests that verify endpoints reject
    unauthenticated access.
    """
    from fastapi import HTTPException

    async def override_get_db():
        yield db_session

    def reject() -> None:
        raise HTTPException(status_code=401, detail="Not authenticated")

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[require_admin] = reject
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
async def forbidden_client(db_session):
    """Client that simulates a session without the admin role.

    ``require_admin`` is overridden with a function that always raises 403,
    mimicking what it does when the token is valid but its
    ``realm_access.roles`` claim lacks ``admin``.  Use this fixture in
    tests that verify endpoints reject non-admin sessions.
    """
    from fastapi import HTTPException

    async def override_get_db():
        yield db_session

    def reject() -> None:
        raise HTTPException(status_code=403, detail="Forbidden")

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[require_admin] = reject
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
async def volunteer_client(db_session):
    """Client that simulates a volunteer (has the ``volunteer`` role).

    Both ``require_volunteer`` and ``require_admin`` are overridden so that
    volunteer-accessible endpoints pass while admin-only endpoints still raise 403.
    """
    from fastapi import HTTPException

    async def override_get_db():
        yield db_session

    def reject_admin() -> None:
        raise HTTPException(status_code=403, detail="Forbidden")

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[require_volunteer] = lambda: None
    app.dependency_overrides[require_admin] = reject_admin
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def volunteer_client_as(db_session):
    """Factory for a volunteer-role client acting as a specific OIDC subject.

    ``volunteer_client`` leaves every request's actor as "anonymous" —
    ``require_volunteer`` is overridden to skip real token decoding, so
    ``request.state.user_id`` (what ``get_actor_id`` reads) never gets set.
    This overrides ``get_actor_id`` directly instead, so tests can exercise
    #1006's per-subject identity linking (e.g. two different volunteer
    sessions racing to claim the same record). Defaults to
    ``VOLUNTEER_CLAIMS["sub"]`` when no subject is given.
    """
    from contextlib import asynccontextmanager

    from fastapi import HTTPException

    async def override_get_db():
        yield db_session

    def reject_admin() -> None:
        raise HTTPException(status_code=403, detail="Forbidden")

    def actor_from_test_subject_header(request: Request) -> str:
        # Reads the per-request header set below instead of a closure
        # variable captured at `_make()` call time — `app.dependency_overrides`
        # is a single global dict, so a closure-captured subject would let a
        # second, overlapping `volunteer_client_as` context silently replace
        # the first's override and misattribute its requests (this is what
        # makes testing two concurrent volunteer sessions possible at all).
        return request.headers.get("X-Test-Subject", str(VOLUNTEER_CLAIMS["sub"]))

    @asynccontextmanager
    async def _make(subject: str = str(VOLUNTEER_CLAIMS["sub"])):
        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[require_volunteer] = lambda: None
        app.dependency_overrides[require_admin] = reject_admin
        app.dependency_overrides[get_actor_id] = actor_from_test_subject_header
        transport = ASGITransport(app=app)
        try:
            async with AsyncClient(
                transport=transport, base_url="http://test", headers={"X-Test-Subject": subject}
            ) as c:
                yield c
        finally:
            app.dependency_overrides.clear()

    return _make


@pytest.fixture()
async def me_client(db_session):
    """Client that simulates an authenticated (OIDC) visitor for ``/api/me/*`` endpoints.

    ``get_current_claims`` is overridden for the still-OIDC-only handlers
    (Pebble token, account deletion); ``app.services.visitor_session.get_current_user`` and ``get_current_user_with_claims``
    are overridden for the dual-mode handlers (#953) so all resolve to the
    same OIDC-backed ``User`` without a real OIDC provider.
    """

    async def override_get_db():
        yield db_session

    async def override_get_current_user():
        return await get_or_create_user(db_session, str(VISITOR_CLAIMS["sub"]))

    async def override_get_current_user_with_claims():
        return await override_get_current_user(), VISITOR_CLAIMS

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_claims] = lambda: VISITOR_CLAIMS
    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[get_current_user_with_claims] = override_get_current_user_with_claims
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()
