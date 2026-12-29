"""Revision tokens for conflict-safe writes (#1889).

A revision is an opaque hash of a record's stored content, including the child rows a write to that record can
replace or delete with it. A caller sends back the revision it read; the service recomputes it under the row lock and
raises ``RevisionConflictError`` before it changes anything when the record is no longer the one the caller saw.

It is derived from the content rather than from ``updated_at``, because changes to child rows (allocations, a lineup, the
tables of a layout) do not touch the parent's timestamp, and because an edition's private scratchpad does.

Compute a revision from the same loaded rows as the payload it accompanies, or from rows read *before* that payload.
The other order could pair old content with a new revision and hide a conflict.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Collection, Iterable
from datetime import UTC, date, datetime, time
from decimal import Decimal
from typing import Any

from sqlalchemy import inspect, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Area, Edition, Event, Layout, Registration, RegistrationAllocation, Table
from app.services.errors import ApiHTTPException, RevisionConflictError

_NOT_CONTENT = frozenset({"created_at", "updated_at", "scratchpad", "check_in_token"})


def _plain(value: Any) -> Any:
    """One spelling per value, whether it was just assigned or read back from the database."""
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, (int, float, Decimal)):
        number = Decimal(str(value))
        return ["number", format(number.normalize(), "f") if number else "0"]
    if isinstance(value, datetime):
        return (value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)).isoformat()
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    raise TypeError(f"No revision encoding for {type(value).__name__}")


def _content(row: Any) -> dict[str, Any]:
    return {
        column.key: _plain(getattr(row, column.key))
        for column in inspect(type(row)).column_attrs
        if column.key not in _NOT_CONTENT
    }


def _contents(rows: Iterable[Any]) -> list[dict[str, Any]]:
    """Child rows in an order that does not depend on how they were loaded."""
    return sorted((_content(row) for row in rows), key=lambda content: json.dumps(content, sort_keys=True))


def _revision(content: Any) -> str:
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()[:32]


def table_revision(table: Table) -> str:
    return _revision(_content(table))


def area_revision(area: Area) -> str:
    return _revision(_content(area))


def _event_content(event: Event) -> list[Any]:
    return [_content(event), _contents(event.products), _contents(event.order_questions)]


def event_revision(event: Event) -> str:
    """Needs ``products`` loaded: they are deleted with the event."""
    return _revision(_event_content(event))


def edition_revision(edition: Edition) -> str:
    """Needs ``events`` and their ``products`` loaded: they are deleted with the edition."""
    events = sorted(edition.events, key=lambda event: event.id)
    return _revision([_content(edition), _contents(edition.lineup), [_event_content(event) for event in events]])


def registration_revision(registration: Registration) -> str:
    return _revision(
        [
            _content(registration),
            _contents(registration.allocations),
            _contents(registration.order_lines),
            _contents(registration.order_answers),
        ]
    )


async def layout_revisions(db: AsyncSession, layout_ids: Collection[str]) -> dict[str, str]:
    """The revision per layout: its own row, its tables and areas, and the table allocations a restore can clear."""
    ids = set(layout_ids)
    if not ids:
        return {}

    async def rows(statement: Any) -> list[Any]:
        return list((await db.execute(statement.execution_options(populate_existing=True))).scalars().all())

    layouts = await rows(select(Layout).where(Layout.id.in_(ids)))
    tables = await rows(select(Table).where(Table.layout_id.in_(ids)))
    areas = await rows(select(Area).where(Area.layout_id.in_(ids)))
    allocations = await rows(
        select(RegistrationAllocation).where(RegistrationAllocation.table_id.in_({table.id for table in tables}))
    )
    layout_of_table = {table.id: table.layout_id for table in tables}
    return {
        layout.id: _revision(
            [
                _content(layout),
                _contents(table for table in tables if table.layout_id == layout.id),
                _contents(area for area in areas if area.layout_id == layout.id),
                _contents(entry for entry in allocations if layout_of_table[entry.table_id] == layout.id),
            ]
        )
        for layout in layouts
    }


async def ensure_layout_revision(db: AsyncSession, layout_id: str, expected_revision: str | None) -> None:
    """Check a layout whose row the caller has locked, and hold its tables and areas until the write commits.

    Locking a table also blocks a new allocation of it (see ``allocations_service.validate_allocations``).
    """
    if expected_revision is None:
        return
    for model in (Table, Area):
        await db.execute(
            select(model.id).where(model.layout_id == layout_id).order_by(model.id).with_for_update(of=model)
        )
    ensure_revision((await layout_revisions(db, {layout_id})).get(layout_id), expected_revision)


async def ensure_registration_revision(db: AsyncSession, registration_id: str, expected_revision: str | None) -> None:
    """Lock and re-read a booking, then check it."""
    if expected_revision is None:
        return
    # `populate_existing` also resets relationships that the statement does not load, so name the ones callers use.
    registration = await db.scalar(
        select(Registration)
        .options(
            selectinload(Registration.event).selectinload(Event.edition),
            selectinload(Registration.event).selectinload(Event.products),
        )
        .where(Registration.id == registration_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if registration is None:
        raise ApiHTTPException(404, "registration_not_found", "Registration not found.")
    ensure_revision(registration_revision(registration), expected_revision)


def ensure_revision(current: str | None, expected: str | None) -> None:
    """Raise when the caller read another version. ``expected=None`` (the HTTP routes) skips the check."""
    if expected is not None and current != expected:
        raise RevisionConflictError
