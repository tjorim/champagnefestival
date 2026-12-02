"""Photo albums: admin management, the public list and the admin preview of photos (#1807).

Business logic lives in ``app.services.photo_albums_service`` (and ``app.services.album_photo_files`` for the private
file storage); this router is a thin adapter that translates ``ServiceError`` into ``HTTPException``. The pages
themselves are rendered for crawlers by the public page registry (``app.services.public_page_photos``); the public
reads here feed the single-page app. An album that is not public is in neither, and **its photos cannot be fetched**:
nothing serves the private directory, ``app.routers.photo_album_files`` is the only way to a file and it checks
visibility on every request.
"""

from fastapi import APIRouter, Depends, Query, Request, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_actor_id, require_admin
from app.db.session import get_db
from app.routers.photo_album_files import serve, width_of
from app.schemas import (
    AlbumPhotoOut,
    AlbumPhotoReorder,
    AlbumPhotoUpdate,
    FaqLocale,
    PhotoAlbumCreate,
    PhotoAlbumDetailOut,
    PhotoAlbumOut,
    PhotoAlbumPublicDetailOut,
    PhotoAlbumPublicOut,
    PhotoAlbumUpdate,
    PhotoStorageOut,
)
from app.schemas.openapi_responses import binary_response
from app.services import album_photo_files, photo_albums_service
from app.services.errors import ServiceError, to_http_exception

router = APIRouter(prefix="/api/photo-albums", tags=["photo-albums"])


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


@router.get("/published", response_model=list[PhotoAlbumPublicOut])
async def list_published_photo_albums(
    response: Response,
    locale: FaqLocale = Query(default="nl"),
    db: AsyncSession = Depends(get_db),
) -> list[PhotoAlbumPublicOut]:
    """Public: the albums visitors can see (published, of a published edition, with at least one photo), newest
    edition first, with the title in `locale` (Dutch where not translated), the cover and the photo count. The
    navigation links the gallery when this is not empty."""
    response.headers["Cache-Control"] = "public, max-age=60"
    return await photo_albums_service.list_public(db, locale)


@router.get("/published/{album_id}", response_model=PhotoAlbumPublicDetailOut)
async def get_published_photo_album(
    album_id: str,
    response: Response,
    locale: FaqLocale = Query(default="nl"),
    db: AsyncSession = Depends(get_db),
) -> PhotoAlbumPublicDetailOut:
    """Public: one album with every photo in display order, alt texts and captions resolved for `locale`. An
    unpublished, empty or unknown album is a 404."""
    try:
        album = await photo_albums_service.get_public(db, album_id, locale)
    except ServiceError as exc:
        raise to_http_exception(exc) from exc
    response.headers["Cache-Control"] = "public, max-age=60"
    return album


@router.get("/storage", response_model=PhotoStorageOut, dependencies=[Depends(require_admin)])
async def get_photo_storage(db: AsyncSession = Depends(get_db)) -> PhotoStorageOut:
    """Admin: the largest upload per photo, the budget per edition and what each edition has used."""
    return await photo_albums_service.storage_usage(db)


@router.get(
    "/photos/{photo_id}/{filename}",
    dependencies=[Depends(require_admin)],
    **binary_response(album_photo_files.MEDIA_TYPE, "A resized photo, published or not"),
)
async def get_photo_file_admin(
    photo_id: str, filename: str, request: Request, db: AsyncSession = Depends(get_db)
) -> Response:
    """Admin: one rendition (`<width>.webp`) of a photo whether its album is public or not, to check it before
    publishing. Never cached by a shared cache."""
    try:
        width = width_of(filename, photo_id)
        _rendition, path = await photo_albums_service.photo_for_serving(db, photo_id, width, include_unpublished=True)
    except ServiceError as exc:
        raise to_http_exception(exc) from exc
    return serve(request, path, cache_control="private, no-cache")


@router.get("", response_model=list[PhotoAlbumOut], dependencies=[Depends(require_admin)])
async def list_photo_albums(
    edition_id: str | None = Query(default=None), db: AsyncSession = Depends(get_db)
) -> list[PhotoAlbumOut]:
    """Admin: every album, published or not, newest edition first; `edition_id` narrows it to one edition."""
    return await photo_albums_service.list_albums(db, edition_id=edition_id)


@router.post(
    "", response_model=PhotoAlbumDetailOut, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)]
)
async def create_photo_album(
    body: PhotoAlbumCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> PhotoAlbumDetailOut:
    """Admin: add an album to an edition as an unpublished draft without photos; upload the photos next."""
    try:
        return await photo_albums_service.create_album(db, actor=actor, body=body, request_id=_request_id(request))
    except ServiceError as exc:
        raise to_http_exception(exc) from exc


@router.get("/{album_id}", response_model=PhotoAlbumDetailOut, dependencies=[Depends(require_admin)])
async def get_photo_album(album_id: str, db: AsyncSession = Depends(get_db)) -> PhotoAlbumDetailOut:
    """Admin: an album with its photos in display order."""
    try:
        return await photo_albums_service.get_album(db, album_id)
    except ServiceError as exc:
        raise to_http_exception(exc) from exc


@router.put("/{album_id}", response_model=PhotoAlbumDetailOut, dependencies=[Depends(require_admin)])
async def update_photo_album(
    album_id: str,
    body: PhotoAlbumUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> PhotoAlbumDetailOut:
    """Admin: edit an album, or publish or unpublish it (`published`; publishing needs a photo). Omitted fields
    are left alone."""
    try:
        return await photo_albums_service.update_album(
            db, actor=actor, album_id=album_id, body=body, request_id=_request_id(request)
        )
    except ServiceError as exc:
        raise to_http_exception(exc) from exc


@router.delete("/{album_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_admin)])
async def delete_photo_album(
    album_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> None:
    """Admin: delete an album and every photo in it, files included (deleted after the commit)."""
    try:
        await photo_albums_service.delete_album(db, actor=actor, album_id=album_id, request_id=_request_id(request))
    except ServiceError as exc:
        raise to_http_exception(exc) from exc


@router.post(
    "/{album_id}/photos",
    response_model=AlbumPhotoOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
)
async def upload_album_photo(
    album_id: str,
    file: UploadFile,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> AlbumPhotoOut:
    """Admin: add one photo (multipart field `file`: a PNG, JPEG or WebP image, at most 20 MiB by default). The
    kind is decided by the file's bytes, not by its name or the declared media type. The server resizes it,
    strips its metadata (EXIF and GPS included) and keeps only the resized renditions. The same bytes uploaded to
    the same album again return the existing photo with `200` instead of adding a second, so a retry is safe.
    413/415/400 explain a rejected upload; an edition over its budget is `413 photo_edition_budget_exceeded`."""
    try:
        await photo_albums_service.require_album(db, album_id)
        processed = await album_photo_files.read_upload(file)
        photo, created = await photo_albums_service.add_photo(
            db, actor=actor, album_id=album_id, processed=processed, request_id=_request_id(request)
        )
    except ServiceError as exc:
        raise to_http_exception(exc) from exc
    if not created:
        response.status_code = status.HTTP_200_OK
    return photo


@router.post("/{album_id}/photos/reorder", response_model=PhotoAlbumDetailOut, dependencies=[Depends(require_admin)])
async def reorder_album_photos(
    album_id: str,
    body: AlbumPhotoReorder,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> PhotoAlbumDetailOut:
    """Admin: reassign every photo's position to match `ordered_ids`, which must name every photo of the album
    exactly once. The first photo is the cover."""
    try:
        return await photo_albums_service.reorder_photos(
            db, actor=actor, album_id=album_id, ordered_ids=body.ordered_ids, request_id=_request_id(request)
        )
    except ServiceError as exc:
        raise to_http_exception(exc) from exc


@router.put("/{album_id}/photos/{photo_id}", response_model=AlbumPhotoOut, dependencies=[Depends(require_admin)])
async def update_album_photo(
    album_id: str,
    photo_id: str,
    body: AlbumPhotoUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> AlbumPhotoOut:
    """Admin: edit a photo's alt texts and captions. Omitted fields are left alone; an empty one clears it."""
    try:
        return await photo_albums_service.update_photo(
            db, actor=actor, album_id=album_id, photo_id=photo_id, body=body, request_id=_request_id(request)
        )
    except ServiceError as exc:
        raise to_http_exception(exc) from exc


@router.delete(
    "/{album_id}/photos/{photo_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_admin)]
)
async def delete_album_photo(
    album_id: str,
    photo_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> None:
    """Admin: delete a photo and its files (deleted after the commit)."""
    try:
        await photo_albums_service.delete_photo(
            db, actor=actor, album_id=album_id, photo_id=photo_id, request_id=_request_id(request)
        )
    except ServiceError as exc:
        raise to_http_exception(exc) from exc
