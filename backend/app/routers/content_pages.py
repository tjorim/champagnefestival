"""Managed text pages (History, Practical information): admin editing and the public read (#1802).

Business logic lives in ``app.services.content_pages_service``; this router is a thin adapter that
translates ``ServiceError`` into ``HTTPException``. The pages themselves are rendered for crawlers by the
public page registry (``app.services.public_page_content``); the public read here feeds the single-page app.
"""

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_actor_id, require_admin
from app.db.session import get_db
from app.schemas import (
    ContentPageOut,
    ContentPagePublicOut,
    ContentPageSummaryOut,
    ContentPageUpdate,
    FaqLocale,
)
from app.services import content_pages_service
from app.services.errors import ServiceError, to_http_exception

router = APIRouter(prefix="/api/content-pages", tags=["content-pages"])


@router.get("/published", response_model=list[ContentPageSummaryOut])
async def list_published_content_pages(
    response: Response,
    locale: FaqLocale = Query(default="nl"),
    db: AsyncSession = Depends(get_db),
) -> list[ContentPageSummaryOut]:
    """Public: the pages visitors can open, named in `locale`. The navigation links exactly these."""
    response.headers["Cache-Control"] = "public, max-age=60"
    return await content_pages_service.list_published(db, locale)


@router.get("/published/{key}", response_model=ContentPagePublicOut)
async def get_published_content_page(
    key: str,
    response: Response,
    locale: FaqLocale = Query(default="nl"),
    db: AsyncSession = Depends(get_db),
) -> ContentPagePublicOut:
    """Public: one published page rendered for `locale` (Dutch when that locale has no translation of
    both its title and text). An unpublished or unknown page is a 404."""
    try:
        page = await content_pages_service.get_published(db, key)
    except ServiceError as exc:
        raise to_http_exception(exc) from exc
    response.headers["Cache-Control"] = "public, max-age=60"
    return content_pages_service.to_public_out(page, locale)


@router.get("", response_model=list[ContentPageOut], dependencies=[Depends(require_admin)])
async def list_content_pages(db: AsyncSession = Depends(get_db)) -> list[ContentPageOut]:
    """Admin: every page and every language, published or not."""
    return await content_pages_service.list_pages(db)


@router.put("/{key}", response_model=ContentPageOut, dependencies=[Depends(require_admin)])
async def update_content_page(
    key: str,
    body: ContentPageUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> ContentPageOut:
    """Admin: edit a page's text and publish or unpublish it. Omitted fields are left alone."""
    try:
        return await content_pages_service.update_page(
            db, actor=actor, key=key, body=body, request_id=getattr(request.state, "request_id", None)
        )
    except ServiceError as exc:
        raise to_http_exception(exc) from exc
