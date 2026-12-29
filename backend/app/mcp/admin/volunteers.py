"""Admin (write) MCP tool implementations for volunteer management.

Mirrors ``app.routers.volunteers`` (except ``export_volunteers_csv``, which is
out of scope for MCP tools). Business logic lives in
``app.services.volunteers_service`` and is shared with the REST router.
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from app.mcp.utils import as_value_error, dump_response, revision_conflict, saved, validate_with_schema, with_revisions
from app.models import Person
from app.schemas import VolunteerCreate, VolunteerUpdate
from app.services import volunteers_service
from app.services.errors import RevisionConflictError
from app.services.record_revision import record_revisions


async def create_volunteer(
    session_factory: Any,
    actor: str,
    *,
    name: str,
    national_register_number: str | None = None,
    eid_document_number: str | None = None,
    address: str = "",
    help_periods: list[dict] | None = None,
) -> dict:
    body = validate_with_schema(
        VolunteerCreate,
        name=name,
        address=address,
        national_register_number=national_register_number,
        eid_document_number=eid_document_number,
        help_periods=help_periods if help_periods is not None else [],
    )
    async with session_factory() as db:
        try:
            return dump_response(await volunteers_service.create_volunteer(db, body=body, actor=actor))
        except HTTPException as exc:
            raise as_value_error(exc) from exc


async def get_volunteer(session_factory: Any, volunteer_id: str) -> dict:
    async with session_factory() as db:
        try:
            volunteer = await volunteers_service.get_volunteer_or_404(db, volunteer_id)
        except HTTPException as exc:
            raise as_value_error(exc) from exc
        revisions = await record_revisions(db, Person, [volunteer.id])
        periods_map = await volunteers_service.load_periods_map(db, [volunteer.id])
        out = volunteers_service.to_volunteer_out(volunteer, periods_map.get(volunteer.id, []))
        [item] = with_revisions([out.model_dump(exclude_unset=True)], revisions)
        return item


async def list_volunteers(
    session_factory: Any,
    q: str | None = None,
    active: bool | None = None,
) -> dict:
    async with session_factory() as db:
        stmt = volunteers_service.search_volunteers_stmt(q=q, active=active)
        rows = (await db.execute(stmt)).scalars().all()
        # Re-reads these same rows, so the fields below are the ones that were hashed.
        revisions = await record_revisions(db, Person, [row.id for row in rows])
        periods_map = await volunteers_service.load_periods_map(db, [row.id for row in rows])
        volunteers = [
            volunteers_service.to_volunteer_out(v, periods_map.get(v.id, [])).model_dump(exclude_unset=True)
            for v in rows
        ]
        return {"volunteers": with_revisions(volunteers, revisions)}


async def update_volunteer(
    session_factory: Any,
    actor: str,
    volunteer_id: str,
    *,
    name: str | None = None,
    address: str | None = None,
    national_register_number: str | None = None,
    eid_document_number: str | None = None,
    help_periods: list[dict] | None = None,
    oidc_subject: str | None = None,
    clear_oidc_subject: bool = False,
    expected_revision: str | None = None,
) -> dict:
    provided: dict[str, Any] = {
        k: v
        for k, v in {
            "name": name,
            "address": address,
            "national_register_number": national_register_number,
            "eid_document_number": eid_document_number,
            "help_periods": help_periods,
            "oidc_subject": oidc_subject,
        }.items()
        if v is not None
    }
    # An omitted oidc_subject is indistinguishable from an explicit null once
    # filtered above, so clearing the link needs its own explicit flag —
    # otherwise the MCP tool could set the link but never unlink it (#1037 review).
    if clear_oidc_subject:
        provided["oidc_subject"] = None
    body = validate_with_schema(VolunteerUpdate, **provided)

    async with session_factory() as db:
        try:
            volunteer = await volunteers_service.get_volunteer_or_404(db, volunteer_id)
            return await saved(
                dump_response(
                    await volunteers_service.apply_volunteer_update(
                        db, volunteer, body, actor=actor, expected_revision=expected_revision
                    )
                ),
                get_volunteer(session_factory, volunteer_id),
            )
        except RevisionConflictError:
            return revision_conflict(await get_volunteer(session_factory, volunteer_id))
        except HTTPException as exc:
            raise as_value_error(exc) from exc


async def deactivate_volunteer(session_factory: Any, actor: str, volunteer_id: str) -> dict:
    """End a person's volunteering (the volunteer role is retired).

    See ``app.services.volunteers_service.deactivate_volunteer`` for the exact
    semantics.
    """
    async with session_factory() as db:
        try:
            volunteer = await volunteers_service.get_volunteer_or_404(db, volunteer_id)
        except HTTPException as exc:
            raise as_value_error(exc) from exc
        return dump_response(await volunteers_service.deactivate_volunteer(db, volunteer, actor=actor))


async def reactivate_volunteer(session_factory: Any, actor: str, volunteer_id: str) -> dict:
    """Undo ``deactivate_volunteer``: the person counts as an active volunteer again."""
    async with session_factory() as db:
        try:
            volunteer = await volunteers_service.get_volunteer_or_404(db, volunteer_id)
        except HTTPException as exc:
            raise as_value_error(exc) from exc
        return dump_response(await volunteers_service.reactivate_volunteer(db, volunteer, actor=actor))
