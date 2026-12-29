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
from collections import defaultdict
from collections.abc import Collection, Iterable
from datetime import UTC, date, datetime, time
from decimal import Decimal
from typing import Any, NamedTuple

from sqlalchemy import Column, inspect, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    AlbumPhoto,
    Area,
    Edition,
    EditionOrganization,
    EditionPollOption,
    EditionPollQuestion,
    Event,
    Layout,
    Organization,
    OrganizationChange,
    Person,
    PersonRolePeriod,
    PhotoAlbum,
    Registration,
    RegistrationAllocation,
    SignageChannel,
    SignageSlide,
    Table,
    VolunteerPeriod,
    VolunteerPollAnswer,
    VolunteerPollSelection,
)
from app.schemas import PollVolunteerOrderOut
from app.services.errors import ApiHTTPException, RevisionConflictError

# `revision` is a signage channel's display counter; `client_ip` is not shown to callers and must not be guessable.
_NOT_CONTENT = frozenset({"created_at", "updated_at", "scratchpad", "check_in_token", "revision", "client_ip"})
_IDENTITY_NUMBERS = frozenset({"national_register_number", "eid_document_number"})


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
    left_out = _NOT_CONTENT
    if isinstance(row, Person):
        # Reads hide these numbers, and a hash next to the other fields would let one be found by trying them all.
        # The timestamp stands in for them.
        left_out = left_out - {"updated_at"} | _IDENTITY_NUMBERS
    return {
        column.key: _plain(getattr(row, column.key))
        for column in inspect(type(row)).column_attrs
        # Not the computed ones, such as a product's reserved quantity, which every booking changes.
        if column.key not in left_out and isinstance(column.columns[0], Column)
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


class _Child(NamedTuple):
    owner: Any
    """The column that holds the parent's key."""
    what: Any
    """The child model, or one of its columns when only its existence matters."""
    via: Any = None
    """The join condition when ``owner`` is on a table between the two."""


# The rows that a write to the parent replaces or deletes with it.
_CHILDREN: dict[type, tuple[_Child, ...]] = {
    EditionPollOption: (
        _Child(VolunteerPollSelection.option_id, VolunteerPollSelection),
        _Child(VolunteerPollAnswer.option_id, VolunteerPollAnswer),
    ),
    EditionPollQuestion: (
        _Child(EditionPollOption.question_id, EditionPollOption),
        _Child(VolunteerPollAnswer.question_id, VolunteerPollAnswer),
        _Child(
            EditionPollOption.question_id,
            VolunteerPollSelection,
            VolunteerPollSelection.option_id == EditionPollOption.id,
        ),
    ),
    Organization: (
        _Child(EditionOrganization.organization_id, EditionOrganization),
        _Child(OrganizationChange.organization_id, OrganizationChange),
    ),
    Person: (
        _Child(PersonRolePeriod.person_id, PersonRolePeriod),
        _Child(VolunteerPeriod.volunteer_id, VolunteerPeriod),
        _Child(Registration.person_id, Registration.id),
    ),
    PhotoAlbum: (_Child(AlbumPhoto.album_id, AlbumPhoto),),
    SignageChannel: (_Child(SignageSlide.channel_id, SignageSlide),),
}


async def record_revisions(db: AsyncSession, model: type, ids: Collection[Any] | None = None) -> dict[Any, str]:
    """The revision per record of any model without a function of its own above; every record when ``ids`` is None.

    Reads the rows itself, so call it before the read whose payload it accompanies.
    """
    key = inspect(model).primary_key[0]
    statement = select(model) if ids is None else select(model).where(key.in_(ids))
    rows = (await db.execute(statement.execution_options(populate_existing=True))).scalars().unique().all()
    keys = [getattr(row, key.key) for row in rows]
    children: dict[Any, list[list[Any]]] = defaultdict(list)
    for owner, what, via in _CHILDREN.get(model, ()):
        statement = select(owner, what).where(owner.in_(keys))
        if via is not None:
            statement = statement.join_from(owner.class_, what, via)
        found: dict[Any, list[Any]] = defaultdict(list)
        for owner_key, child in (await db.execute(statement.execution_options(populate_existing=True))).unique():
            found[owner_key].append(child)
        for owner_key in keys:
            entries = found[owner_key]
            children[owner_key].append(_contents(entries) if isinstance(what, type) else sorted(entries))
    return {
        record_id: _revision([_content(row), *children[record_id]]) for record_id, row in zip(keys, rows, strict=True)
    }


async def ensure_record_revision(db: AsyncSession, model: type, record_id: Any, expected_revision: str | None) -> None:
    """Lock and re-read a record, then check it. A missing record is left to the caller's own not-found error."""
    if expected_revision is None:
        return
    key = inspect(model).primary_key[0]
    await db.execute(select(key).where(key == record_id).with_for_update())
    revisions = await record_revisions(db, model, [record_id])
    if record_id in revisions:
        ensure_revision(revisions[record_id], expected_revision)


def poll_order_revision(order: PollVolunteerOrderOut) -> str:
    """A volunteer's answers and note for one edition, whatever order the questions and options are in."""
    answers = order.model_dump(mode="json", exclude={"volunteer_id", "name", "answered_question_ids", "note"})
    return _revision(
        [
            order.note,
            {kind: sorted(json.dumps(item, sort_keys=True) for item in items) for kind, items in answers.items()},
        ]
    )


def ensure_revision(current: str | None, expected: str | None) -> None:
    """Raise when the caller read another version. ``expected=None`` (the HTTP routes) skips the check."""
    if expected is not None and current != expected:
        raise RevisionConflictError
