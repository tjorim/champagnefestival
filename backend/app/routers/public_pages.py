"""Read-only public page render routes and `sitemap.xml`, generated from the page registry (#1801).

The routes are built from `PUBLIC_PAGES` (`app.services.public_page_defs`) when this module is
imported: each page answers its own slug in every locale and redirects the slugs of the other
locales to it. Adding a page to the registry adds its routes; nothing here changes. Every route
answers `HEAD` like `GET`: the proxy sends both here, and the server drops the body of a `HEAD`.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.services.errors import NotFoundError
from app.services.public_page_defs import PUBLIC_PAGES
from app.services.public_page_document import render_document
from app.services.public_page_registry import PageRoute, PublicPage, page_path, page_routes
from app.services.public_render_cache import public_render_cache
from app.services.public_sitemap import render_sitemap

logger = logging.getLogger(__name__)


class XmlResponse(Response):
    media_type = "application/xml"


HTML_CACHE_CONTROL = "public, max-age=60"
REDIRECT_CACHE_CONTROL = "public, max-age=3600"
#: FastAPI does not add `HEAD` to a `GET` route by itself.
METHODS = ["GET", "HEAD"]


def _handler(route: PageRoute):
    page, locale = route.page, route.locale

    async def serve(request: Request, db: AsyncSession = Depends(get_db)) -> Response:
        params = {name: str(value) for name, value in request.path_params.items()}
        if route.redirect:
            target = page_path(page, locale, params)
            if request.url.query:
                target += f"?{request.url.query}"
            return RedirectResponse(target, status_code=301, headers={"Cache-Control": REDIRECT_CACHE_CONTROL})
        key = f"{page.key}:{locale}:{sorted(params.items())}"
        try:
            html_out = await public_render_cache.get_or_render(
                key, lambda: render_document(db, page, locale=locale, params=params)
            )
        except NotFoundError:
            return PlainTextResponse("Not Found", status_code=404)
        # Setting response.headers on an injected Response *parameter* only takes
        # effect when the route returns a plain value FastAPI serializes itself —
        # a route that returns its own Response object (as this one does) must
        # set headers on that object directly, or they're silently dropped.
        return HTMLResponse(html_out, headers={"Cache-Control": HTML_CACHE_CONTROL})

    return serve


def build_router(pages: Sequence[PublicPage]) -> APIRouter:
    """The routes and `sitemap.xml` for *pages*; the app mounts `build_router(PUBLIC_PAGES)`."""
    built = APIRouter(tags=["public-pages"])
    for route in page_routes(pages):
        built.add_api_route(
            route.pattern,
            _handler(route),
            methods=METHODS,
            response_class=HTMLResponse,
            include_in_schema=False,
            name=f"public_page_{route.page.key}_{route.locale}{'_redirect' if route.redirect else ''}",
        )

    async def get_sitemap(db: AsyncSession = Depends(get_db)) -> Response:
        xml = await public_render_cache.get_or_render("sitemap.xml", lambda: render_sitemap(db, pages))
        return XmlResponse(xml, headers={"Cache-Control": HTML_CACHE_CONTROL})

    built.add_api_route(
        "/sitemap.xml",
        get_sitemap,
        methods=METHODS,
        response_class=XmlResponse,
        include_in_schema=False,
        name="public_sitemap",
    )
    return built


router = build_router(PUBLIC_PAGES)
