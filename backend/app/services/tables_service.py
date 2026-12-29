"""Shared application-service operations for floor-plan tables.

Used by both ``app.routers.tables`` (REST) and ``app.mcp.admin.tables`` (MCP).
See ``app/services/layouts_service.py`` for the pattern this follows and
``app/services/errors.py`` for the exception convention each adapter
translates at its own boundary.
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import make_id
from app.models import Layout, Registration, Table, TableType
from app.schemas import TableBulkOut, TableCreate, TableOut, TableUpdate
from app.services.allocations_service import allocated_registration_filter, registration_ids_by_table
from app.services.audit_service import write_audit_entry
from app.services.errors import ConflictError, NotFoundError
from app.services.idempotency import (
    check_idempotency_key,
    commit_with_idempotency_guard,
    hash_request,
    record_idempotency_key,
)
from app.services.live import mapping as live_mapping
from app.services.live import notify_live_event
from app.services.record_revision import ensure_revision, table_revision
from app.services.serializers import table_to_out

logger = logging.getLogger(__name__)

_BULK_SCOPE = "tables.bulk_create"


async def _get_layout_edition_id(db: AsyncSession, layout_id: str) -> str | None:
    result = await db.execute(select(Layout.edition_id).where(Layout.id == layout_id))
    return result.scalar_one_or_none()


async def _notify_seating_changed(db: AsyncSession, *, action: str, table_id: str, edition_id: str | None) -> None:
    await notify_live_event(db, live_mapping.seating_changed(action=action, table_id=table_id, edition_id=edition_id))


async def create_table(db: AsyncSession, *, actor: str, body: TableCreate, request_id: str | None = None) -> TableOut:
    # Lock the referenced TableType row so a concurrent delete_table_type (which
    # acquires with_for_update on the same row) serializes correctly.
    tt = await db.execute(select(TableType).where(TableType.id == body.table_type_id).with_for_update())
    table_type = tt.scalar_one_or_none()
    if table_type is None:
        raise NotFoundError(f"TableType '{body.table_type_id}' not found.")
    lay = await db.execute(select(Layout).where(Layout.id == body.layout_id))
    if lay.scalar_one_or_none() is None:
        raise NotFoundError(f"Layout '{body.layout_id}' not found.")

    t = Table(
        id=make_id("tbl"),
        name=body.name,
        x=body.x,
        y=body.y,
        table_type_id=body.table_type_id,
        rotation=body.rotation,
        layout_id=body.layout_id,
    )
    db.add(t)
    await write_audit_entry(
        db,
        actor=actor,
        action="table_created",
        resource_type="table",
        resource_id=t.id,
        request_id=request_id,
        details={"layout_id": t.layout_id, "name": t.name},
    )
    edition_id = await _get_layout_edition_id(db, t.layout_id)
    await _notify_seating_changed(db, action="created", table_id=t.id, edition_id=edition_id)
    await db.commit()
    await db.refresh(t)
    # New tables have no reservations yet
    return table_to_out(t, [])


async def bulk_create_tables(
    db: AsyncSession,
    *,
    actor: str,
    items: list[TableCreate],
    idempotency_key: str | None = None,
    request_id: str | None = None,
) -> dict:
    """Create several tables in a single transaction; all-or-nothing (#837).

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

    table_type_ids = {item.table_type_id for item in items}
    layout_ids = {item.layout_id for item in items}

    # Lock the referenced TableType rows so a concurrent delete_table_type can't
    # race this insert — see create_table. Ordered by id so two overlapping
    # batches always acquire their locks in the same sequence and can't deadlock.
    locked_tt = await db.execute(
        select(TableType).where(TableType.id.in_(table_type_ids)).order_by(TableType.id).with_for_update()
    )
    table_types = {tt.id: tt for tt in locked_tt.scalars().all()}
    missing_tt = table_type_ids - set(table_types)
    if missing_tt:
        raise NotFoundError(f"TableType(s) not found: {sorted(missing_tt)}.")

    found_layouts = await db.execute(select(Layout.id, Layout.edition_id).where(Layout.id.in_(layout_ids)))
    layout_edition_by_id: dict[str, str | None] = {}
    for layout_id, edition_id in found_layouts.all():
        layout_edition_by_id[layout_id] = edition_id
    missing_layouts = layout_ids - set(layout_edition_by_id.keys())
    if missing_layouts:
        raise NotFoundError(f"Layout(s) not found: {sorted(missing_layouts)}.")

    rows: list[Table] = []
    for item in items:
        t = Table(
            id=make_id("tbl"),
            name=item.name,
            x=item.x,
            y=item.y,
            table_type_id=item.table_type_id,
            rotation=item.rotation,
            layout_id=item.layout_id,
        )
        db.add(t)
        rows.append(t)
    await db.flush()

    for t in rows:
        await write_audit_entry(
            db,
            actor=actor,
            action="table_created",
            resource_type="table",
            resource_id=t.id,
            request_id=request_id,
            details={"layout_id": t.layout_id, "name": t.name, "bulk": True},
        )

    await db.execute(select(Table).where(Table.id.in_([t.id for t in rows])))
    # New tables have no reservations yet.
    response = {"items": [table_to_out(t, [], capacity=table_types[t.table_type_id].capacity) for t in rows]}
    # Notify before staging the idempotency row: the notify's execute autoflushes
    # (SQLAlchemy 2.1), and a unique violation on that row must surface at the
    # commit below, inside commit_with_idempotency_guard, not here.
    for t in rows:
        await _notify_seating_changed(
            db, action="created", table_id=t.id, edition_id=layout_edition_by_id.get(t.layout_id)
        )
    if idempotency_key:
        record_idempotency_key(
            db,
            scope=_BULK_SCOPE,
            key=idempotency_key,
            actor=actor,
            request_hash=request_hash,
            response_body=TableBulkOut.model_validate(response).model_dump(),
        )
    await commit_with_idempotency_guard(db, idempotency_key=idempotency_key)
    return response


async def list_tables(db: AsyncSession, layout_id: str | None = None) -> list[TableOut]:
    stmt = select(Table).order_by(Table.created_at, Table.id)
    if layout_id is not None:
        stmt = stmt.where(Table.layout_id == layout_id)
    result = await db.execute(stmt)
    tables = result.scalars().all()

    table_res_map = await registration_ids_by_table(db, [t.id for t in tables])

    return [table_to_out(t, table_res_map.get(t.id, [])) for t in tables]


async def get_table(db: AsyncSession, table_id: str) -> TableOut:
    t = (await db.execute(select(Table).where(Table.id == table_id).with_for_update())).scalar_one_or_none()
    if t is None:
        raise NotFoundError(f"Table '{table_id}' not found.")
    res_result = await db.execute(select(Registration.id).where(allocated_registration_filter([table_id])))
    registration_ids = [row[0] for row in res_result.all()]
    return table_to_out(t, registration_ids)


async def update_table(
    db: AsyncSession,
    *,
    actor: str,
    table_id: str,
    body: TableUpdate,
    request_id: str | None = None,
    expected_revision: str | None = None,
) -> TableOut:
    t = (
        await db.execute(
            select(Table)
            .where(Table.id == table_id)
            .with_for_update(of=Table)
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if t is None:
        raise NotFoundError(f"Table '{table_id}' not found.")
    ensure_revision(table_revision(t), expected_revision)

    # All fields in TableUpdate are Optional[…], so an absent key and an
    # explicit null both arrive here as None and are simply skipped.  Only
    # fields with a real value are applied to the row.
    fields_changed: list[str] = []
    if body.name is not None:
        t.name = body.name
        fields_changed.append("name")
    effective_type_id = body.table_type_id if body.table_type_id is not None else t.table_type_id
    tt = (
        await db.execute(select(TableType).where(TableType.id == effective_type_id).with_for_update())
    ).scalar_one_or_none()
    if tt is None:
        raise NotFoundError(f"TableType '{effective_type_id}' not found.")
    if body.x is not None:
        t.x = body.x
        fields_changed.append("x")
    if body.y is not None:
        t.y = body.y
        fields_changed.append("y")
    if body.table_type_id is not None:
        t.table_type_id = body.table_type_id
        fields_changed.append("table_type_id")
    if body.rotation is not None:
        t.rotation = body.rotation
        fields_changed.append("rotation")
    if body.layout_id is not None:
        lay = await db.execute(select(Layout).where(Layout.id == body.layout_id))
        if lay.scalar_one_or_none() is None:
            raise NotFoundError(f"Layout '{body.layout_id}' not found.")
        if body.layout_id != t.layout_id and (await registration_ids_by_table(db, [t.id]))[t.id]:
            raise ConflictError("Release this table's allocations before moving it to another plan.")
        t.layout_id = body.layout_id
        fields_changed.append("layout_id")

    await write_audit_entry(
        db,
        actor=actor,
        action="table_updated",
        resource_type="table",
        resource_id=table_id,
        request_id=request_id,
        details={"fields_changed": sorted(fields_changed)},
    )
    edition_id = await _get_layout_edition_id(db, t.layout_id)
    await _notify_seating_changed(db, action="updated", table_id=table_id, edition_id=edition_id)
    await db.commit()
    await db.refresh(t)
    res_result = await db.execute(select(Registration.id).where(allocated_registration_filter([table_id])))
    registration_ids = [row[0] for row in res_result.all()]
    return table_to_out(t, registration_ids)


async def delete_table(
    db: AsyncSession,
    *,
    actor: str,
    table_id: str,
    request_id: str | None = None,
    expected_revision: str | None = None,
) -> dict:
    t = (
        await db.execute(
            select(Table)
            .where(Table.id == table_id)
            .with_for_update(of=Table)
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if t is None:
        raise NotFoundError(f"Table '{table_id}' not found.")
    ensure_revision(table_revision(t), expected_revision)
    regs = await db.execute(select(Registration.id).where(allocated_registration_filter([table_id])).limit(1))
    if regs.scalars().first() is not None:
        raise ConflictError(
            "Cannot delete: registrations are still assigned to this table.", code="table_has_registrations"
        )
    edition_id = await _get_layout_edition_id(db, t.layout_id)
    await write_audit_entry(
        db,
        actor=actor,
        action="table_deleted",
        resource_type="table",
        resource_id=table_id,
        request_id=request_id,
        details={"layout_id": t.layout_id, "name": t.name},
    )
    await db.delete(t)
    await _notify_seating_changed(db, action="deleted", table_id=table_id, edition_id=edition_id)
    await db.commit()
    return {"deleted": True, "id": table_id}
