"""Admin (write) MCP tool implementations for room management.

Mirrors ``app.routers.rooms``. Business logic lives in
``app.services.rooms_service`` and is shared with the REST router.
"""

from __future__ import annotations

from typing import Any

from app.mcp.utils import MCPToolError, dump_response, revision_conflict, saved, validate_with_schema, with_revisions
from app.models import Room
from app.schemas import RoomBulkCreate, RoomCreate, RoomUpdate
from app.services import rooms_service
from app.services.errors import RevisionConflictError, ServiceError
from app.services.record_revision import record_revisions


async def create_room(
    session_factory: Any,
    actor: str,
    *,
    name: str,
    venue_id: str,
    width_m: float,
    length_m: float,
    color: str = "#6c757d",
) -> dict:
    body = validate_with_schema(
        RoomCreate,
        name=name,
        venue_id=venue_id,
        width_m=width_m,
        length_m=length_m,
        color=color,
    )
    async with session_factory() as db:
        try:
            return dump_response(await rooms_service.create_room(db, actor=actor, body=body))
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def bulk_create_rooms(
    session_factory: Any,
    actor: str,
    *,
    items: list[RoomCreate],
    idempotency_key: str | None = None,
) -> dict:
    # Reuse RoomBulkCreate's Field(min_length=1, max_length=200) so the MCP
    # surface enforces the same batch-size bound as the REST endpoint (#837
    # review) instead of a second, easily-drifting magic number.
    validate_with_schema(RoomBulkCreate, items=items, idempotency_key=idempotency_key)
    async with session_factory() as db:
        try:
            return dump_response(
                await rooms_service.bulk_create_rooms(db, actor=actor, items=items, idempotency_key=idempotency_key)
            )
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def list_rooms(session_factory: Any, venue_id: str | None = None) -> dict:
    async with session_factory() as db:
        revisions = await record_revisions(db, Room)
        return {"rooms": with_revisions(dump_response(await rooms_service.list_rooms(db, venue_id)), revisions)}


async def get_room(session_factory: Any, room_id: str) -> dict:
    async with session_factory() as db:
        try:
            revisions = await record_revisions(db, Room, [room_id])
            [item] = with_revisions([dump_response(await rooms_service.get_room(db, room_id))], revisions)
            return item
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def update_room(
    session_factory: Any,
    actor: str,
    room_id: str,
    *,
    venue_id: str | None = None,
    name: str | None = None,
    width_m: float | None = None,
    length_m: float | None = None,
    color: str | None = None,
    expected_revision: str | None = None,
) -> dict:
    provided = {
        k: v
        for k, v in {
            "venue_id": venue_id,
            "name": name,
            "width_m": width_m,
            "length_m": length_m,
            "color": color,
        }.items()
        if v is not None
    }
    body = validate_with_schema(RoomUpdate, **provided)
    async with session_factory() as db:
        try:
            return await saved(
                dump_response(
                    await rooms_service.update_room(
                        db, actor=actor, room_id=room_id, body=body, expected_revision=expected_revision
                    )
                ),
                get_room(session_factory, room_id),
            )
        except RevisionConflictError:
            return revision_conflict(await get_room(session_factory, room_id))
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def delete_room(session_factory: Any, actor: str, room_id: str, *, expected_revision: str | None = None) -> dict:
    async with session_factory() as db:
        try:
            return await rooms_service.delete_room(
                db, actor=actor, room_id=room_id, expected_revision=expected_revision
            )
        except RevisionConflictError:
            return revision_conflict(await get_room(session_factory, room_id))
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def set_room_archived(session_factory: Any, actor: str, room_id: str, *, archived: bool) -> dict:
    async with session_factory() as db:
        try:
            return dump_response(
                await rooms_service.set_room_archived(db, actor=actor, room_id=room_id, archived=archived)
            )
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc
