"""Press kit downloads for the public press kit page (#1806, step 7 of #1670).

Used by ``app.routers.press_kit`` (REST), ``app.mcp.admin.press_kit`` (MCP) and the public page registry
(``app.services.public_page_press``). One row per download, edited in place. ``published`` is the one visibility
switch: an unpublished item is in no public endpoint, page or sitemap, **and its file cannot be downloaded**.
The order is the manual ``position``, changed only by ``reorder_items``.

The file is private and follows ``docs/file-storage-contract.md`` (see ``app.services.press_kit_files``): every
operation that writes a file or drops a reference to one takes the press kit advisory lock (1806) before it touches
the row, writes the new file before the commit and deletes the old one after it. An item can only be published
while it has a file; the table checks it as well.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import make_id
from app.db.dialect_functions import assign_positions
from app.models import PressKitItem
from app.schemas import (
    PressKitItemCreate,
    PressKitItemOut,
    PressKitItemPublicOut,
    PressKitItemUpdate,
)
from app.services import press_kit_files
from app.services.audit_service import write_audit_entry
from app.services.errors import ConflictError, NotFoundError, ValidationFailedError
from app.services.press_kit_files import FileKind
from app.services.public_render_cache import notify_render_cache_invalidate
from app.services.record_revision import ensure_record_revision

DOWNLOAD_PATH = "/api/press-kit/{item_id}/download"
# A concurrent create can race this one for the same next position; the unique constraint catches that at commit.
_MAX_APPEND_ATTEMPTS = 5


def _not_found(item_id: str) -> NotFoundError:
    return NotFoundError(f"Press kit item '{item_id}' not found.", code="press_kit_item_not_found")


def download_url(item_id: str) -> str:
    return DOWNLOAD_PATH.format(item_id=item_id)


async def list_items(db: AsyncSession) -> list[PressKitItemOut]:
    """Every item and every language, published or not, in display order (admin shape)."""
    rows = await db.scalars(select(PressKitItem).order_by(PressKitItem.position))
    return [PressKitItemOut.model_validate(item) for item in rows.all()]


async def _published(db: AsyncSession) -> list[PressKitItem]:
    rows = await db.scalars(
        select(PressKitItem)
        .where(PressKitItem.published.is_(True), PressKitItem.file.is_not(None))
        .order_by(PressKitItem.position)
    )
    return list(rows.all())


def to_public_out(item: PressKitItem, locale: str | None) -> PressKitItemPublicOut:
    title, description = item.localized(locale)
    return PressKitItemPublicOut(
        id=item.id,
        title=title,
        description=description,
        file_type=item.file_type or "",
        file_size=item.file_size or 0,
        download_url=download_url(item.id),
    )


async def list_published(db: AsyncSession, locale: str | None) -> list[PressKitItemPublicOut]:
    """The downloads visitors can see, in display order, with their text resolved for *locale*."""
    return [to_public_out(item, locale) for item in await _published(db)]


async def last_modified(db: AsyncSession) -> date | None:
    """When a published item last changed (the sitemap's ``lastmod``); ``None`` while nothing is published."""
    return max((item.updated_at.date() for item in await _published(db)), default=None)


async def require_item(db: AsyncSession, item_id: str) -> None:
    """Raise ``NotFoundError`` for an unknown item, before an upload is read."""
    if await db.get(PressKitItem, item_id) is None:
        raise _not_found(item_id)


async def _get_for_update(db: AsyncSession, item_id: str) -> PressKitItem:
    stmt = select(PressKitItem).where(PressKitItem.id == item_id).with_for_update()
    item = (await db.execute(stmt)).scalar_one_or_none()
    if item is None:
        raise _not_found(item_id)
    return item


async def create_item(
    db: AsyncSession, *, actor: str, body: PressKitItemCreate, request_id: str | None = None
) -> PressKitItemOut:
    for _attempt in range(_MAX_APPEND_ATTEMPTS):
        current_max = (await db.execute(select(func.max(PressKitItem.position)))).scalar_one()
        item = PressKitItem(
            id=make_id("press"),
            **body.model_dump(),
            position=0 if current_max is None else current_max + 1,
            published=False,
        )
        db.add(item)
        await write_audit_entry(
            db,
            actor=actor,
            action="press_kit_item_created",
            resource_type="press_kit_item",
            resource_id=item.id,
            request_id=request_id,
            details={"title": item.title_nl},
        )
        try:
            await notify_render_cache_invalidate(db)
            await db.commit()
        except IntegrityError:
            await db.rollback()
            continue
        await db.refresh(item)
        return PressKitItemOut.model_validate(item)
    raise ConflictError("Could not assign a unique display position for the new item; please retry.")


async def update_item(
    db: AsyncSession,
    *,
    actor: str,
    item_id: str,
    body: PressKitItemUpdate,
    request_id: str | None = None,
    expected_revision: str | None = None,
) -> PressKitItemOut:
    await ensure_record_revision(db, PressKitItem, item_id, expected_revision)
    item = await _get_for_update(db, item_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("published") and item.file is None:
        raise ValidationFailedError("Upload a file before publishing this item.", code="press_kit_file_required")
    for field, value in changes.items():
        if field == "published" and value is None:
            continue  # `published: null` leaves the flag alone, like an omitted field
        setattr(item, field, value)
    await write_audit_entry(
        db,
        actor=actor,
        action="press_kit_item_updated",
        resource_type="press_kit_item",
        resource_id=item.id,
        request_id=request_id,
        details={"fields_changed": sorted(changes), "published": item.published},
    )
    await notify_render_cache_invalidate(db)
    await db.commit()
    await db.refresh(item)
    return PressKitItemOut.model_validate(item)


async def delete_item(
    db: AsyncSession, *, actor: str, item_id: str, request_id: str | None = None, expected_revision: str | None = None
) -> dict:
    # Dropping the last reference to a file: lock first, delete the file only after the commit.
    await press_kit_files.lock(db)
    await ensure_record_revision(db, PressKitItem, item_id, expected_revision)
    item = await _get_for_update(db, item_id)
    title = item.title_nl
    file = item.file
    await db.delete(item)
    await press_kit_files.retire(db, file)
    await write_audit_entry(
        db,
        actor=actor,
        action="press_kit_item_deleted",
        resource_type="press_kit_item",
        resource_id=item_id,
        request_id=request_id,
        details={"title": title},
    )
    await notify_render_cache_invalidate(db)
    await db.commit()
    return {"deleted": True, "id": item_id}


async def set_file(
    db: AsyncSession,
    *,
    actor: str,
    item_id: str,
    data: bytes,
    kind: FileKind,
    request_id: str | None = None,
) -> PressKitItemOut:
    """Replace the item's file with *data* (validated by ``press_kit_files.validate``). The old file goes after the commit."""
    await press_kit_files.lock(db)
    item = await _get_for_update(db, item_id)
    previous = item.file
    item.file = press_kit_files.add(db, data, kind)
    item.file_type = kind.media_type
    item.file_size = len(data)
    await press_kit_files.retire(db, previous)
    await write_audit_entry(
        db,
        actor=actor,
        action="press_kit_item_file_updated",
        resource_type="press_kit_item",
        resource_id=item.id,
        request_id=request_id,
        details={"operation": "replace" if previous else "upload", "file_type": kind.media_type, "size": len(data)},
    )
    await notify_render_cache_invalidate(db)
    await db.commit()
    await db.refresh(item)
    return PressKitItemOut.model_validate(item)


async def reorder_items(
    db: AsyncSession, *, actor: str, ordered_ids: list[str], request_id: str | None = None
) -> list[PressKitItemOut]:
    """Atomically reassign ``position`` (0..N-1) to match *ordered_ids*, which must name every item exactly once.

    A partial or stale list (an item created or deleted by someone else since the caller loaded it) is a 409, not
    a silent reorder of a subset: the loser of a race reloads instead of getting a merged result.
    """
    if len(ordered_ids) != len(set(ordered_ids)):
        raise ValidationFailedError("ordered_ids contains duplicates.")
    result = await db.execute(select(PressKitItem).order_by(PressKitItem.position).with_for_update())
    items = {item.id: item for item in result.scalars().all()}
    if set(ordered_ids) != set(items):
        raise ConflictError(
            "ordered_ids must name every existing item exactly once; the list is stale — reload and retry.",
            code="press_kit_order_stale",
        )
    await assign_positions(db, items, ordered_ids, attribute="position")
    await write_audit_entry(
        db,
        actor=actor,
        action="press_kit_items_reordered",
        resource_type="press_kit_item",
        resource_id="press_kit_items",
        request_id=request_id,
        details={"ordered_ids": ordered_ids},
    )
    await notify_render_cache_invalidate(db)
    await db.commit()
    return await list_items(db)


def download_name(title: str, kind_extension: str) -> str:
    """A safe download name: the Dutch title reduced to ``[a-z0-9-]`` plus the file's real extension."""
    folded = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", folded.lower()).strip("-")[:80].strip("-")
    return f"{slug or 'download'}.{kind_extension}"


async def get_download(db: AsyncSession, item_id: str, *, include_unpublished: bool) -> tuple[PressKitItem, Path]:
    """The item and its file path for a download. A visitor (``include_unpublished=False``) gets a 404 for an item
    that is unpublished, has no file, or whose file is gone, indistinguishable from an unknown one."""
    item = await db.get(PressKitItem, item_id)
    if item is None or (not item.published and not include_unpublished):
        raise _not_found(item_id)
    path = press_kit_files.path_of(item.file)
    if path is None:
        raise _not_found(item_id)
    return item, path
