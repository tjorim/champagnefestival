"""Shared helpers and serializers for MCP tool implementations."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Mapping
from datetime import UTC, date, datetime
from typing import Any

from fastapi import HTTPException
from fastmcp.exceptions import ToolError
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Edition, Person, Registration
from app.services.errors import ServiceError
from app.services.serializers import event_text_dict

ROLE_ADMIN = "admin"
ROLE_VOLUNTEER = "volunteer"
ROLE_PUBLIC = "public"


class MCPToolError(ValueError, ToolError):
    """A domain error raised by an admin MCP tool.

    Subclasses both ``ValueError`` (so every existing ``raise ValueError(...)``
    call site, and every test asserting ``pytest.raises(ValueError, ...)``,
    keeps working unchanged) and FastMCP's own ``ToolError``. The second parent
    matters for how FastMCP's tool-call dispatcher treats the exception: a
    plain ``ValueError`` falls through to the generic ``except Exception``
    branch, which wraps *any* exception's ``str()`` into the response —
    including, for an exception nobody anticipated (e.g. a raw driver
    ``IntegrityError``), internal SQL/row details. A ``ToolError`` instead hits
    FastMCP's ``except FastMCPError`` branch, which re-raises it unchanged: our
    already-sanitized message reaches the caller verbatim, and — paired with
    ``mask_error_details=True`` on the server — any exception we did *not*
    explicitly raise this way gets masked to a generic message instead of
    leaking its details.
    """

    def __init__(self, message: str) -> None:
        ValueError.__init__(self, message)
        self.log_level = logging.ERROR


async def get_or_error[T](db: AsyncSession, model: type[T], object_id: Any, message: str) -> T:
    """Return the row with primary key ``object_id``, or raise ``MCPToolError``.

    MCP-context equivalent of ``app.utils.get_or_404`` — tools have no HTTP
    response to attach a status code to, so ``MCPToolError`` (whose message
    reaches the calling agent verbatim) stands in for the 404.
    """
    obj = await db.get(model, object_id)
    if obj is None:
        raise MCPToolError(message)
    return obj


def validate_with_schema[SchemaT: BaseModel](schema_cls: type[SchemaT], **kwargs: Any) -> SchemaT:
    """Construct *schema_cls* (one of the REST ``app.schemas`` Create/Update models) from kwargs.

    MCP tools take plain typed parameters rather than a parsed request body, so this is
    the only place field constraints (ranges, patterns, ``model_validator``s such as
    table-type dimension normalisation) actually run — reusing the exact REST schema
    keeps validation identical across both surfaces instead of drifting out of sync.
    Raises ``MCPToolError`` with a readable message on failure, matching the rest of the
    admin MCP tools' error convention.
    """
    try:
        return schema_cls(**kwargs)
    except ValidationError as exc:
        messages = [f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in exc.errors()]
        raise MCPToolError("; ".join(messages)) from exc


def as_value_error(exc: HTTPException | ServiceError) -> MCPToolError:
    """Convert a reused router helper's error into an ``MCPToolError``.

    Several REST routers factor validation (existence checks, business rules) into
    private helpers that raise ``HTTPException`` for FastAPI's benefit; shared
    ``app.services.*_service`` operations raise ``ServiceError`` instead so both
    the REST and MCP adapters can translate the same exception. Admin MCP tools
    reuse those helpers/services rather than duplicating the logic, then convert
    here so every error an MCP caller sees is an ``MCPToolError``.
    """
    detail = exc.detail if isinstance(exc, HTTPException) else exc.message
    return MCPToolError(detail)


def revision_conflict(current: dict) -> dict:
    """The answer to a write whose ``expected_revision`` is stale: nothing changed, and this is the record now.

    A result rather than an error, so the caller gets the record to decide on, and guest data stays out of error logs.
    """
    return {
        "outcome": "revision_conflict",
        "message": (
            "Nothing was changed: the record is no longer the one you read. Check that the change still applies to "
            "`current`, then call again with its `revision`."
        ),
        "current": current,
    }


def with_revisions(items: list[dict], revisions: Mapping[Any, str], *, key: str = "id") -> list[dict]:
    """Add each record's ``revision`` in place. None for a record created after ``revisions`` was read."""
    for item in items:
        item["revision"] = revisions.get(item[key])
    return items


def find_item(items: list[dict], value: Any, *, key: str = "id") -> dict:
    """The record in a list result, for record types without a tool that returns one."""
    for item in items:
        if item[key] == value:
            return item
    raise MCPToolError(f"'{value}' not found.")


async def saved(payload: dict, read: Awaitable[dict]) -> dict:
    """The answer to a committed update: ``payload`` with the record as ``read`` finds it now, ``revision`` included.

    Reading fields and revision together keeps an old field from being paired with a newer revision.
    """
    try:
        return {**payload, **await read}
    except MCPToolError:
        return payload  # deleted right after this update


async def get_current_edition_obj(db: Any, edition_type: str | None = "festival") -> Edition | None:
    """Return the current edition that is on now or next upcoming, or None.

    Defaults to festival editions only, so a nearer Bourse or capsule-exchange
    edition can never stand in for the current festival in tools that omit an
    explicit edition. Pass ``edition_type=None`` to search across all types.
    """
    from sqlalchemy.orm import selectinload

    stmt = select(Edition).options(selectinload(Edition.events)).where(Edition.is_current.is_(True))
    if edition_type is not None:
        stmt = stmt.where(Edition.edition_type == edition_type)
    result = await db.execute(stmt)
    editions: list[Edition] = list(result.scalars().all())
    if not editions:
        return None
    today = datetime.now(UTC).date()

    def _end_date(edition: Edition) -> date | None:
        return max((ev.date for ev in edition.events), default=None)

    upcoming = [e for e in editions if (end := _end_date(e)) is not None and end >= today]
    if not upcoming:
        return None
    return min(upcoming, key=lambda e: _end_date(e) or today)


def edition_dict(edition: Edition) -> dict:
    events = sorted(edition.events, key=lambda ev: (ev.date, ev.start_time))
    return {
        "id": edition.id,
        "year": edition.year,
        "month": edition.month,
        "edition_type": edition.edition_type,
        "is_current": edition.is_current,
        "event_count": len(events),
        "dates": sorted({str(ev.date) for ev in events}),
        "venue_id": edition.venue_id,
    }


def edition_discovery_dict(edition: Edition, dates: list[date] | None = None) -> dict:
    if dates is None:
        dates = sorted({event.date for event in edition.events})
    return {
        "id": edition.id,
        "year": edition.year,
        "type": edition.edition_type,
        "date_range": {
            "start": str(dates[0]) if dates else None,
            "end": str(dates[-1]) if dates else None,
        },
        "is_current": edition.is_current,
    }


def event_dict(event: Any, locale: str | None = None) -> dict:
    """``title``/``description`` resolve for *locale* (Dutch when
    omitted); every stored language is included for admin-style consumers."""
    return {
        "id": event.id,
        "edition_id": event.edition_id,
        **event_text_dict(event, locale),
        "date": str(event.date),
        "start_time": event.start_time.isoformat(timespec="minutes"),
        "end_time": event.end_time.isoformat(timespec="minutes") if event.end_time is not None else None,
        "category": event.category,
        "members_only": event.members_only,
        "volunteers_only": event.volunteers_only,
        "registration_required": event.registration_required,
        "published": event.published,
    }


def person_dict(person: Person, *, role: str) -> dict:
    """Return person fields allowed for role."""
    base: dict = {
        "id": person.id,
        "name": person.name,
    }
    if role in (ROLE_VOLUNTEER, ROLE_ADMIN):
        base["email"] = person.email
        base["phone"] = person.phone
    if role == ROLE_ADMIN:
        base["address"] = person.address
        base["roles"] = person.roles
        base["notes"] = person.notes
    return base


def order_item_dict(item: dict) -> dict:
    quantity = item["quantity"]
    delivered_quantity = item["delivered_quantity"]
    remaining_quantity = quantity - delivered_quantity

    return {
        "product_id": item["product_id"],
        "name": item["name"],
        "category": item["category"],
        "quantity": quantity,
        "price": item["price"],
        "delivered_quantity": delivered_quantity,
        "remaining_quantity": remaining_quantity,
        "delivered": remaining_quantity == 0,
    }


def registration_base_dict(reg: Registration, person: Person, *, role: str) -> dict:
    return {
        "id": reg.id,
        "event_id": reg.event_id,
        "person": person_dict(person, role=role),
        "guest_count": reg.guest_count,
        "table_id": reg.table_id,
        "allocations": [
            {"table_id": a.table_id, "guest_count": a.guest_count, "exclusive": a.exclusive} for a in reg.allocations
        ],
        "status": reg.status,
        "payment_status": reg.payment_status,
        "checked_in": reg.checked_in,
        "checked_in_at": reg.checked_in_at.isoformat() if reg.checked_in_at else None,
        "strap_issued": reg.strap_issued,
    }


def dump_response(value: Any) -> Any:
    """Keep MCP's Python dictionaries at the model/service boundary.

    Python mode deliberately retains Decimal/date/datetime values for the
    existing transport. Envelopes can contain both models and metadata.
    """
    from pydantic import BaseModel

    if isinstance(value, BaseModel):
        from app.schemas import RegistrationOut

        if isinstance(value, RegistrationOut) and value._from_idempotency_replay:
            # Stored registration replays historically returned JSON values and
            # omitted the extra edition_id of a freshly constructed MCP result.
            return value.model_dump(mode="json")
        data = value.model_dump(exclude_unset=True)
        if isinstance(value, RegistrationOut):
            data["edition_id"] = value.event.edition_id
        return data
    if isinstance(value, list):
        return [dump_response(item) for item in value]
    if isinstance(value, dict):
        return {key: dump_response(item) for key, item in value.items()}
    return value
