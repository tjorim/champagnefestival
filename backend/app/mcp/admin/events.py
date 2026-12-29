"""Admin (write) MCP tool implementations for event management.

Mirrors ``app.routers.events``. Business logic — the create/update
transition, delete guard, and shared lookup/validation helpers — lives in
``app.services.events_service`` and is shared with the REST router; this
module is responsible only for validating MCP kwargs into a schema instance
and translating ``HTTPException`` into ``MCPToolError`` at its own boundary.

A read-only ``list_events``/``get_event_schedule`` tool already covers
per-edition event listing elsewhere, so this module intentionally does not
add another one.
"""

from __future__ import annotations

from datetime import date as dt_date
from datetime import datetime
from typing import Any

from fastapi import HTTPException

from app.mcp.utils import as_value_error, dump_response, revision_conflict, validate_with_schema
from app.schemas import EventCreate, EventUpdate
from app.services import events_service
from app.services.errors import RevisionConflictError
from app.services.record_revision import event_revision
from app.services.serializers import event_to_summary_out


async def create_event(
    session_factory: Any,
    actor: str,
    *,
    edition_id: str,
    date: dt_date,
    start_time: str,
    category: str,
    title_nl: str | None = None,
    title_fr: str | None = None,
    title_en: str | None = None,
    description_nl: str | None = None,
    description_fr: str | None = None,
    description_en: str | None = None,
    end_time: str | None = None,
    volunteers_only: bool = False,
    members_only: bool = False,
    registration_required: bool = False,
    registrations_open_from: datetime | None = None,
    registrations_close_at: datetime | None = None,
    published: bool = True,
) -> dict:
    body = validate_with_schema(
        EventCreate,
        edition_id=edition_id,
        title_nl=title_nl,
        title_fr=title_fr,
        title_en=title_en,
        description_nl=description_nl,
        description_fr=description_fr,
        description_en=description_en,
        date=date,
        start_time=start_time,
        end_time=end_time,
        category=category,
        volunteers_only=volunteers_only,
        members_only=members_only,
        registration_required=registration_required,
        registrations_open_from=registrations_open_from,
        registrations_close_at=registrations_close_at,
        published=published,
    )
    async with session_factory() as db:
        try:
            return dump_response(await events_service.create_event(db, body=body, actor=actor))
        except HTTPException as exc:
            raise as_value_error(exc) from exc


async def get_event(session_factory: Any, event_id: str) -> dict:
    async with session_factory() as db:
        try:
            event = await events_service.get_event_or_404(db, event_id)
        except HTTPException as exc:
            raise as_value_error(exc) from exc
        payload = event_to_summary_out(event, include_edition=True).model_dump(exclude_unset=True)
        return {**payload, "revision": event_revision(event)}


async def update_event(
    session_factory: Any,
    actor: str,
    event_id: str,
    *,
    edition_id: str | None = None,
    title_nl: str | None = None,
    title_fr: str | None = None,
    title_en: str | None = None,
    description_nl: str | None = None,
    description_fr: str | None = None,
    description_en: str | None = None,
    date: dt_date | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    category: str | None = None,
    volunteers_only: bool | None = None,
    members_only: bool | None = None,
    registration_required: bool | None = None,
    registrations_open_from: datetime | None = None,
    registrations_close_at: datetime | None = None,
    published: bool | None = None,
    clear_end_time: bool = False,
    clear_registrations_open_from: bool = False,
    clear_registrations_close_at: bool = False,
    expected_revision: str | None = None,
) -> dict:
    """Partially update an event; omitted fields are left unchanged.

    ``end_time``/``registrations_open_from``/``registrations_close_at`` are
    nullable with no natural "clear" value via a plain optional parameter
    (there's no ambiguity-free way to tell "leave unchanged" apart from
    "unset it" through a bare ``None`` default) — pass ``clear_end_time=True``
    / ``clear_registrations_open_from=True`` / ``clear_registrations_close_at=True``
    to null them out instead of providing a value.

    Titles and descriptions follow the organisation pattern: Dutch must have text
    and the other languages are optional. An empty string clears a translation. The
    Dutch title cannot be cleared, and a description needs Dutch text whenever it has any.
    """
    provided: dict[str, Any] = {
        k: v
        for k, v in {
            "edition_id": edition_id,
            "title_nl": title_nl,
            "title_fr": title_fr,
            "title_en": title_en,
            "description_nl": description_nl,
            "description_fr": description_fr,
            "description_en": description_en,
            "date": date,
            "start_time": start_time,
            "end_time": end_time,
            "category": category,
            "volunteers_only": volunteers_only,
            "members_only": members_only,
            "registration_required": registration_required,
            "registrations_open_from": registrations_open_from,
            "registrations_close_at": registrations_close_at,
            "published": published,
        }.items()
        if v is not None
    }
    if clear_end_time:
        provided["end_time"] = None
    if clear_registrations_open_from:
        provided["registrations_open_from"] = None
    if clear_registrations_close_at:
        provided["registrations_close_at"] = None
    body = validate_with_schema(EventUpdate, **provided)

    async with session_factory() as db:
        try:
            event = await events_service.get_event_or_404(db, event_id)
            payload = await events_service.apply_event_update(
                db, event, body, actor=actor, expected_revision=expected_revision
            )
            return {**dump_response(payload), "revision": event_revision(event)}
        except RevisionConflictError:
            pass
        except HTTPException as exc:
            raise as_value_error(exc) from exc
    return revision_conflict(await get_event(session_factory, event_id))


async def delete_event(
    session_factory: Any, actor: str, event_id: str, *, expected_revision: str | None = None
) -> dict:
    async with session_factory() as db:
        try:
            event = await events_service.get_event_or_404(db, event_id)
            return await events_service.delete_event(db, event, actor=actor, expected_revision=expected_revision)
        except RevisionConflictError:
            pass
        except HTTPException as exc:
            raise as_value_error(exc) from exc
    return revision_conflict(await get_event(session_factory, event_id))
