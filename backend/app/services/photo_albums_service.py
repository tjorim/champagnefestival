"""Photo albums of the public gallery (#1807, step 7 of #1670).

Used by ``app.routers.photo_albums`` and ``app.routers.photo_album_files`` (REST), ``app.mcp.admin.photo_albums``
(MCP) and the public page registry (``app.services.public_page_photos``). An album belongs to an edition and holds
photos in a manual order; the first is its cover.

**Who can see what** is decided once, in ``is_public``: the album is *published*, its edition is *published* and it
has at least one photo. The edition's own rule for a page in the archive of previous editions (published, not
current, ended) is not applied: an admin may publish the album of the current edition, for instance during or just
after the festival, and the album's own Publish control is what decides. An album is linked from the page of its
edition only when that edition has one (``edition_archived``). Everything else is a 404 for a visitor, an unknown
album and an unpublished one look alike, and so do the photo files (``photo_for_serving``).

**Files** are private and follow ``docs/file-storage-contract.md`` (see ``app.services.album_photo_files``): every
operation that writes a file or drops a reference to one takes the album advisory lock (1807) before it touches a
row, writes the new files before the commit and deletes the old ones after it. Publishing, unpublishing, text edits
and reordering change no file or reference and do not take it.

**Budget.** The renditions of one edition's albums may add up to ``settings.photo_album_edition_budget_bytes``; an
upload that would exceed it is refused with ``photo_edition_budget_exceeded`` and changes nothing.

**Retry.** Uploading the same bytes to the same album twice is the same photo: the second request returns the first
(``source_sha256``), so an upload whose outcome is unknown can simply be repeated.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import get_args

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.ids import make_id
from app.core.vocabularies import EditionMonth
from app.db.dialect_functions import assign_positions
from app.models import AlbumPhoto, Edition, PhotoAlbum, PhotoRendition
from app.schemas.photo_albums import (
    AlbumPhotoOut,
    AlbumPhotoUpdate,
    PhotoAlbumCreate,
    PhotoAlbumDetailOut,
    PhotoAlbumOut,
    PhotoAlbumPublicDetailOut,
    PhotoAlbumPublicOut,
    PhotoAlbumUpdate,
    PhotoEditionUsageOut,
    PhotoPublicOut,
    PhotoRenditionPublicOut,
    PhotoStorageOut,
)
from app.services import album_photo_files, past_editions_service
from app.services.album_photo_files import ProcessedPhoto
from app.services.audit_service import write_audit_entry
from app.services.errors import ConflictError, NotFoundError, ServiceError, ValidationFailedError
from app.services.public_render_cache import notify_render_cache_invalidate
from app.services.record_revision import ensure_record_revision

PUBLIC_PHOTO_PATH = "/api/album-photos/{photo_id}/{width}.webp"
ADMIN_PHOTO_PATH = "/api/photo-albums/photos/{photo_id}/{width}.webp"
PHOTO_CACHE_SECONDS = 3600
"""How long a browser or a cache may keep a photo after it was served. Unpublishing or deleting takes effect at
the origin at once; copies already served disappear from caches within this time (stated in the privacy text)."""
_MAX_APPEND_ATTEMPTS = 5
_MONTHS = get_args(EditionMonth)


def _album_not_found(album_id: str) -> NotFoundError:
    return NotFoundError(f"Photo album '{album_id}' not found.", code="photo_album_not_found")


def _photo_not_found(photo_id: str) -> NotFoundError:
    return NotFoundError(f"Photo '{photo_id}' not found.", code="album_photo_not_found")


def public_photo_url(photo_id: str, width: int) -> str:
    return PUBLIC_PHOTO_PATH.format(photo_id=photo_id, width=width)


def admin_photo_url(photo_id: str, width: int) -> str:
    return ADMIN_PHOTO_PATH.format(photo_id=photo_id, width=width)


# --------------------------------------------------------------------------------------- admin shapes


def _photo_out(photo: AlbumPhoto) -> AlbumPhotoOut:
    smallest = photo.renditions[0]
    return AlbumPhotoOut(
        id=photo.id,
        album_id=photo.album_id,
        position=photo.position,
        alt_nl=photo.alt_nl,
        alt_fr=photo.alt_fr,
        alt_en=photo.alt_en,
        caption_nl=photo.caption_nl,
        caption_fr=photo.caption_fr,
        caption_en=photo.caption_en,
        width=photo.width,
        height=photo.height,
        size_bytes=photo.size_bytes,
        thumbnail_url=admin_photo_url(photo.id, smallest.width),
        created_at=photo.created_at,
    )


def _album_out(album: PhotoAlbum, edition: Edition) -> PhotoAlbumOut:
    return PhotoAlbumOut(
        id=album.id,
        edition_id=album.edition_id,
        title_nl=album.title_nl,
        title_fr=album.title_fr,
        title_en=album.title_en,
        description_nl=album.description_nl,
        description_fr=album.description_fr,
        description_en=album.description_en,
        published=album.published,
        edition_published=edition.published,
        photo_count=len(album.photos),
        size_bytes=sum(photo.size_bytes for photo in album.photos),
        created_at=album.created_at,
        updated_at=album.updated_at,
    )


def _detail_out(album: PhotoAlbum, edition: Edition) -> PhotoAlbumDetailOut:
    return PhotoAlbumDetailOut(
        **_album_out(album, edition).model_dump(), photos=[_photo_out(photo) for photo in album.photos]
    )


async def _edition(db: AsyncSession, edition_id: str) -> Edition:
    edition = await db.get(Edition, edition_id)
    if edition is None:
        raise NotFoundError("Edition not found.", code="edition_not_found")
    return edition


async def _get_album(db: AsyncSession, album_id: str, *, for_update: bool = False) -> PhotoAlbum:
    stmt = select(PhotoAlbum).where(PhotoAlbum.id == album_id)
    if for_update:
        # Lock the album row only: its photos are read through the relationship afterwards.
        stmt = stmt.with_for_update(of=PhotoAlbum)
    album = (await db.execute(stmt)).scalar_one_or_none()
    if album is None:
        raise _album_not_found(album_id)
    return album


async def require_album(db: AsyncSession, album_id: str) -> None:
    """Raise ``NotFoundError`` for an unknown album, before an upload is read."""
    if await db.get(PhotoAlbum, album_id) is None:
        raise _album_not_found(album_id)


def _newest_first(rows: list[tuple[PhotoAlbum, Edition]]) -> list[tuple[PhotoAlbum, Edition]]:
    """Newest edition first, then the albums of an edition in the order they were created."""
    return sorted(
        rows,
        key=lambda row: (-row[1].year, -_MONTHS.index(row[1].month.strip().lower()), row[0].created_at, row[0].id),
    )


async def list_albums(db: AsyncSession, *, edition_id: str | None = None) -> list[PhotoAlbumOut]:
    """Every album, published or not, newest edition first (admin shape, without the photos)."""
    stmt = select(PhotoAlbum, Edition).join(Edition, Edition.id == PhotoAlbum.edition_id)
    if edition_id is not None:
        stmt = stmt.where(PhotoAlbum.edition_id == edition_id)
    rows = _newest_first([(album, edition) for album, edition in (await db.execute(stmt)).all()])
    return [_album_out(album, edition) for album, edition in rows]


async def get_album(db: AsyncSession, album_id: str) -> PhotoAlbumDetailOut:
    album = await _get_album(db, album_id)
    return _detail_out(album, await _edition(db, album.edition_id))


async def storage_usage(db: AsyncSession) -> PhotoStorageOut:
    """The limits and what each edition has used so far (editions without photos are not listed)."""
    rows = (
        await db.execute(
            select(PhotoAlbum.edition_id, func.coalesce(func.sum(AlbumPhoto.size_bytes), 0))
            .join(PhotoAlbum, PhotoAlbum.id == AlbumPhoto.album_id)
            .group_by(PhotoAlbum.edition_id)
            .order_by(PhotoAlbum.edition_id)
        )
    ).all()
    return PhotoStorageOut(
        max_photo_bytes=settings.photo_album_max_photo_bytes,
        edition_budget_bytes=settings.photo_album_edition_budget_bytes,
        editions=[PhotoEditionUsageOut(edition_id=edition_id, used_bytes=int(used)) for edition_id, used in rows],
    )


async def _used_bytes(db: AsyncSession, edition_id: str) -> int:
    used = await db.scalar(
        select(func.coalesce(func.sum(AlbumPhoto.size_bytes), 0))
        .join(PhotoAlbum, PhotoAlbum.id == AlbumPhoto.album_id)
        .where(PhotoAlbum.edition_id == edition_id)
    )
    return int(used or 0)


# ------------------------------------------------------------------------------------- admin mutations


async def create_album(
    db: AsyncSession, *, actor: str, body: PhotoAlbumCreate, request_id: str | None = None
) -> PhotoAlbumDetailOut:
    edition = await _edition(db, body.edition_id)
    album = PhotoAlbum(id=make_id("album"), **body.model_dump(), published=False)
    db.add(album)
    await write_audit_entry(
        db,
        actor=actor,
        action="photo_album_created",
        resource_type="photo_album",
        resource_id=album.id,
        request_id=request_id,
        details={"title": album.title_nl, "edition_id": album.edition_id},
    )
    await notify_render_cache_invalidate(db)
    await db.commit()
    return _detail_out(await _get_album(db, album.id), edition)


async def update_album(
    db: AsyncSession,
    *,
    actor: str,
    album_id: str,
    body: PhotoAlbumUpdate,
    request_id: str | None = None,
    expected_revision: str | None = None,
) -> PhotoAlbumDetailOut:
    await ensure_record_revision(db, PhotoAlbum, album_id, expected_revision)
    album = await _get_album(db, album_id, for_update=True)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("published") and not album.photos:
        raise ValidationFailedError("Upload a photo before publishing this album.", code="photo_album_empty")
    for field, value in changes.items():
        if field == "published" and value is None:
            continue  # `published: null` leaves the flag alone, like an omitted field
        setattr(album, field, value)
    await write_audit_entry(
        db,
        actor=actor,
        action="photo_album_updated",
        resource_type="photo_album",
        resource_id=album.id,
        request_id=request_id,
        details={"fields_changed": sorted(changes), "published": album.published},
    )
    await notify_render_cache_invalidate(db)
    await db.commit()
    return _detail_out(await _get_album(db, album_id), await _edition(db, album.edition_id))


def _files_of(photos: list[AlbumPhoto]) -> list[str]:
    return [rendition.file for photo in photos for rendition in photo.renditions]


async def _retire_files(db: AsyncSession, names: list[str]) -> None:
    """Schedule dropped files for deletion after the commit. The caller holds the album lock."""
    for name in names:
        await album_photo_files.retire(db, name)


async def delete_album(
    db: AsyncSession, *, actor: str, album_id: str, request_id: str | None = None, expected_revision: str | None = None
) -> dict:
    # Dropping the last reference to files: lock first, delete the files only after the commit.
    await album_photo_files.lock(db)
    await ensure_record_revision(db, PhotoAlbum, album_id, expected_revision)
    album = await _get_album(db, album_id, for_update=True)
    title, count, files = album.title_nl, len(album.photos), _files_of(list(album.photos))
    await db.delete(album)
    await _retire_files(db, files)
    await write_audit_entry(
        db,
        actor=actor,
        action="photo_album_deleted",
        resource_type="photo_album",
        resource_id=album_id,
        request_id=request_id,
        details={"title": title, "photos": count},
    )
    await notify_render_cache_invalidate(db)
    await db.commit()
    return {"deleted": True, "id": album_id}


async def drop_edition_albums(db: AsyncSession, edition_id: str) -> None:
    """Delete every album of an edition that is about to be deleted, and schedule its files for deletion after the
    commit. Takes the album lock, which the caller (``editions_service.delete_edition``) has not taken yet."""
    await album_photo_files.lock(db)
    albums = (await db.scalars(select(PhotoAlbum).where(PhotoAlbum.edition_id == edition_id))).all()
    files = _files_of([photo for album in albums for photo in album.photos])
    for album in albums:
        await db.delete(album)
    await _retire_files(db, files)


async def add_photo(
    db: AsyncSession,
    *,
    actor: str,
    album_id: str,
    processed: ProcessedPhoto,
    request_id: str | None = None,
) -> tuple[AlbumPhotoOut, bool]:
    """Add an already processed upload to the album. Returns the photo and whether it is new.

    The same bytes uploaded to the same album again return the existing photo and change nothing, so a retried
    upload never duplicates. An upload that would take the edition over its budget is refused (413).
    """
    await album_photo_files.lock(db)
    album = await _get_album(db, album_id, for_update=True)
    existing = next((photo for photo in album.photos if photo.source_sha256 == processed.source_sha256), None)
    if existing is not None:
        return _photo_out(existing), False
    used = await _used_bytes(db, album.edition_id)
    budget = settings.photo_album_edition_budget_bytes
    if used + processed.size_bytes > budget:
        raise ServiceError(
            f"This edition's photos would use {(used + processed.size_bytes) // (1024 * 1024)} MiB of its "
            f"{budget // (1024 * 1024)} MiB budget.",
            status_code=413,
            code="photo_edition_budget_exceeded",
        )
    photo = AlbumPhoto(
        id=make_id("photo"),
        album_id=album.id,
        position=max((photo.position for photo in album.photos), default=-1) + 1,
        width=processed.width,
        height=processed.height,
        size_bytes=processed.size_bytes,
        source_sha256=processed.source_sha256,
        renditions=[
            PhotoRendition(
                width=rendition.width,
                height=rendition.height,
                file=album_photo_files.add(db, rendition.data),
                size_bytes=len(rendition.data),
            )
            for rendition in processed.renditions
        ],
    )
    album.photos.append(photo)
    await write_audit_entry(
        db,
        actor=actor,
        action="album_photo_added",
        resource_type="photo_album",
        resource_id=album.id,
        request_id=request_id,
        details={"photo_id": photo.id, "size": processed.size_bytes},
    )
    await notify_render_cache_invalidate(db)
    await db.commit()
    return _photo_out(photo), True


async def _get_photo(db: AsyncSession, album_id: str, photo_id: str) -> AlbumPhoto:
    photo = await db.get(AlbumPhoto, photo_id)
    if photo is None or photo.album_id != album_id:
        raise _photo_not_found(photo_id)
    return photo


async def update_photo(
    db: AsyncSession,
    *,
    actor: str,
    album_id: str,
    photo_id: str,
    body: AlbumPhotoUpdate,
    request_id: str | None = None,
    expected_revision: str | None = None,
) -> AlbumPhotoOut:
    # The album first, like every other photo write, so that two of them cannot deadlock.
    album = await _get_album(db, album_id, for_update=True)
    await ensure_record_revision(db, AlbumPhoto, photo_id, expected_revision)
    photo = await _get_photo(db, album_id, photo_id)
    changes = body.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(photo, field, value)
    album.updated_at = datetime.now(UTC)
    await write_audit_entry(
        db,
        actor=actor,
        action="album_photo_updated",
        resource_type="photo_album",
        resource_id=album_id,
        request_id=request_id,
        details={"photo_id": photo_id, "fields_changed": sorted(changes)},
    )
    await notify_render_cache_invalidate(db)
    await db.commit()
    await db.refresh(photo)
    return _photo_out(photo)


async def delete_photo(
    db: AsyncSession,
    *,
    actor: str,
    album_id: str,
    photo_id: str,
    request_id: str | None = None,
    expected_revision: str | None = None,
) -> dict:
    await album_photo_files.lock(db)
    album = await _get_album(db, album_id, for_update=True)
    await ensure_record_revision(db, AlbumPhoto, photo_id, expected_revision)
    photo = next((photo for photo in album.photos if photo.id == photo_id), None)
    if photo is None:
        raise _photo_not_found(photo_id)
    files = _files_of([photo])
    album.photos.remove(photo)
    await _retire_files(db, files)
    album.updated_at = datetime.now(UTC)
    await write_audit_entry(
        db,
        actor=actor,
        action="album_photo_deleted",
        resource_type="photo_album",
        resource_id=album_id,
        request_id=request_id,
        details={"photo_id": photo_id},
    )
    await notify_render_cache_invalidate(db)
    await db.commit()
    return {"deleted": True, "id": photo_id}


async def reorder_photos(
    db: AsyncSession, *, actor: str, album_id: str, ordered_ids: list[str], request_id: str | None = None
) -> PhotoAlbumDetailOut:
    """Atomically reassign ``position`` (0..N-1) to match *ordered_ids*, which must name every photo of the album
    exactly once. A partial or stale list is a 409, not a silent reorder of a subset."""
    if len(ordered_ids) != len(set(ordered_ids)):
        raise ValidationFailedError("ordered_ids contains duplicates.")
    album = await _get_album(db, album_id, for_update=True)
    photos = {photo.id: photo for photo in album.photos}
    if set(ordered_ids) != set(photos):
        raise ConflictError(
            "ordered_ids must name every photo of the album exactly once; the list is stale — reload and retry.",
            code="photo_order_stale",
        )
    await assign_positions(db, photos, ordered_ids, attribute="position")
    album.updated_at = datetime.now(UTC)
    await write_audit_entry(
        db,
        actor=actor,
        action="album_photos_reordered",
        resource_type="photo_album",
        resource_id=album_id,
        request_id=request_id,
        details={"ordered_ids": ordered_ids},
    )
    await notify_render_cache_invalidate(db)
    await db.commit()
    db.expire_all()
    return _detail_out(await _get_album(db, album_id), await _edition(db, album.edition_id))


# ------------------------------------------------------------------------------------------- public


def is_public(album: PhotoAlbum, edition: Edition) -> bool:
    """The one rule: the album is published, so is its edition, and there is something to show."""
    return album.published and edition.published and bool(album.photos)


def _public_photo(photo: AlbumPhoto, locale: str | None) -> PhotoPublicOut:
    alt, caption = photo.localized(locale)
    return PhotoPublicOut(
        id=photo.id,
        alt=alt,
        caption=caption,
        width=photo.width,
        height=photo.height,
        renditions=[
            PhotoRenditionPublicOut(
                width=rendition.width, height=rendition.height, url=public_photo_url(photo.id, rendition.width)
            )
            for rendition in photo.renditions
        ],
    )


def _public_album(album: PhotoAlbum, edition: Edition, locale: str | None) -> dict:
    title, description = album.localized(locale)
    return {
        "id": album.id,
        "title": title,
        "description": description,
        "edition_id": edition.id,
        "edition_year": edition.year,
        "edition_month": edition.month,
        "edition_type": edition.edition_type,
        "edition_archived": past_editions_service.is_public(edition),
        "photo_count": len(album.photos),
        "cover": _public_photo(album.photos[0], locale),
        "updated_at": max([album.updated_at, *(photo.created_at for photo in album.photos)]),
    }


async def _public_rows(
    db: AsyncSession, *, album_id: str | None = None, edition_id: str | None = None
) -> list[tuple[PhotoAlbum, Edition]]:
    """Every public album with its edition, newest edition first, then in creation order."""
    stmt = (
        select(PhotoAlbum, Edition)
        .join(Edition, Edition.id == PhotoAlbum.edition_id)
        .options(selectinload(Edition.events))
        .where(PhotoAlbum.published.is_(True), Edition.published.is_(True))
    )
    if album_id is not None:
        stmt = stmt.where(PhotoAlbum.id == album_id)
    if edition_id is not None:
        stmt = stmt.where(PhotoAlbum.edition_id == edition_id)
    return _newest_first(
        [(album, edition) for album, edition in (await db.execute(stmt)).all() if is_public(album, edition)]
    )


async def list_public(
    db: AsyncSession, locale: str | None, *, edition_id: str | None = None
) -> list[PhotoAlbumPublicOut]:
    """The albums visitors can see, newest edition first, with their cover and photo count."""
    return [
        PhotoAlbumPublicOut(**_public_album(album, edition, locale))
        for album, edition in await _public_rows(db, edition_id=edition_id)
    ]


async def get_public(db: AsyncSession, album_id: str, locale: str | None) -> PhotoAlbumPublicDetailOut:
    """One public album with all its photos; an unpublished, empty or unknown one is a 404."""
    rows = await _public_rows(db, album_id=album_id)
    if not rows:
        raise _album_not_found(album_id)
    album, edition = rows[0]
    return PhotoAlbumPublicDetailOut(
        **_public_album(album, edition, locale), photos=[_public_photo(photo, locale) for photo in album.photos]
    )


async def last_modified(db: AsyncSession) -> datetime | None:
    """When a public album last changed; ``None`` while none is public."""
    rows = await _public_rows(db)
    return max((_public_album(album, edition, None)["updated_at"] for album, edition in rows), default=None)


async def photo_for_serving(db: AsyncSession, photo_id: str, width: int, *, include_unpublished: bool):
    """The photo's rendition and the path of its file. A visitor (``include_unpublished=False``) gets a 404 for a
    photo of an album that is not public, indistinguishable from an unknown photo or width."""
    photo = await db.get(AlbumPhoto, photo_id)
    if photo is None:
        raise _photo_not_found(photo_id)
    if not include_unpublished:
        album = await db.get(PhotoAlbum, photo.album_id)
        edition = await db.get(Edition, album.edition_id) if album is not None else None
        if album is None or edition is None or not is_public(album, edition):
            raise _photo_not_found(photo_id)
    rendition = next((rendition for rendition in photo.renditions if rendition.width == width), None)
    path = album_photo_files.path_of(rendition.file) if rendition is not None else None
    if rendition is None or path is None:
        raise _photo_not_found(photo_id)
    return rendition, path
