"""Admin (write) MCP tool implementations for table management.

Mirrors ``app.routers.tables``. Business logic lives in
``app.services.tables_service`` and is shared with the REST router.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from app.mcp.utils import MCPToolError, dump_response, revision_conflict, validate_with_schema
from app.models import Table
from app.schemas import TableBulkCreate, TableCreate, TableUpdate
from app.services import tables_service
from app.services.errors import RevisionConflictError, ServiceError
from app.services.record_revision import table_revision


async def create_table(
    session_factory: Any,
    actor: str,
    *,
    name: str,
    table_type_id: str,
    layout_id: str,
    x: float = 50.0,
    y: float = 50.0,
    rotation: int = 0,
) -> dict:
    body = validate_with_schema(
        TableCreate,
        name=name,
        x=x,
        y=y,
        table_type_id=table_type_id,
        rotation=rotation,
        layout_id=layout_id,
    )
    async with session_factory() as db:
        try:
            return dump_response(await tables_service.create_table(db, actor=actor, body=body))
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def bulk_create_tables(
    session_factory: Any,
    actor: str,
    *,
    items: list[TableCreate],
    idempotency_key: str | None = None,
) -> dict:
    validate_with_schema(TableBulkCreate, items=items, idempotency_key=idempotency_key)
    async with session_factory() as db:
        try:
            return dump_response(
                await tables_service.bulk_create_tables(db, actor=actor, items=items, idempotency_key=idempotency_key)
            )
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def list_tables(session_factory: Any, layout_id: str | None = None) -> dict:
    async with session_factory() as db:
        # Read the rows first and keep them: the service's query returns these same objects.
        statement = select(Table) if layout_id is None else select(Table).where(Table.layout_id == layout_id)
        rows = (await db.execute(statement)).scalars().all()
        revisions = {row.id: table_revision(row) for row in rows}
        tables = dump_response(await tables_service.list_tables(db, layout_id))
        return {"tables": [{**item, "revision": revisions.get(item["id"])} for item in tables]}


async def get_table(session_factory: Any, table_id: str) -> dict:
    async with session_factory() as db:
        try:
            row = await db.get(Table, table_id)
            revision = table_revision(row) if row is not None else None
            return {**dump_response(await tables_service.get_table(db, table_id)), "revision": revision}
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def update_table(
    session_factory: Any,
    actor: str,
    table_id: str,
    *,
    name: str | None = None,
    x: float | None = None,
    y: float | None = None,
    table_type_id: str | None = None,
    rotation: int | None = None,
    layout_id: str | None = None,
    expected_revision: str | None = None,
) -> dict:
    provided = {
        k: v
        for k, v in {
            "name": name,
            "x": x,
            "y": y,
            "table_type_id": table_type_id,
            "rotation": rotation,
            "layout_id": layout_id,
        }.items()
        if v is not None
    }
    body = validate_with_schema(TableUpdate, **provided)
    async with session_factory() as db:
        try:
            row = await db.get(Table, table_id)
            payload = await tables_service.update_table(
                db, actor=actor, table_id=table_id, body=body, expected_revision=expected_revision
            )
            # The service updated this same object.
            return {**dump_response(payload), "revision": table_revision(row) if row is not None else None}
        except RevisionConflictError:
            pass
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc
    return revision_conflict(await get_table(session_factory, table_id))


async def delete_table(
    session_factory: Any, actor: str, table_id: str, *, expected_revision: str | None = None
) -> dict:
    async with session_factory() as db:
        try:
            return await tables_service.delete_table(
                db, actor=actor, table_id=table_id, expected_revision=expected_revision
            )
        except RevisionConflictError:
            pass
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc
    return revision_conflict(await get_table(session_factory, table_id))
