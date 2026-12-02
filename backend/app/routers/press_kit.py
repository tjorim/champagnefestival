"""Press kit downloads: admin management, the public list and the guarded download (#1806).

Business logic lives in ``app.services.press_kit_service`` (and ``app.services.press_kit_files`` for the private
file storage); this router is a thin adapter that translates ``ServiceError`` into ``HTTPException``. The page itself
is rendered for crawlers by the public page registry (``app.services.public_page_press``); the public read here
feeds the single-page app. Unpublished items are in neither, and **their files cannot be downloaded**: nothing
serves the private directory, the download route below is the only way to a file, and it checks ``published``.
"""

from fastapi import APIRouter, Depends, Query, Request, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_actor_id, require_admin
from app.db.session import get_db
from app.models import PressKitItem
from app.schemas import (
    FaqLocale,
    PressKitItemCreate,
    PressKitItemOut,
    PressKitItemPublicOut,
    PressKitItemUpdate,
    PressKitReorder,
)
from app.schemas.openapi_responses import binary_response
from app.services import press_kit_files, press_kit_service
from app.services.errors import ServiceError, to_http_exception

router = APIRouter(prefix="/api/press-kit", tags=["press-kit"])

# A downloaded file is never rendered by the browser from this origin: saved, not shown, and sandboxed if it is.
_DOWNLOAD_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; sandbox",
    "Cache-Control": "no-cache",
}


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def _download(request: Request, item: PressKitItem, path) -> Response:
    """The file as an attachment with a safe name and the sniffed media type. ``no-cache`` plus the content hash as
    ``ETag`` means a cache revalidates every time, so an unpublished item stops being served at once."""
    etag = f'"{press_kit_files.sha256_of(path.name)}"'
    headers = {**_DOWNLOAD_HEADERS, "ETag": etag}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    kind = press_kit_files.BY_EXTENSION[path.suffix.lstrip(".")]
    return FileResponse(
        path,
        media_type=kind.media_type,
        filename=press_kit_service.download_name(item.title_nl, kind.extension),
        content_disposition_type="attachment",
        headers=headers,
    )


@router.get("/published", response_model=list[PressKitItemPublicOut])
async def list_published_press_kit(
    response: Response,
    locale: FaqLocale = Query(default="nl"),
    db: AsyncSession = Depends(get_db),
) -> list[PressKitItemPublicOut]:
    """Public: the published downloads in display order, with the title and description in `locale` (Dutch where
    a text is not translated). The navigation links the page when this is not empty."""
    response.headers["Cache-Control"] = "public, max-age=60"
    return await press_kit_service.list_published(db, locale)


@router.get(
    "/{item_id}/download",
    **binary_response("application/octet-stream", "The published file, as an attachment"),
)
async def download_press_kit_file(item_id: str, request: Request, db: AsyncSession = Depends(get_db)) -> Response:
    """Public: the file of a **published** item as an attachment (`Content-Disposition`, `nosniff`). An unpublished
    or unknown item is a 404, exactly like one without a file."""
    try:
        item, path = await press_kit_service.get_download(db, item_id, include_unpublished=False)
    except ServiceError as exc:
        raise to_http_exception(exc) from exc
    return _download(request, item, path)


@router.get(
    "/{item_id}/file",
    dependencies=[Depends(require_admin)],
    **binary_response("application/octet-stream", "The file, published or not, as an attachment"),
)
async def download_press_kit_file_admin(item_id: str, request: Request, db: AsyncSession = Depends(get_db)) -> Response:
    """Admin: the item's file whether it is published or not, to check it before publishing."""
    try:
        item, path = await press_kit_service.get_download(db, item_id, include_unpublished=True)
    except ServiceError as exc:
        raise to_http_exception(exc) from exc
    return _download(request, item, path)


@router.get("", response_model=list[PressKitItemOut], dependencies=[Depends(require_admin)])
async def list_press_kit_items(db: AsyncSession = Depends(get_db)) -> list[PressKitItemOut]:
    """Admin: every item and every language, published or not, in display order."""
    return await press_kit_service.list_items(db)


@router.post(
    "", response_model=PressKitItemOut, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)]
)
async def create_press_kit_item(
    body: PressKitItemCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> PressKitItemOut:
    """Admin: add a download as an unpublished draft without a file; upload the file next."""
    return await press_kit_service.create_item(db, actor=actor, body=body, request_id=_request_id(request))


@router.post("/reorder", response_model=list[PressKitItemOut], dependencies=[Depends(require_admin)])
async def reorder_press_kit_items(
    body: PressKitReorder,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> list[PressKitItemOut]:
    """Admin: reassign every item's position to match `ordered_ids`, which must name every item exactly once."""
    try:
        return await press_kit_service.reorder_items(
            db, actor=actor, ordered_ids=body.ordered_ids, request_id=_request_id(request)
        )
    except ServiceError as exc:
        raise to_http_exception(exc) from exc


@router.put("/{item_id}", response_model=PressKitItemOut, dependencies=[Depends(require_admin)])
async def update_press_kit_item(
    item_id: str,
    body: PressKitItemUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> PressKitItemOut:
    """Admin: edit an item, or publish or unpublish it (`published`; publishing needs a file). Omitted fields
    are left alone."""
    try:
        return await press_kit_service.update_item(
            db, actor=actor, item_id=item_id, body=body, request_id=_request_id(request)
        )
    except ServiceError as exc:
        raise to_http_exception(exc) from exc


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_admin)])
async def delete_press_kit_item(
    item_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> None:
    """Admin: delete an item and its file."""
    try:
        await press_kit_service.delete_item(db, actor=actor, item_id=item_id, request_id=_request_id(request))
    except ServiceError as exc:
        raise to_http_exception(exc) from exc


@router.post("/{item_id}/file", response_model=PressKitItemOut, dependencies=[Depends(require_admin)])
async def upload_press_kit_file(
    item_id: str,
    file: UploadFile,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> PressKitItemOut:
    """Admin: set the item's file (multipart field `file`: a PNG, JPEG or WebP image, a PDF or a ZIP file, at most
    25 MiB). The kind is decided by the file's bytes, not by its name or the declared media type. It replaces, and
    deletes, the previous file. 413/415/400 explain a rejected upload."""
    try:
        await press_kit_service.require_item(db, item_id)
        data, kind = await press_kit_files.read_upload(file)
        return await press_kit_service.set_file(
            db, actor=actor, item_id=item_id, data=data, kind=kind, request_id=_request_id(request)
        )
    except ServiceError as exc:
        raise to_http_exception(exc) from exc
