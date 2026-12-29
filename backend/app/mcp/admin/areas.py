"""Admin (write) MCP tool implementations for floor-plan area management.

Mirrors ``app.routers.areas``. Business logic lives in
``app.services.areas_service`` and is shared with the REST router.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from app.mcp.utils import MCPToolError, dump_response, revision_conflict, validate_with_schema
from app.models import Area
from app.schemas import AreaCreate, AreaUpdate
from app.services import areas_service
from app.services.errors import RevisionConflictError, ServiceError
from app.services.record_revision import area_revision


async def create_area(
    session_factory: Any,
    actor: str,
    *,
    layout_id: str,
    label: str,
    icon: str = "bi-shop",
    organization_id: int | None = None,
    width_m: float = 1.5,
    length_m: float = 1.0,
    x: float = 50.0,
    y: float = 50.0,
    rotation: int = 0,
) -> dict:
    body = validate_with_schema(
        AreaCreate,
        layout_id=layout_id,
        label=label,
        icon=icon,
        organization_id=organization_id,
        width_m=width_m,
        length_m=length_m,
        x=x,
        y=y,
        rotation=rotation,
    )
    async with session_factory() as db:
        try:
            return dump_response(await areas_service.create_area(db, actor=actor, body=body))
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def list_areas(session_factory: Any, layout_id: str | None = None) -> dict:
    async with session_factory() as db:
        # Read the rows first and keep them: the service's query returns these same objects.
        statement = select(Area) if layout_id is None else select(Area).where(Area.layout_id == layout_id)
        rows = (await db.execute(statement)).scalars().all()
        revisions = {row.id: area_revision(row) for row in rows}
        areas = dump_response(await areas_service.list_areas(db, layout_id))
        return {"areas": [{**item, "revision": revisions.get(item["id"])} for item in areas]}


async def get_area(session_factory: Any, area_id: str) -> dict:
    async with session_factory() as db:
        try:
            row = await db.get(Area, area_id)
            revision = area_revision(row) if row is not None else None
            return {**dump_response(await areas_service.get_area(db, area_id)), "revision": revision}
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def update_area(
    session_factory: Any,
    actor: str,
    area_id: str,
    *,
    label: str | None = None,
    icon: str | None = None,
    organization_id: int | None = None,
    clear_organization_id: bool = False,
    width_m: float | None = None,
    length_m: float | None = None,
    x: float | None = None,
    y: float | None = None,
    rotation: int | None = None,
    expected_revision: str | None = None,
) -> dict:
    provided: dict[str, Any] = {
        k: v
        for k, v in {
            "label": label,
            "icon": icon,
            "width_m": width_m,
            "length_m": length_m,
            "x": x,
            "y": y,
            "rotation": rotation,
        }.items()
        if v is not None
    }
    # organization_id has no natural "clear" sentinel (a real organization id is
    # never legitimately blank), so clear_organization_id distinguishes "leave
    # unchanged" (omitted, clear_organization_id=False) from "explicitly unset"
    # (clear_organization_id=True) the way REST distinguishes an absent JSON key
    # from an explicit ``null`` via ``model_fields_set``.
    if organization_id is not None and clear_organization_id:
        raise MCPToolError("Pass either organization_id or clear_organization_id, not both.")
    if organization_id is not None:
        provided["organization_id"] = organization_id
    elif clear_organization_id:
        provided["organization_id"] = None

    body = validate_with_schema(AreaUpdate, **provided)
    async with session_factory() as db:
        try:
            row = await db.get(Area, area_id)
            payload = await areas_service.update_area(
                db, actor=actor, area_id=area_id, body=body, expected_revision=expected_revision
            )
            # The service updated this same object.
            return {**dump_response(payload), "revision": area_revision(row) if row is not None else None}
        except RevisionConflictError:
            pass
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc
    return revision_conflict(await get_area(session_factory, area_id))


async def delete_area(session_factory: Any, actor: str, area_id: str, *, expected_revision: str | None = None) -> dict:
    async with session_factory() as db:
        try:
            return await areas_service.delete_area(
                db, actor=actor, area_id=area_id, expected_revision=expected_revision
            )
        except RevisionConflictError:
            pass
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc
    return revision_conflict(await get_area(session_factory, area_id))
