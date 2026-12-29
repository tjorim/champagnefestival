"""Admin (write) MCP tool implementations for edition management.

Mirrors ``app.routers.editions``. Business logic — the create/update
transition, payload building, and shared lookup/validation helpers — lives in
``app.services.editions_service`` and is shared with the REST router; this
module is responsible only for validating MCP kwargs into a schema instance
and translating ``HTTPException`` into ``MCPToolError`` at its own boundary.

Partial-update convention differs slightly from strict REST ``model_fields_set``
semantics for ``lineup``: MCP tool kwargs can't distinguish "omitted" from
"explicitly null", so ``lineup=None`` always means "leave unchanged" here —
pass an explicit list (including ``[]``) to replace the lineup. See
``app/mcp/admin/__init__.py`` for the module-wide convention this follows.
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from app.mcp.utils import MCPToolError, as_value_error, dump_response, revision_conflict, validate_with_schema
from app.schemas import EditionCreate, EditionLineupEntryIn, EditionType, EditionUpdate
from app.services import editions_service
from app.services.errors import RevisionConflictError
from app.services.record_revision import edition_revision


async def create_edition(
    session_factory: Any,
    actor: str,
    *,
    id: str,
    year: int,
    month: str,
    venue_id: str,
    edition_type: EditionType = "festival",
    lineup: list[EditionLineupEntryIn] | None = None,
    co_organizer_organization_id: int | None = None,
    is_current: bool = True,
    published: bool = False,
) -> dict:
    """Create an edition. ``lineup=None`` is treated as an empty lineup (``[]``), matching the REST
    ``EditionCreate`` schema's default."""
    body = validate_with_schema(
        EditionCreate,
        id=id,
        year=year,
        month=month,
        venue_id=venue_id,
        edition_type=edition_type,
        lineup=lineup if lineup is not None else [],
        co_organizer_organization_id=co_organizer_organization_id,
        is_current=is_current,
        published=published,
    )
    async with session_factory() as db:
        try:
            return dump_response(await editions_service.create_edition(db, body=body, actor=actor))
        except HTTPException as exc:
            raise as_value_error(exc) from exc


async def get_edition(session_factory: Any, edition_id: str) -> dict:
    async with session_factory() as db:
        try:
            edition = await editions_service.get_edition_or_404(db, edition_id)
            payload = dump_response(await editions_service.edition_payload(db, edition, active_only=False))
            return {**payload, "revision": edition_revision(edition)}
        except HTTPException as exc:
            raise as_value_error(exc) from exc


async def update_edition(
    session_factory: Any,
    actor: str,
    edition_id: str,
    *,
    year: int | None = None,
    month: str | None = None,
    venue_id: str | None = None,
    edition_type: EditionType | None = None,
    lineup: list[EditionLineupEntryIn] | None = None,
    co_organizer_organization_id: int | None = None,
    clear_co_organizer: bool = False,
    is_current: bool | None = None,
    published: bool | None = None,
    expected_revision: str | None = None,
) -> dict:
    """Partially update an edition.

    ``lineup=None`` means "leave the lineup unchanged"; pass an explicit list
    (including ``[]``) to replace it. Changing ``edition_type`` away from
    ``"festival"`` without an explicit ``lineup`` payload silently clears the
    now-invalid lineup, matching ``app.services.editions_service.apply_edition_update``.

    Each lineup entry is ``{organization_id, role, sponsor_tier}``; the list order is the
    order the organizations are listed in.

    ``co_organizer_organization_id`` has no natural "clear" sentinel (an unset kwarg
    already means "leave unchanged"), so pass ``clear_co_organizer=True`` to unset
    it instead.
    """
    provided: dict[str, Any] = {
        k: v
        for k, v in {
            "year": year,
            "month": month,
            "venue_id": venue_id,
            "edition_type": edition_type,
            "lineup": lineup,
            "co_organizer_organization_id": co_organizer_organization_id,
            "is_current": is_current,
            "published": published,
        }.items()
        if v is not None
    }
    if clear_co_organizer:
        if co_organizer_organization_id is not None:
            raise MCPToolError("Pass either co_organizer_organization_id or clear_co_organizer, not both.")
        provided["co_organizer_organization_id"] = None
    body = validate_with_schema(EditionUpdate, **provided)

    async with session_factory() as db:
        try:
            edition = await editions_service.get_edition_or_404(db, edition_id)
            payload = await editions_service.apply_edition_update(
                db, edition, body, actor=actor, expected_revision=expected_revision
            )
            return {**dump_response(payload), "revision": edition_revision(edition)}
        except RevisionConflictError:
            pass
        except HTTPException as exc:
            raise as_value_error(exc) from exc
    return revision_conflict(await get_edition(session_factory, edition_id))


async def delete_edition(
    session_factory: Any, actor: str, edition_id: str, *, expected_revision: str | None = None
) -> dict:
    async with session_factory() as db:
        try:
            edition = await editions_service.get_edition_or_404(db, edition_id)
            return await editions_service.delete_edition(db, edition, actor=actor, expected_revision=expected_revision)
        except RevisionConflictError:
            pass
        except HTTPException as exc:
            raise as_value_error(exc) from exc
    return revision_conflict(await get_edition(session_factory, edition_id))
