"""Check-in domain MCP tool implementations."""

from __future__ import annotations

from typing import Any

from app.mcp.utils import get_current_edition_obj
from app.models import Edition
from app.services.attendance_summary import list_event_attendance


async def get_check_in_summary(session_factory: Any, edition_id: str | None = None) -> dict:
    async with session_factory() as db:
        if edition_id:
            edition: Edition | None = await db.get(Edition, edition_id)
            if edition is None:
                return {"message": f"Edition '{edition_id}' not found."}
        else:
            edition = await get_current_edition_obj(db)
            if edition is None:
                return {"message": "No current edition found."}

        events = await list_event_attendance(db, edition.id)
        registrations = sum(event.registrations for event in events)
        registrations_checked_in = sum(event.registrations_checked_in for event in events)
        guests = sum(event.guests for event in events)
        guests_checked_in = sum(event.guests_checked_in for event in events)
        return {
            "edition_id": edition.id,
            "total_registrations": registrations,
            "checked_in_registrations": registrations_checked_in,
            "not_checked_in_registrations": registrations - registrations_checked_in,
            "total_guests": guests,
            "checked_in": guests_checked_in,
            "not_checked_in": guests - guests_checked_in,
            "straps_issued": sum(event.straps_issued for event in events),
            "events": [
                {
                    "event_id": event.event_id,
                    "event_title": event.event_title,
                    "total": event.guests,
                    "checked_in": event.guests_checked_in,
                }
                for event in events
            ],
        }
