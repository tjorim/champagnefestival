"""Serving the resized photos of the albums (#1807).

The files sit in a **private** directory that no web server maps to a URL (``docs/photo-albums.md``), so this module
is the only way to one, and it checks on every request that the photo's album is public (published, edition
published, at least one photo). An unpublished, unknown or removed photo is the same ``404 album_photo_not_found``.
Request data selects a photo and a width but never becomes a filesystem path: the file name comes from the database
and must match the managed pattern.

A photo that is served is cached for ``PHOTO_CACHE_SECONDS`` (an hour) and revalidated with the content hash as
``ETag`` afterwards; that lifetime is what the privacy text promises for the removal of a photo.
"""

import re
from pathlib import Path

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.schemas.openapi_responses import binary_response
from app.services import album_photo_files, photo_albums_service
from app.services.errors import NotFoundError, ServiceError, to_http_exception

router = APIRouter(prefix="/api/album-photos", tags=["photo-albums"])

_FILENAME = re.compile(r"(\d{1,5})\.webp\Z")
_PUBLIC_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; sandbox",
}


def width_of(filename: str, photo_id: str) -> int:
    """The width in ``<width>.webp``, or a 404 for any other name."""
    match = _FILENAME.fullmatch(filename)
    if match is None:
        raise NotFoundError(f"Photo '{photo_id}' not found.", code="album_photo_not_found")
    return int(match.group(1))


def serve(request: Request, path: Path, *, cache_control: str) -> Response:
    """The file with its content hash as ``ETag``; a repeat with ``If-None-Match`` is a ``304``."""
    etag = f'"{album_photo_files.sha256_of(path.name)}"'
    headers = {**_PUBLIC_HEADERS, "Cache-Control": cache_control, "ETag": etag}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    return FileResponse(path, media_type=album_photo_files.MEDIA_TYPE, headers=headers)


@router.get(
    "/{photo_id}/{filename}",
    **binary_response(album_photo_files.MEDIA_TYPE, "A resized photo of a published album"),
)
async def public_album_photo(
    photo_id: str, filename: str, request: Request, db: AsyncSession = Depends(get_db)
) -> Response:
    """Public: one rendition (`<width>.webp`) of a photo of a **public** album. Anything else is a 404."""
    try:
        width = width_of(filename, photo_id)
        _rendition, path = await photo_albums_service.photo_for_serving(db, photo_id, width, include_unpublished=False)
    except ServiceError as exc:
        raise to_http_exception(exc) from exc
    return serve(request, path, cache_control=f"public, max-age={photo_albums_service.PHOTO_CACHE_SECONDS}")
