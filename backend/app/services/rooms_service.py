"""Shared application-service operations for rooms.

Used by both ``app.routers.rooms`` (REST) and ``app.mcp.admin.rooms`` (MCP).
See ``app/services/layouts_service.py`` for the pattern this follows and
``app/services/errors.py`` for the exception convention each adapter
translates at its own boundary.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import make_id
from app.models import Layout, Room, Venue
from app.schemas import RoomBulkOut, RoomCreate, RoomOut, RoomUpdate
from app.services import archiving
from app.services.audit_service import write_audit_entry
from app.services.errors import ConflictError, NotFoundError
from app.services.idempotency import (
    check_idempotency_key,
    commit_with_idempotency_guard,
    hash_request,
    record_idempotency_key,
)
from app.services.record_revision import ensure_record_revision
from app.services.serializers import room_to_out

_BULK_SCOPE = "rooms.bulk_create"


async def create_room(db: AsyncSession, *, actor: str, body: RoomCreate, request_id: str | None = None) -> RoomOut:
    venue = await db.execute(select(Venue).where(Venue.id == body.venue_id))
    if venue.scalar_one_or_none() is None:
        raise NotFoundError(f"Venue '{body.venue_id}' not found.")

    r = Room(
        id=make_id("room"),
        venue_id=body.venue_id,
        name=body.name,
        width_m=body.width_m,
        length_m=body.length_m,
        color=body.color,
        dimensions_placeholder=False,
    )
    db.add(r)
    await write_audit_entry(
        db,
        actor=actor,
        action="room_created",
        resource_type="room",
        resource_id=r.id,
        request_id=request_id,
        details={"name": r.name, "venue_id": r.venue_id},
    )
    await db.commit()
    await db.refresh(r)
    return room_to_out(r)


async def bulk_create_rooms(
    db: AsyncSession,
    *,
    actor: str,
    items: list[RoomCreate],
    idempotency_key: str | None = None,
    request_id: str | None = None,
) -> dict:
    """Create several rooms in a single transaction; all-or-nothing (#837).

    See ``app.services.idempotency`` for the retry-safety contract of
    ``idempotency_key``.
    """
    request_hash = hash_request([item.model_dump(mode="json") for item in items])
    if idempotency_key:
        cached = await check_idempotency_key(
            db, scope=_BULK_SCOPE, key=idempotency_key, actor=actor, request_hash=request_hash
        )
        if cached is not None:
            return cached

    venue_ids = {item.venue_id for item in items}
    found = await db.execute(select(Venue.id).where(Venue.id.in_(venue_ids)))
    missing = venue_ids - set(found.scalars().all())
    if missing:
        raise NotFoundError(f"Venue(s) not found: {sorted(missing)}.")

    rows = [
        Room(
            id=make_id("room"),
            venue_id=item.venue_id,
            name=item.name,
            width_m=item.width_m,
            length_m=item.length_m,
            color=item.color,
            dimensions_placeholder=False,
        )
        for item in items
    ]
    db.add_all(rows)
    await db.flush()

    for r in rows:
        await write_audit_entry(
            db,
            actor=actor,
            action="room_created",
            resource_type="room",
            resource_id=r.id,
            request_id=request_id,
            details={"name": r.name, "venue_id": r.venue_id, "bulk": True},
        )

    response = {"items": [room_to_out(r) for r in rows]}
    if idempotency_key:
        record_idempotency_key(
            db,
            scope=_BULK_SCOPE,
            key=idempotency_key,
            actor=actor,
            request_hash=request_hash,
            response_body=RoomBulkOut.model_validate(response).model_dump(),
        )
    await commit_with_idempotency_guard(db, idempotency_key=idempotency_key)
    return response


async def list_rooms(db: AsyncSession, venue_id: str | None = None) -> list[RoomOut]:
    stmt = select(Room).order_by(Room.created_at, Room.id)
    if venue_id is not None:
        stmt = stmt.where(Room.venue_id == venue_id)
    result = await db.execute(stmt)
    return [room_to_out(r) for r in result.scalars().all()]


async def get_room(db: AsyncSession, room_id: str) -> RoomOut:
    r = await db.get(Room, room_id)
    if r is None:
        raise NotFoundError(f"Room '{room_id}' not found.")
    return room_to_out(r)


async def update_room(
    db: AsyncSession,
    *,
    actor: str,
    room_id: str,
    body: RoomUpdate,
    request_id: str | None = None,
    expected_revision: str | None = None,
) -> RoomOut:
    await ensure_record_revision(db, Room, room_id, expected_revision)
    r = (
        await db.execute(
            select(Room).where(Room.id == room_id).with_for_update().execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if r is None:
        raise NotFoundError(f"Room '{room_id}' not found.")
    if "venue_id" in body.model_fields_set and body.venue_id != r.venue_id:
        if (await db.execute(select(Layout.id).where(Layout.room_id == room_id).limit(1))).first():
            raise ConflictError("Remove this room's event plans before changing its venue.")
        venue = await db.execute(select(Venue).where(Venue.id == body.venue_id))
        if venue.scalar_one_or_none() is None:
            raise NotFoundError(f"Venue '{body.venue_id}' not found.")
    for field in body.model_fields_set:
        setattr(r, field, getattr(body, field))
    # An explicit width/length update means the value is now a deliberate,
    # measured dimension rather than an unconfirmed placeholder.
    if "width_m" in body.model_fields_set or "length_m" in body.model_fields_set:
        r.dimensions_placeholder = False
    await write_audit_entry(
        db,
        actor=actor,
        action="room_updated",
        resource_type="room",
        resource_id=r.id,
        request_id=request_id,
        details={"fields_changed": sorted(body.model_fields_set)},
    )
    await db.commit()
    await db.refresh(r)
    return room_to_out(r)


async def set_room_archived(
    db: AsyncSession, *, actor: str, room_id: str, archived: bool, request_id: str | None = None
) -> RoomOut:
    """Archive or restore a room; convergent, a repeat changes nothing and writes no second audit entry."""
    r = (
        await db.execute(
            select(Room).where(Room.id == room_id).with_for_update().execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if r is None:
        raise NotFoundError(f"Room '{room_id}' not found.")
    await archiving.set_archived(
        db, r, archived=archived, actor=actor, resource_type="room", resource_id=r.id, request_id=request_id
    )
    return room_to_out(r)


async def delete_room(
    db: AsyncSession, *, actor: str, room_id: str, request_id: str | None = None, expected_revision: str | None = None
) -> dict:
    await ensure_record_revision(db, Room, room_id, expected_revision)
    r = await db.get(Room, room_id)
    if r is None:
        raise NotFoundError(f"Room '{room_id}' not found.")
    # Lock the room row so a concurrent layout creation (see layouts_service.create_layout
    # and copy_layout) can't insert a new layout for this room between our check
    # and the delete below, which would otherwise cascade-delete it silently.
    await db.execute(select(Room.id).where(Room.id == room_id).with_for_update())
    layouts_in_use = await db.execute(select(Layout).where(Layout.room_id == room_id).limit(1))
    if layouts_in_use.scalars().first() is not None:
        raise ConflictError("Cannot delete: layouts are still using this room.", code="room_has_layouts")
    await db.delete(r)
    await write_audit_entry(
        db,
        actor=actor,
        action="room_deleted",
        resource_type="room",
        resource_id=room_id,
        request_id=request_id,
        details={},
    )
    await db.commit()
    return {"deleted": True, "id": room_id}
