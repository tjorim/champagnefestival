"""Press mentions for the public "In the news" page (#1805, step 6 of #1670).

Used by ``app.routers.news`` (REST), ``app.mcp.admin.news`` (MCP) and the public page registry
(``app.services.public_page_news``). One row per mention, edited in place. ``published`` is the one visibility
switch: an unpublished item is in no public endpoint, page or sitemap. The list is ordered by the article's date,
newest first, so "reordering" is editing ``published_on``; there is no manual order.

The optional image is file-backed and follows ``docs/file-storage-contract.md`` (see
``app.services.news_images``): every operation that writes a file or adds or drops a reference to one takes the
news image advisory lock (1805) before it touches the row, writes the new file before the commit and deletes the
old one after it.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import make_id
from app.models import NewsItem
from app.schemas import NewsItemCreate, NewsItemOut, NewsItemPublicOut, NewsItemUpdate
from app.services import news_images
from app.services.audit_service import write_audit_entry
from app.services.errors import NotFoundError
from app.services.public_render_cache import notify_render_cache_invalidate
from app.services.record_revision import ensure_record_revision

_ORDER = (NewsItem.published_on.desc(), NewsItem.created_at.desc(), NewsItem.id)


def _not_found(item_id: str) -> NotFoundError:
    return NotFoundError(f"News item '{item_id}' not found.", code="news_item_not_found")


async def list_items(db: AsyncSession) -> list[NewsItemOut]:
    """Every item and every language, published or not, newest article first (admin shape)."""
    return [NewsItemOut.model_validate(item) for item in (await db.scalars(select(NewsItem).order_by(*_ORDER))).all()]


async def _published(db: AsyncSession) -> list[NewsItem]:
    return list((await db.scalars(select(NewsItem).where(NewsItem.published.is_(True)).order_by(*_ORDER))).all())


def to_public_out(item: NewsItem, locale: str | None) -> NewsItemPublicOut:
    title, excerpt = item.localized(locale)
    return NewsItemPublicOut(
        id=item.id,
        title=title,
        outlet=item.outlet,
        published_on=item.published_on,
        url=item.url,
        excerpt=excerpt,
        image=item.image if news_images.is_managed(item.image) else None,
    )


async def list_published(db: AsyncSession, locale: str | None) -> list[NewsItemPublicOut]:
    """The items visitors can see, newest article first, with their text resolved for *locale*."""
    return [to_public_out(item, locale) for item in await _published(db)]


async def last_modified(db: AsyncSession) -> date | None:
    """When a published item last changed (the sitemap's ``lastmod``); ``None`` while nothing is published."""
    return max((item.updated_at.date() for item in await _published(db)), default=None)


async def require_item(db: AsyncSession, item_id: str) -> None:
    """Raise ``NotFoundError`` for an unknown item, before an upload is read."""
    if await db.get(NewsItem, item_id) is None:
        raise _not_found(item_id)


async def _get_for_update(db: AsyncSession, item_id: str) -> NewsItem:
    item = (await db.execute(select(NewsItem).where(NewsItem.id == item_id).with_for_update())).scalar_one_or_none()
    if item is None:
        raise _not_found(item_id)
    return item


async def create_item(
    db: AsyncSession, *, actor: str, body: NewsItemCreate, request_id: str | None = None
) -> NewsItemOut:
    item = NewsItem(id=make_id("news"), **body.model_dump())
    db.add(item)
    await write_audit_entry(
        db,
        actor=actor,
        action="news_item_created",
        resource_type="news_item",
        resource_id=item.id,
        request_id=request_id,
        details={"title": item.title_nl, "published": item.published},
    )
    await notify_render_cache_invalidate(db)
    await db.commit()
    await db.refresh(item)
    return NewsItemOut.model_validate(item)


async def update_item(
    db: AsyncSession,
    *,
    actor: str,
    item_id: str,
    body: NewsItemUpdate,
    request_id: str | None = None,
    expected_revision: str | None = None,
) -> NewsItemOut:
    await ensure_record_revision(db, NewsItem, item_id, expected_revision)
    item = await _get_for_update(db, item_id)
    changes = body.model_dump(exclude_unset=True)
    for field, value in changes.items():
        if field == "published" and value is None:
            continue  # `published: null` leaves the flag alone, like an omitted field
        setattr(item, field, value)
    await write_audit_entry(
        db,
        actor=actor,
        action="news_item_updated",
        resource_type="news_item",
        resource_id=item.id,
        request_id=request_id,
        details={"fields_changed": sorted(changes), "published": item.published},
    )
    await notify_render_cache_invalidate(db)
    await db.commit()
    await db.refresh(item)
    return NewsItemOut.model_validate(item)


async def delete_item(
    db: AsyncSession, *, actor: str, item_id: str, request_id: str | None = None, expected_revision: str | None = None
) -> dict:
    # Dropping the last reference to a file: lock first, delete the file only after the commit.
    await news_images.lock(db)
    await ensure_record_revision(db, NewsItem, item_id, expected_revision)
    item = await _get_for_update(db, item_id)
    title = item.title_nl
    image = item.image
    await db.delete(item)
    await news_images.retire(db, image)
    await write_audit_entry(
        db,
        actor=actor,
        action="news_item_deleted",
        resource_type="news_item",
        resource_id=item_id,
        request_id=request_id,
        details={"title": title},
    )
    await notify_render_cache_invalidate(db)
    await db.commit()
    return {"deleted": True, "id": item_id}


async def set_image(
    db: AsyncSession, *, actor: str, item_id: str, data: bytes, request_id: str | None = None
) -> NewsItemOut:
    """Replace the item's image with *data* (validated by ``news_images.encode``). The old file goes after the commit."""
    await news_images.lock(db)
    item = await _get_for_update(db, item_id)
    previous = item.image
    item.image = news_images.add(db, data)
    await news_images.retire(db, previous)
    return await _commit_image_change(db, item, actor=actor, operation="upload", request_id=request_id)


async def clear_image(db: AsyncSession, *, actor: str, item_id: str, request_id: str | None = None) -> NewsItemOut:
    """Remove the item's image. Clearing an item without one changes nothing."""
    await news_images.lock(db)
    item = await _get_for_update(db, item_id)
    previous = item.image
    if previous is None:
        return NewsItemOut.model_validate(item)
    item.image = None
    await news_images.retire(db, previous)
    return await _commit_image_change(db, item, actor=actor, operation="clear", request_id=request_id)


async def _commit_image_change(
    db: AsyncSession, item: NewsItem, *, actor: str, operation: str, request_id: str | None
) -> NewsItemOut:
    await write_audit_entry(
        db,
        actor=actor,
        action="news_item_image_updated",
        resource_type="news_item",
        resource_id=item.id,
        request_id=request_id,
        details={"operation": operation},
    )
    await notify_render_cache_invalidate(db)
    await db.commit()
    await db.refresh(item)
    return NewsItemOut.model_validate(item)
