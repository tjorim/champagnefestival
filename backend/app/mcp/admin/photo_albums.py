"""Admin (write) MCP tool implementations for the photo albums (#1807).

Mirrors ``app.routers.photo_albums``. Business logic lives in ``app.services.photo_albums_service`` and is shared
with the REST router. A photo needs bytes, so photos are uploaded in the admin UI only; an album created here is an
unpublished draft without photos and cannot be published until one is uploaded. Deleting an album or a photo here
still removes its files, because the service does.
"""

from __future__ import annotations

from typing import Any

from app.mcp.utils import MCPToolError, validate_with_schema
from app.schemas import AlbumPhotoReorder, AlbumPhotoUpdate, PhotoAlbumCreate, PhotoAlbumUpdate
from app.services import photo_albums_service
from app.services.errors import ServiceError

_ALBUM_TEXTS = ("title_nl", "title_fr", "title_en", "description_nl", "description_fr", "description_en")
_PHOTO_TEXTS = ("alt_nl", "alt_fr", "alt_en", "caption_nl", "caption_fr", "caption_en")


async def list_photo_albums(session_factory: Any, *, edition_id: str | None = None) -> dict:
    """Every album, published or not, newest edition first, without its photos (admin shape)."""
    async with session_factory() as db:
        albums = await photo_albums_service.list_albums(db, edition_id=edition_id)
        return {"photo_albums": [album.model_dump(mode="json") for album in albums]}


async def get_photo_album(session_factory: Any, album_id: str) -> dict:
    async with session_factory() as db:
        try:
            return (await photo_albums_service.get_album(db, album_id)).model_dump(mode="json")
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def create_photo_album(
    session_factory: Any,
    actor: str,
    *,
    edition_id: str | None = None,
    title_nl: str | None = None,
    title_fr: str | None = None,
    title_en: str | None = None,
    description_nl: str | None = None,
    description_fr: str | None = None,
    description_en: str | None = None,
) -> dict:
    body = validate_with_schema(
        PhotoAlbumCreate,
        edition_id=edition_id,
        title_nl=title_nl,
        title_fr=title_fr,
        title_en=title_en,
        description_nl=description_nl,
        description_fr=description_fr,
        description_en=description_en,
    )
    async with session_factory() as db:
        try:
            return (await photo_albums_service.create_album(db, actor=actor, body=body)).model_dump(mode="json")
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def update_photo_album(
    session_factory: Any,
    actor: str,
    album_id: str,
    *,
    title_nl: str | None = None,
    title_fr: str | None = None,
    title_en: str | None = None,
    description_nl: str | None = None,
    description_fr: str | None = None,
    description_en: str | None = None,
    published: bool | None = None,
) -> dict:
    """Update an album. Omitted (``None``) leaves a field untouched; an explicit empty string clears a translation
    or a description (the Dutch title cannot be cleared). Publishing needs at least one photo."""
    given = {
        "title_nl": title_nl,
        "title_fr": title_fr,
        "title_en": title_en,
        "description_nl": description_nl,
        "description_fr": description_fr,
        "description_en": description_en,
        "published": published,
    }
    body = validate_with_schema(PhotoAlbumUpdate, **{key: value for key, value in given.items() if value is not None})
    async with session_factory() as db:
        try:
            return (await photo_albums_service.update_album(db, actor=actor, album_id=album_id, body=body)).model_dump(
                mode="json"
            )
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def delete_photo_album(session_factory: Any, actor: str, album_id: str) -> dict:
    async with session_factory() as db:
        try:
            return await photo_albums_service.delete_album(db, actor=actor, album_id=album_id)
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def update_album_photo(
    session_factory: Any,
    actor: str,
    album_id: str,
    photo_id: str,
    *,
    alt_nl: str | None = None,
    alt_fr: str | None = None,
    alt_en: str | None = None,
    caption_nl: str | None = None,
    caption_fr: str | None = None,
    caption_en: str | None = None,
) -> dict:
    """Edit a photo's alt texts and captions. Omitted (``None``) leaves a text untouched; an explicit empty string
    clears it."""
    given = {
        "alt_nl": alt_nl,
        "alt_fr": alt_fr,
        "alt_en": alt_en,
        "caption_nl": caption_nl,
        "caption_fr": caption_fr,
        "caption_en": caption_en,
    }
    body = validate_with_schema(AlbumPhotoUpdate, **{key: value for key, value in given.items() if value is not None})
    async with session_factory() as db:
        try:
            return (
                await photo_albums_service.update_photo(
                    db, actor=actor, album_id=album_id, photo_id=photo_id, body=body
                )
            ).model_dump(mode="json")
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def delete_album_photo(session_factory: Any, actor: str, album_id: str, photo_id: str) -> dict:
    async with session_factory() as db:
        try:
            return await photo_albums_service.delete_photo(db, actor=actor, album_id=album_id, photo_id=photo_id)
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def reorder_album_photos(session_factory: Any, actor: str, album_id: str, *, ordered_ids: list[str]) -> dict:
    """Reassign every photo's position to match ``ordered_ids``, which must name every photo of the album exactly
    once. The first photo is the cover."""
    body = validate_with_schema(AlbumPhotoReorder, ordered_ids=ordered_ids)
    async with session_factory() as db:
        try:
            album = await photo_albums_service.reorder_photos(
                db, actor=actor, album_id=album_id, ordered_ids=body.ordered_ids
            )
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc
        return album.model_dump(mode="json")
