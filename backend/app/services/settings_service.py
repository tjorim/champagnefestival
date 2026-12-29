"""Shared application-service operations for site-wide settings.

Used by both ``app.routers.settings`` (REST) and ``app.mcp.admin.settings``
(MCP) so the lazy-row-creation race handling and audit-detail assembly live
in exactly one place instead of two copies (#860). Settings endpoints raise
plain exceptions rather than the ``ServiceError`` hierarchy in
``app/services/errors.py`` since there's currently no user-facing failure mode
to translate — see ``app/services/editions_service.py`` for the sibling
convention this follows when one is needed.
"""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import violated_constraint_name
from app.models import AppSettings
from app.schemas import AppSettingsOut, AppSettingsUpdate
from app.services.audit_service import write_audit_entry
from app.services.record_revision import ensure_record_revision
from app.services.serializers import app_settings_to_out

_SETTINGS_ID = "app_settings"


async def get_or_create_settings(db: AsyncSession) -> AppSettings:
    settings = await db.get(AppSettings, _SETTINGS_ID)
    if settings is not None:
        return settings

    # Two concurrent first requests can both see no row and both try to insert
    # the fixed id; the loser's flush raises IntegrityError rather than a
    # second row. The insert runs inside a SAVEPOINT (db.begin_nested()) rather
    # than the caller's outer transaction, so losing the race only unwinds
    # this one insert — any other work the caller already queued on `db`
    # survives instead of being silently discarded by a plain db.rollback().
    #
    # Flushes rather than commits, so the caller controls the transaction
    # boundary — update_settings folds the row creation, the mutation, and the
    # audit entry into one atomic commit instead of two separate ones.
    settings = AppSettings(id=_SETTINGS_ID)
    try:
        async with db.begin_nested():
            db.add(settings)
            await db.flush()
    except IntegrityError as exc:
        # begin_nested() flushes any already-pending work before establishing
        # the savepoint, so an IntegrityError here could in principle come
        # from that pre-existing state rather than this insert. Only treat it
        # as the expected app_settings race if it's actually that constraint —
        # mirrors editions_service.commit_or_conflict's constraint-name check
        # for the same reason: anything else must propagate as-is rather than
        # being misreported as a settings-row race.
        constraint = violated_constraint_name(exc)
        if constraint != "app_settings_pkey":
            raise
        settings = await db.get(AppSettings, _SETTINGS_ID)
        if settings is None:
            # The conflicting insert guarantees a row now — assert would do here,
            # but assertions are stripped under `-O`, silently returning None and
            # turning this into an AttributeError deep in the caller instead.
            raise RuntimeError("Application settings row could not be created or reloaded.") from None
    return settings


async def is_maintenance_mode(db: AsyncSession) -> bool:
    """Whether maintenance mode is on. Reads only; no settings row means it never was."""
    settings = await db.get(AppSettings, _SETTINGS_ID)
    return settings is not None and settings.maintenance_mode


async def get_settings(db: AsyncSession) -> AppSettingsOut:
    settings = await get_or_create_settings(db)
    await db.commit()  # persist a freshly-created default row; a no-op otherwise
    return app_settings_to_out(settings)


async def update_settings(
    db: AsyncSession,
    *,
    actor: str,
    body: AppSettingsUpdate,
    request_id: str | None = None,
    expected_revision: str | None = None,
) -> AppSettingsOut:
    settings = await get_or_create_settings(db)
    await ensure_record_revision(db, AppSettings, _SETTINGS_ID, expected_revision)
    for field in ("member_limit", "member_inactivity_months"):
        if field in body.model_fields_set:
            setattr(settings, field, getattr(body, field))

    if "stamp_card_type_id" in body.model_fields_set:
        from app.services.stamp_cards_service import require_active_type

        if body.stamp_card_type_id is not None:
            await require_active_type(db, body.stamp_card_type_id)
        settings.stamp_card_type_id = body.stamp_card_type_id
    if body.maintenance_mode is not None:
        settings.maintenance_mode = body.maintenance_mode
    for field in ("public_email", "public_phone", "facebook_url"):
        value = getattr(body, field)
        if value is not None:
            setattr(settings, field, str(value).strip() or None)
    await write_audit_entry(
        db,
        actor=actor,
        action="settings_updated",
        resource_type="app_settings",
        resource_id=_SETTINGS_ID,
        request_id=request_id,
        details={"fields_changed": sorted(body.model_fields_set)},
    )
    await db.commit()
    await db.refresh(settings)
    return app_settings_to_out(settings)
