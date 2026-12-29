"""Admin (write) MCP tool implementations for announcements.

Mirrors ``app.routers.announcements``. Business logic lives in
``app.services.announcements_service`` and is shared with the REST router.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.mcp.utils import MCPToolError, find_item, revision_conflict, saved, validate_with_schema, with_revisions
from app.models import Announcement
from app.schemas import AnnouncementCreate, AnnouncementLevel, AnnouncementReorder, AnnouncementUpdate
from app.services import announcements_service as service
from app.services.errors import RevisionConflictError, ServiceError
from app.services.record_revision import record_revisions


async def list_announcements(session_factory: Any) -> dict:
    """Every announcement, published or not, in display order (admin shape)."""
    async with session_factory() as db:
        revisions = await record_revisions(db, Announcement)
        return {"announcements": with_revisions([item.model_dump() for item in await service.list_all(db)], revisions)}


async def create_announcement(
    session_factory: Any,
    actor: str,
    *,
    text_nl: str | None = None,
    text_fr: str | None = None,
    text_en: str | None = None,
    level: AnnouncementLevel = "info",
    published: bool = False,
    starts_at: datetime | None = None,
    ends_at: datetime | None = None,
    link_url: str | None = None,
    link_label_nl: str | None = None,
    link_label_fr: str | None = None,
    link_label_en: str | None = None,
) -> dict:
    body = validate_with_schema(
        AnnouncementCreate,
        text_nl=text_nl,
        text_fr=text_fr,
        text_en=text_en,
        level=level,
        published=published,
        starts_at=starts_at,
        ends_at=ends_at,
        link_url=link_url,
        link_label_nl=link_label_nl,
        link_label_fr=link_label_fr,
        link_label_en=link_label_en,
    )
    async with session_factory() as db:
        try:
            return (await service.create(db, actor=actor, body=body, request_id=None)).model_dump()
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def update_announcement(
    session_factory: Any,
    actor: str,
    announcement_id: str,
    *,
    text_nl: str | None = None,
    text_fr: str | None = None,
    text_en: str | None = None,
    level: AnnouncementLevel | None = None,
    published: bool | None = None,
    starts_at: datetime | None = None,
    clear_starts_at: bool = False,
    ends_at: datetime | None = None,
    clear_ends_at: bool = False,
    link_url: str | None = None,
    clear_link_url: bool = False,
    link_label_nl: str | None = None,
    link_label_fr: str | None = None,
    link_label_en: str | None = None,
    expected_revision: str | None = None,
) -> dict:
    """Update an announcement.

    Omitted (``None``) leaves a field untouched; an explicit empty string clears a
    translation or a link label, and the ``clear_*`` flags remove the schedule window ends
    and the link. The merged result is validated, so Dutch must keep its text
    (and its link label while there is a link).
    """
    provided: dict[str, Any] = {
        k: v
        for k, v in {
            "text_nl": text_nl,
            "text_fr": text_fr,
            "text_en": text_en,
            "level": level,
            "published": published,
            "starts_at": starts_at,
            "ends_at": ends_at,
            "link_url": link_url,
            "link_label_nl": link_label_nl,
            "link_label_fr": link_label_fr,
            "link_label_en": link_label_en,
        }.items()
        if v is not None
    }
    for name, clear in (("starts_at", clear_starts_at), ("ends_at", clear_ends_at), ("link_url", clear_link_url)):
        if clear:
            provided[name] = None
    body = validate_with_schema(AnnouncementUpdate, **provided)
    async with session_factory() as db:
        try:
            return await saved(
                (
                    await service.update(
                        db,
                        actor=actor,
                        item_id=announcement_id,
                        body=body,
                        request_id=None,
                        expected_revision=expected_revision,
                    )
                ).model_dump(),
                _current(session_factory, announcement_id),
            )
        except RevisionConflictError:
            return revision_conflict(await _current(session_factory, announcement_id))
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def reorder_announcements(session_factory: Any, actor: str, *, ordered_ids: list[str]) -> dict:
    """Reassign every announcement's display position to match ``ordered_ids``."""
    body = validate_with_schema(AnnouncementReorder, ordered_ids=ordered_ids)
    async with session_factory() as db:
        try:
            return {
                "announcements": [
                    item.model_dump()
                    for item in await service.reorder(db, actor=actor, ordered_ids=body.ordered_ids, request_id=None)
                ]
            }
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def delete_announcement(
    session_factory: Any, actor: str, announcement_id: str, *, expected_revision: str | None = None
) -> dict:
    async with session_factory() as db:
        try:
            await service.delete(
                db, actor=actor, item_id=announcement_id, request_id=None, expected_revision=expected_revision
            )
        except RevisionConflictError:
            return revision_conflict(await _current(session_factory, announcement_id))
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc
    return {"deleted": True, "id": announcement_id}


async def _current(session_factory: Any, announcement_id: str) -> dict:
    return find_item((await list_announcements(session_factory))["announcements"], announcement_id)
