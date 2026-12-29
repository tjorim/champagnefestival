"""Admin (write) MCP tool implementation for site-wide settings.

Mirrors ``app.routers.settings``. Business logic lives in
``app.services.settings_service`` and is shared with the REST router.
"""

from __future__ import annotations

from typing import Any

from app.mcp.utils import dump_response, revision_conflict, saved, validate_with_schema
from app.models import AppSettings
from app.schemas import AppSettingsUpdate
from app.services import settings_service
from app.services.errors import RevisionConflictError
from app.services.record_revision import record_revisions


async def get_settings(session_factory: Any) -> dict:
    async with session_factory() as db:
        await settings_service.get_settings(db)  # creates the row on first use
        [revision] = (await record_revisions(db, AppSettings)).values()
        return {**dump_response(await settings_service.get_settings(db)), "revision": revision}


async def set_maintenance_mode(session_factory: Any, actor: str, *, maintenance_mode: bool) -> dict:
    body = validate_with_schema(AppSettingsUpdate, maintenance_mode=maintenance_mode)
    async with session_factory() as db:
        payload = dump_response(await settings_service.update_settings(db, actor=actor, body=body))
    return await saved(payload, get_settings(session_factory))


async def set_member_indicators(
    session_factory: Any,
    actor: str,
    *,
    member_limit: int | None = None,
    member_inactivity_months: int | None = None,
    expected_revision: str | None = None,
) -> dict:
    """Replace both indicators; null switches an indicator off."""
    body = validate_with_schema(
        AppSettingsUpdate, member_limit=member_limit, member_inactivity_months=member_inactivity_months
    )
    async with session_factory() as db:
        try:
            payload = dump_response(
                await settings_service.update_settings(db, actor=actor, body=body, expected_revision=expected_revision)
            )
        except RevisionConflictError:
            return revision_conflict(await get_settings(session_factory))
    return await saved(payload, get_settings(session_factory))
