"""Shared application-service operations for events.

Used by both ``app.routers.events`` (REST) and ``app.mcp.admin.events`` (MCP)
so the off-festival edition date-cardinality check, registration-settings
validation, the registration-cascade delete guard, and audit-detail assembly
for create/update/delete live in exactly one place instead of two copies
(#860). Events raise ``HTTPException`` directly (matching the pre-existing
shared helpers this consolidates, following the same convention as
``app/services/editions_service.py``) rather than the ``ServiceError``
hierarchy in ``app/services/errors.py``; the REST router can therefore call
these functions unwrapped, while the MCP adapter translates ``HTTPException``
into ``MCPToolError`` at its own boundary (see ``app.mcp.utils.as_value_error``).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.ids import make_id
from app.db.queries import get_or_404
from app.models import Edition, EditionPollQuestion, Event, Layout, Registration, Room
from app.schemas import EventCreate, EventOut, EventTextFields, EventUpdate
from app.services import event_categories_service
from app.services.audit_service import write_audit_entry
from app.services.errors import ApiHTTPException, ServiceError, to_http_exception
from app.services.public_render_cache import notify_render_cache_invalidate
from app.services.record_revision import ensure_revision, event_revision
from app.services.serializers import event_to_summary_out

TEXT_FIELDS = (
    "title_nl",
    "title_fr",
    "title_en",
    "description_nl",
    "description_fr",
    "description_en",
)


async def get_event_or_404(db: AsyncSession, event_id: str) -> Event:
    return await get_or_404(
        db,
        Event,
        event_id,
        "Event not found.",
        options=[selectinload(Event.edition), selectinload(Event.products)],
    )


async def ensure_category_exists(db: AsyncSession, key: str) -> None:
    try:
        await event_categories_service.ensure_category_exists(db, key)
    except ServiceError as exc:
        raise to_http_exception(exc) from exc


async def ensure_edition_exists(db: AsyncSession, edition_id: str) -> Edition:
    result = await db.execute(select(Edition).where(Edition.id == edition_id))
    edition = result.scalar_one_or_none()
    if edition is None:
        raise HTTPException(status_code=404, detail=f"Edition '{edition_id}' not found.")
    return edition


async def validate_standalone_event_date(
    db: AsyncSession,
    edition: Edition,
    event_date: date,
    exclude_event_id: str | None = None,
) -> None:
    """Enforce the off-festival edition event cardinality contract.

    Off-festival editions (`bourse`, `capsule_exchange`) may contain any number of events
    (e.g. separate opening, tasting, and auction entries), but every event on such an
    edition must share the same calendar date. Festival editions are unrestricted since
    they legitimately span multiple days. The public UI and admin UI both render every
    published event for an edition, so this is the only cardinality constraint enforced.
    """
    if edition.edition_type == "festival":
        return
    stmt = select(Event.date).where(Event.edition_id == edition.id)
    if exclude_event_id is not None:
        stmt = stmt.where(Event.id != exclude_event_id)
    existing_dates = {row[0] for row in (await db.execute(stmt)).all()}
    resulting_dates = existing_dates | {event_date}
    if len(resulting_dates) > 1:
        raise HTTPException(
            status_code=400,
            detail="Standalone editions may only contain events on a single date.",
        )


def validate_registration_settings(
    *,
    registration_required: bool,
    registrations_open_from: datetime | None,
    registrations_close_at: datetime | None,
) -> None:
    def as_utc(value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)

    normalized_open_from = as_utc(registrations_open_from)
    normalized_close_at = as_utc(registrations_close_at)
    if (
        normalized_open_from is not None
        and normalized_close_at is not None
        and normalized_close_at <= normalized_open_from
    ):
        raise HTTPException(status_code=400, detail="registrations_close_at must be after registrations_open_from.")
    if registration_required:
        return
    if registrations_open_from is not None or registrations_close_at is not None:
        detail = (
            "registrations_close_at may only be set when registration_required is true."
            if registrations_close_at is not None
            else "registrations_open_from may only be set when registration_required is true."
        )
        raise HTTPException(
            status_code=400,
            detail=detail,
        )


async def reject_if_registrations_exist(db: AsyncSession, event_id: str) -> None:
    """Block event deletion while registrations still reference it.

    ``registrations.event_id`` is non-nullable and the ORM relationship has no
    delete cascade configured (registrations carry payment/attendance/order
    history, so silently orphaning or cascading them is unsafe). Without this
    check, ``db.delete(event)`` reaches the database, which raises a raw
    ``NotNullViolationError`` that would otherwise surface driver/SQL details
    and registration row contents to the caller.
    """
    count = (
        await db.execute(select(func.count()).select_from(Registration).where(Registration.event_id == event_id))
    ).scalar_one()
    if count:
        raise ApiHTTPException(
            status.HTTP_409_CONFLICT,
            "event_has_registrations",
            f"Cannot delete event: {count} registration(s) are still linked to it. Delete or reassign them first.",
        )


async def create_event(db: AsyncSession, *, body: EventCreate, actor: str, request_id: str | None = None) -> EventOut:
    edition = await ensure_edition_exists(db, body.edition_id)
    await ensure_category_exists(db, body.category)
    await validate_standalone_event_date(db, edition, body.date)
    validate_registration_settings(
        registration_required=body.registration_required,
        registrations_open_from=body.registrations_open_from,
        registrations_close_at=body.registrations_close_at,
    )
    event = Event(
        id=make_id("evt"),
        edition_id=body.edition_id,
        **body.model_dump(include=set(TEXT_FIELDS)),
        date=body.date,
        start_time=time.fromisoformat(body.start_time),
        end_time=time.fromisoformat(body.end_time) if body.end_time is not None else None,
        category=body.category,
        registration_required=body.registration_required,
        registrations_open_from=body.registrations_open_from,
        registrations_close_at=body.registrations_close_at,
        volunteers_only=body.volunteers_only,
        members_only=body.members_only,
        published=body.published,
    )
    db.add(event)
    await write_audit_entry(
        db,
        actor=actor,
        action="event_created",
        resource_type="event",
        resource_id=event.id,
        request_id=request_id,
        details={"title": event.title, "edition_id": event.edition_id},
    )
    await notify_render_cache_invalidate(db)
    await db.commit()
    event = await get_event_or_404(db, event.id)
    return event_to_summary_out(event, include_edition=True)


async def apply_event_update(
    db: AsyncSession,
    event: Event,
    body: EventUpdate,
    *,
    actor: str,
    request_id: str | None = None,
    expected_revision: str | None = None,
) -> EventOut:
    locked_event = (
        await db.execute(
            select(Event)
            .where(Event.id == event.id)
            .options(selectinload(Event.edition), selectinload(Event.products))
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if locked_event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Event not found.")
    event = locked_event
    ensure_revision(event_revision(event), expected_revision)
    edition = event.edition

    if "edition_id" in body.model_fields_set and body.edition_id is not None:
        edition = await ensure_edition_exists(db, body.edition_id)
        if (
            await db.execute(
                select(Layout.id)
                .join(Room, Room.id == Layout.room_id)
                .where(Layout.event_id == event.id, Room.venue_id != edition.venue_id)
                .limit(1)
            )
        ).first():
            raise HTTPException(
                409,
                "The event's floor plans belong to another venue. Remove those plans before changing the event venue.",
            )
        event.edition_id = body.edition_id

    fields_set = body.model_fields_set
    if "category" in fields_set and body.category is not None:
        await ensure_category_exists(db, body.category)
    candidate_date = body.date if "date" in fields_set and body.date is not None else event.date
    candidate_registration_required = (
        body.registration_required
        if "registration_required" in fields_set and body.registration_required is not None
        else event.registration_required
    )
    candidate_registrations_open_from = (
        body.registrations_open_from if "registrations_open_from" in fields_set else event.registrations_open_from
    )
    candidate_registrations_close_at = (
        body.registrations_close_at if "registrations_close_at" in fields_set else event.registrations_close_at
    )
    await validate_standalone_event_date(db, edition, candidate_date, exclude_event_id=event.id)
    validate_registration_settings(
        registration_required=candidate_registration_required,
        registrations_open_from=candidate_registrations_open_from,
        registrations_close_at=candidate_registrations_close_at,
    )

    # Validate the merged text before mutating: a partial update may change a single translation.
    texts = {field: getattr(event, field) for field in TEXT_FIELDS}
    texts.update(body.model_dump(include=set(TEXT_FIELDS), exclude_unset=True))
    try:
        validated = EventTextFields.model_validate(texts).validate_dutch()
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    text_fields_changed = set(TEXT_FIELDS) & fields_set
    for field in TEXT_FIELDS:
        setattr(event, field, getattr(validated, field))

    if body.volunteers_only is False and await db.scalar(
        select(EditionPollQuestion.id).where(EditionPollQuestion.event_id == event.id)
    ):
        raise ApiHTTPException(
            409, "event_linked_to_poll", "Unlink the attendance poll before removing volunteer-only access."
        )
    for field in (
        "date",
        "start_time",
        "end_time",
        "category",
        "volunteers_only",
        "members_only",
        "registration_required",
        "registrations_open_from",
        "registrations_close_at",
        "published",
    ):
        if field in fields_set:
            if field in {"members_only", "volunteers_only"} and getattr(body, field) is None:
                continue
            value = getattr(body, field)
            if field in {"start_time", "end_time"} and value is not None:
                value = time.fromisoformat(value)
            setattr(event, field, value)

    await write_audit_entry(
        db,
        actor=actor,
        action="event_updated",
        resource_type="event",
        resource_id=event.id,
        request_id=request_id,
        details={"fields_changed": sorted(fields_set | text_fields_changed)},
    )
    await notify_render_cache_invalidate(db)
    await db.commit()
    event = await get_event_or_404(db, event.id)
    return event_to_summary_out(event, include_edition=True)


async def delete_event(
    db: AsyncSession,
    event: Event,
    *,
    actor: str,
    request_id: str | None = None,
    expected_revision: str | None = None,
) -> dict:
    event_id = event.id
    await db.execute(select(Event.id).where(Event.id == event_id).with_for_update())
    if expected_revision is not None:
        current = await db.scalar(
            select(Event)
            .where(Event.id == event_id)
            .options(selectinload(Event.products))
            .execution_options(populate_existing=True)
        )
        if current is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Event not found.")
        ensure_revision(event_revision(current), expected_revision)
    if (await db.execute(select(Layout.id).where(Layout.event_id == event_id).limit(1))).first():
        raise HTTPException(409, "Remove the event's floor plans before deleting it.")
    from app.models import EditionPollQuestion

    if await db.scalar(select(EditionPollQuestion.id).where(EditionPollQuestion.event_id == event_id)):
        raise ApiHTTPException(409, "event_linked_to_poll", "Unlink the attendance poll before deleting this event.")
    await reject_if_registrations_exist(db, event_id)
    await db.delete(event)
    await write_audit_entry(
        db,
        actor=actor,
        action="event_deleted",
        resource_type="event",
        resource_id=event_id,
        request_id=request_id,
        details={},
    )
    await notify_render_cache_invalidate(db)
    await db.commit()
    return {"deleted": True, "id": event_id}
