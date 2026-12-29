"""Attendance counts that more than one interface reports.

The entrance progress (``GET /api/events/checkin-stats``), the admin dashboard, the edition trend and the MCP
``get_check_in_summary`` tool use these definitions, so they cannot disagree. A canceled booking counts nowhere.
``guests`` is a headcount (``sum(guest_count)``); ``registrations`` counts bookings, which can hold several guests.
The rules per interface are listed in ``docs/integrations/OPERATIONAL_LOOKUP.md``.
"""

from __future__ import annotations

from typing import NamedTuple

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Event, Registration

ATTENDING = Registration.status != "cancelled"
"""Bookings that are expected at the entrance: pending and confirmed ones."""

_CHECKED_IN = Registration.checked_in_at.is_not(None)

GUESTS = func.coalesce(func.sum(Registration.guest_count).filter(ATTENDING), 0)
GUESTS_CHECKED_IN = func.coalesce(func.sum(Registration.guest_count).filter(ATTENDING, _CHECKED_IN), 0)


class EventAttendance(NamedTuple):
    """The counts of one event. A strap is recorded once per booking, so ``straps_issued`` counts bookings."""

    event_id: str
    event_title: str
    registrations: int
    registrations_checked_in: int
    guests: int
    guests_checked_in: int
    straps_issued: int


async def list_event_attendance(db: AsyncSession, edition_id: str | None = None) -> list[EventAttendance]:
    """Counts per event in programme order, for one edition or all. Events without an attending booking are left out."""
    stmt = (
        select(
            Event.id,
            Event.title,
            func.count(Registration.id),
            func.count(Registration.id).filter(_CHECKED_IN),
            GUESTS,
            GUESTS_CHECKED_IN,
            func.count(Registration.id).filter(Registration.strap_issued.is_(True)),
        )
        .select_from(Registration)
        .join(Event, Event.id == Registration.event_id)
        .where(ATTENDING)
        .group_by(Event.id)
        .order_by(Event.date, Event.start_time, Event.id)
    )
    if edition_id is not None:
        stmt = stmt.where(Event.edition_id == edition_id)
    return [EventAttendance(*row) for row in (await db.execute(stmt)).all()]
