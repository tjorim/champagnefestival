"""Admin (write) MCP tool implementations for the press kit downloads (#1806).

Mirrors ``app.routers.press_kit``. Business logic lives in ``app.services.press_kit_service`` and is shared with the
REST router. The file needs bytes, so it is uploaded in the admin UI only; an item created here is a draft without a
file and cannot be published until one is uploaded. Deleting an item here still removes its file, because the service
does.
"""

from __future__ import annotations

from typing import Any

from app.mcp.utils import MCPToolError, find_item, revision_conflict, saved, validate_with_schema, with_revisions
from app.models import PressKitItem
from app.schemas import PressKitItemCreate, PressKitItemUpdate, PressKitReorder
from app.services import press_kit_service
from app.services.errors import RevisionConflictError, ServiceError
from app.services.record_revision import record_revisions


async def list_press_kit_items(session_factory: Any) -> dict:
    """Every download and every language, published or not, in display order (admin shape)."""
    async with session_factory() as db:
        revisions = await record_revisions(db, PressKitItem)
        return {
            "press_kit_items": with_revisions(
                [item.model_dump(mode="json") for item in await press_kit_service.list_items(db)], revisions
            )
        }


async def create_press_kit_item(
    session_factory: Any,
    actor: str,
    *,
    title_nl: str | None = None,
    title_fr: str | None = None,
    title_en: str | None = None,
    description_nl: str | None = None,
    description_fr: str | None = None,
    description_en: str | None = None,
) -> dict:
    body = validate_with_schema(
        PressKitItemCreate,
        title_nl=title_nl,
        title_fr=title_fr,
        title_en=title_en,
        description_nl=description_nl,
        description_fr=description_fr,
        description_en=description_en,
    )
    async with session_factory() as db:
        try:
            return (await press_kit_service.create_item(db, actor=actor, body=body)).model_dump(mode="json")
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def update_press_kit_item(
    session_factory: Any,
    actor: str,
    item_id: str,
    *,
    title_nl: str | None = None,
    title_fr: str | None = None,
    title_en: str | None = None,
    description_nl: str | None = None,
    description_fr: str | None = None,
    description_en: str | None = None,
    published: bool | None = None,
    expected_revision: str | None = None,
) -> dict:
    """Update a download. Omitted (``None``) leaves a field untouched; an explicit empty string clears a
    translation or a description (the Dutch title cannot be cleared). Publishing needs an uploaded file."""
    provided = {
        key: value
        for key, value in {
            "title_nl": title_nl,
            "title_fr": title_fr,
            "title_en": title_en,
            "description_nl": description_nl,
            "description_fr": description_fr,
            "description_en": description_en,
            "published": published,
        }.items()
        if value is not None
    }
    body = validate_with_schema(PressKitItemUpdate, **provided)
    async with session_factory() as db:
        try:
            return await saved(
                (
                    await press_kit_service.update_item(
                        db, actor=actor, item_id=item_id, body=body, expected_revision=expected_revision
                    )
                ).model_dump(mode="json"),
                _current(session_factory, item_id),
            )
        except RevisionConflictError:
            return revision_conflict(await _current(session_factory, item_id))
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def delete_press_kit_item(
    session_factory: Any, actor: str, item_id: str, *, expected_revision: str | None = None
) -> dict:
    async with session_factory() as db:
        try:
            return await press_kit_service.delete_item(
                db, actor=actor, item_id=item_id, expected_revision=expected_revision
            )
        except RevisionConflictError:
            return revision_conflict(await _current(session_factory, item_id))
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def reorder_press_kit_items(session_factory: Any, actor: str, *, ordered_ids: list[str]) -> dict:
    """Reassign every download's position to match ``ordered_ids``, which must name every item exactly once."""
    body = validate_with_schema(PressKitReorder, ordered_ids=ordered_ids)
    async with session_factory() as db:
        try:
            items = await press_kit_service.reorder_items(db, actor=actor, ordered_ids=body.ordered_ids)
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc
        return {"press_kit_items": [item.model_dump(mode="json") for item in items]}


async def _current(session_factory: Any, item_id: str) -> dict:
    return find_item((await list_press_kit_items(session_factory))["press_kit_items"], item_id)
