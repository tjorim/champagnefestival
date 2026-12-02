"""Press mentions ("In the news"): admin management and the public read (#1805).

Business logic lives in ``app.services.news_service`` (and ``app.services.news_images`` for the optional image);
this router is a thin adapter that translates ``ServiceError`` into ``HTTPException``. The page itself is
rendered for crawlers by the public page registry (``app.services.public_page_news``); the public read here feeds
the single-page app. Unpublished items are in neither.
"""

from fastapi import APIRouter, Depends, Query, Request, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_actor_id, require_admin
from app.db.session import get_db
from app.schemas import FaqLocale, NewsItemCreate, NewsItemOut, NewsItemPublicOut, NewsItemUpdate
from app.services import news_images, news_service
from app.services.errors import ServiceError, to_http_exception

router = APIRouter(prefix="/api/news", tags=["news"])


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


@router.get("/published", response_model=list[NewsItemPublicOut])
async def list_published_news(
    response: Response,
    locale: FaqLocale = Query(default="nl"),
    db: AsyncSession = Depends(get_db),
) -> list[NewsItemPublicOut]:
    """Public: the published press mentions, newest article first, with the title and excerpt in `locale`
    (Dutch where a text is not translated). The navigation links the page exactly when this is not empty."""
    response.headers["Cache-Control"] = "public, max-age=60"
    return await news_service.list_published(db, locale)


@router.get("", response_model=list[NewsItemOut], dependencies=[Depends(require_admin)])
async def list_news_items(db: AsyncSession = Depends(get_db)) -> list[NewsItemOut]:
    """Admin: every item and every language, published or not, newest article first."""
    return await news_service.list_items(db)


@router.post("", response_model=NewsItemOut, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)])
async def create_news_item(
    body: NewsItemCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> NewsItemOut:
    """Admin: add a press mention. It is unpublished unless `published` is true; the link must be an
    `http(s)` address."""
    return await news_service.create_item(db, actor=actor, body=body, request_id=_request_id(request))


@router.put("/{item_id}", response_model=NewsItemOut, dependencies=[Depends(require_admin)])
async def update_news_item(
    item_id: str,
    body: NewsItemUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> NewsItemOut:
    """Admin: edit a press mention, or publish or unpublish it (`published`). Omitted fields are left alone."""
    try:
        return await news_service.update_item(
            db, actor=actor, item_id=item_id, body=body, request_id=_request_id(request)
        )
    except ServiceError as exc:
        raise to_http_exception(exc) from exc


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_admin)])
async def delete_news_item(
    item_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> None:
    """Admin: delete a press mention and its image file."""
    try:
        await news_service.delete_item(db, actor=actor, item_id=item_id, request_id=_request_id(request))
    except ServiceError as exc:
        raise to_http_exception(exc) from exc


@router.post("/{item_id}/image", response_model=NewsItemOut, dependencies=[Depends(require_admin)])
async def upload_news_image(
    item_id: str,
    file: UploadFile,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> NewsItemOut:
    """Admin: set the item's image (multipart field `file`: PNG, JPEG or WebP, re-encoded as a metadata-free
    JPEG). It replaces, and deletes, the previous image. 413/415/422 explain a rejected image."""
    try:
        await news_service.require_item(db, item_id)
        data = await news_images.read_upload(file)
        return await news_service.set_image(
            db, actor=actor, item_id=item_id, data=data, request_id=_request_id(request)
        )
    except ServiceError as exc:
        raise to_http_exception(exc) from exc


@router.delete("/{item_id}/image", response_model=NewsItemOut, dependencies=[Depends(require_admin)])
async def clear_news_image(
    item_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> NewsItemOut:
    """Admin: remove the item's image and delete its file. An item without an image is returned unchanged."""
    try:
        return await news_service.clear_image(db, actor=actor, item_id=item_id, request_id=_request_id(request))
    except ServiceError as exc:
        raise to_http_exception(exc) from exc
