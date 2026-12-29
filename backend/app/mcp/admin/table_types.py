"""Admin (write) MCP tool implementations for table type management.

Mirrors ``app.routers.table_types``. Business logic lives in
``app.services.table_types_service`` and is shared with the REST router.
"""

from __future__ import annotations

from typing import Any

from app.core.vocabularies import TableHeight, TableShape
from app.mcp.utils import MCPToolError, dump_response, revision_conflict, saved, validate_with_schema, with_revisions
from app.models import TableType
from app.schemas import TableTypeBulkCreate, TableTypeCreate, TableTypeUpdate
from app.services import table_types_service
from app.services.errors import RevisionConflictError, ServiceError
from app.services.record_revision import record_revisions


async def create_table_type(
    session_factory: Any,
    actor: str,
    *,
    name: str,
    venue_id: str,
    width_m: float,
    length_m: float,
    shape: TableShape = "rectangle",
    height_type: TableHeight = "low",
    capacity: int,
) -> dict:
    body = validate_with_schema(
        TableTypeCreate,
        name=name,
        venue_id=venue_id,
        shape=shape,
        width_m=width_m,
        length_m=length_m,
        height_type=height_type,
        capacity=capacity,
    )
    async with session_factory() as db:
        try:
            return dump_response(await table_types_service.create_table_type(db, actor=actor, body=body))
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def bulk_create_table_types(
    session_factory: Any,
    actor: str,
    *,
    items: list[TableTypeCreate],
    idempotency_key: str | None = None,
) -> dict:
    validate_with_schema(TableTypeBulkCreate, items=items, idempotency_key=idempotency_key)
    async with session_factory() as db:
        try:
            return dump_response(
                await table_types_service.bulk_create_table_types(
                    db, actor=actor, items=items, idempotency_key=idempotency_key
                )
            )
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def list_table_types(session_factory: Any) -> dict:
    async with session_factory() as db:
        revisions = await record_revisions(db, TableType)
        return {"table_types": with_revisions(dump_response(await table_types_service.list_table_types(db)), revisions)}


async def get_table_type(session_factory: Any, type_id: str) -> dict:
    async with session_factory() as db:
        try:
            revisions = await record_revisions(db, TableType, [type_id])
            [item] = with_revisions([dump_response(await table_types_service.get_table_type(db, type_id))], revisions)
            return item
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def update_table_type(
    session_factory: Any,
    actor: str,
    type_id: str,
    *,
    name: str | None = None,
    venue_id: str | None = None,
    shape: TableShape | None = None,
    width_m: float | None = None,
    length_m: float | None = None,
    height_type: TableHeight | None = None,
    capacity: int | None = None,
    expected_revision: str | None = None,
) -> dict:
    provided = {
        k: v
        for k, v in {
            "name": name,
            "venue_id": venue_id,
            "shape": shape,
            "width_m": width_m,
            "length_m": length_m,
            "height_type": height_type,
            "capacity": capacity,
        }.items()
        if v is not None
    }
    body = validate_with_schema(TableTypeUpdate, **provided)
    async with session_factory() as db:
        try:
            return await saved(
                dump_response(
                    await table_types_service.update_table_type(
                        db, actor=actor, type_id=type_id, body=body, expected_revision=expected_revision
                    )
                ),
                get_table_type(session_factory, type_id),
            )
        except RevisionConflictError:
            return revision_conflict(await get_table_type(session_factory, type_id))
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def delete_table_type(
    session_factory: Any, actor: str, type_id: str, *, expected_revision: str | None = None
) -> dict:
    async with session_factory() as db:
        try:
            return await table_types_service.delete_table_type(
                db, actor=actor, type_id=type_id, expected_revision=expected_revision
            )
        except RevisionConflictError:
            return revision_conflict(await get_table_type(session_factory, type_id))
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def set_table_type_archived(session_factory: Any, actor: str, type_id: str, *, archived: bool) -> dict:
    async with session_factory() as db:
        try:
            return dump_response(
                await table_types_service.set_table_type_archived(db, actor=actor, type_id=type_id, archived=archived)
            )
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc
