"""Transactional announcement management shared by API adapters."""

from datetime import UTC, datetime

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import make_id
from app.db.dialect_functions import assign_positions
from app.models import Announcement
from app.schemas import AnnouncementCreate, AnnouncementOut, AnnouncementUpdate, AnnouncementWrite
from app.services.audit_service import write_audit_entry
from app.services.errors import NotFoundError, ValidationFailedError
from app.services.record_revision import ensure_record_revision


def to_out(item: Announcement) -> AnnouncementOut:
    return AnnouncementOut.model_validate(item, from_attributes=True)


async def list_all(db: AsyncSession) -> list[AnnouncementOut]:
    result = await db.execute(select(Announcement).order_by(Announcement.sort_order))
    return [to_out(item) for item in result.scalars()]


async def _create_uncommitted(
    db: AsyncSession, *, actor: str, body: AnnouncementCreate, request_id: str | None
) -> Announcement:
    """Insert one announcement and its audit entries without committing.

    Split out of ``create`` so ``app.services.composer_service`` (#942) can
    create/publish an announcement as one delivery channel within its own
    larger send transaction (which also enqueues push jobs and transitions
    the composed message's state) — ``create`` below commits on its own,
    which would end that transaction early.
    """
    # Serialize the short max-plus-one allocation. Without this transaction-level
    # lock, two valid concurrent creates can choose the same sort_order and one
    # leaks the deferred unique-constraint failure at commit.
    await db.execute(select(func.pg_advisory_xact_lock(945)))
    maximum = (await db.execute(select(func.max(Announcement.sort_order)))).scalar_one()
    values = body.model_dump()
    values.update(id=make_id("ann"), sort_order=0 if maximum is None else maximum + 1)
    item = Announcement(**values)
    if item.published:
        item.published_at, item.published_by = datetime.now(UTC), actor
    db.add(item)
    await write_audit_entry(
        db,
        actor=actor,
        action="announcement_created",
        resource_type="announcement",
        resource_id=item.id,
        request_id=request_id,
        details={"published": item.published},
    )
    if item.published:
        await write_audit_entry(
            db,
            actor=actor,
            action="announcement_published",
            resource_type="announcement",
            resource_id=item.id,
            request_id=request_id,
        )
    return item


async def create(db: AsyncSession, *, actor: str, body: AnnouncementCreate, request_id: str | None) -> AnnouncementOut:
    item = await _create_uncommitted(db, actor=actor, body=body, request_id=request_id)
    await db.commit()
    await db.refresh(item)
    return to_out(item)


async def update(
    db: AsyncSession,
    *,
    actor: str,
    item_id: str,
    body: AnnouncementUpdate,
    request_id: str | None,
    expected_revision: str | None = None,
) -> AnnouncementOut:
    await ensure_record_revision(db, Announcement, item_id, expected_revision)
    item = await db.get(Announcement, item_id)
    if item is None:
        raise NotFoundError(f"Announcement '{item_id}' not found.")
    was_published = item.published
    # Validate the merged state before mutating: a partial update may change a single translation.
    fields_set = body.model_fields_set
    merged = {name: getattr(item, name) for name in AnnouncementWrite.model_fields}
    merged.update(body.model_dump(include=fields_set))
    try:
        validated = AnnouncementWrite.model_validate(merged)
    except ValidationError as exc:
        raise ValidationFailedError(
            "; ".join(error["msg"].removeprefix("Value error, ") for error in exc.errors())
        ) from exc
    for name in AnnouncementWrite.model_fields:
        setattr(item, name, getattr(validated, name))
    await write_audit_entry(
        db,
        actor=actor,
        action="announcement_updated",
        resource_type="announcement",
        resource_id=item.id,
        request_id=request_id,
    )
    if item.published != was_published:
        action = "announcement_published" if item.published else "announcement_unpublished"
        if item.published:
            item.published_at, item.published_by = datetime.now(UTC), actor
        await write_audit_entry(
            db,
            actor=actor,
            action=action,
            resource_type="announcement",
            resource_id=item.id,
            request_id=request_id,
        )
    await db.commit()
    await db.refresh(item)
    return to_out(item)


async def reorder(
    db: AsyncSession, *, actor: str, ordered_ids: list[str], request_id: str | None
) -> list[AnnouncementOut]:
    result = await db.execute(select(Announcement).with_for_update())
    items = list(result.scalars())
    if len(set(ordered_ids)) != len(ordered_ids) or set(ordered_ids) != {item.id for item in items}:
        raise ValidationFailedError("ordered_ids must contain every announcement ID exactly once.")
    by_id = {item.id: item for item in items}
    await assign_positions(db, by_id, ordered_ids)
    await write_audit_entry(
        db,
        actor=actor,
        action="announcements_reordered",
        resource_type="announcement",
        resource_id="collection",
        request_id=request_id,
        details={"ordered_ids": ordered_ids},
    )
    await db.commit()
    return [to_out(by_id[item_id]) for item_id in ordered_ids]


async def delete(
    db: AsyncSession, *, actor: str, item_id: str, request_id: str | None, expected_revision: str | None = None
) -> None:
    await ensure_record_revision(db, Announcement, item_id, expected_revision)
    item = await db.get(Announcement, item_id)
    if item is None:
        raise NotFoundError(f"Announcement '{item_id}' not found.")
    await db.delete(item)
    await write_audit_entry(
        db,
        actor=actor,
        action="announcement_deleted",
        resource_type="announcement",
        resource_id=item_id,
        request_id=request_id,
    )
    await db.commit()
