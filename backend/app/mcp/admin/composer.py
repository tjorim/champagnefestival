"""Admin (write) MCP tool implementations for the central composer.

Mirrors ``app.routers.composer``. Business logic lives in
``app.services.composer_service`` and is shared with the REST router; delivery
itself runs through the durable outbox, so scheduling only enqueues it.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.core.ratelimit import check_rate_limit
from app.mcp.utils import MCPToolError, revision_conflict, saved, validate_with_schema, with_revisions
from app.models import ComposedMessage
from app.schemas import (
    AnnouncementLevel,
    ComposedMessageCreate,
    ComposedMessageScheduleRequest,
    ComposedMessageToolChannel,
    ComposedMessageUpdate,
)
from app.services import composer_service as service
from app.services.errors import RevisionConflictError, ServiceError
from app.services.record_revision import record_revisions


async def list_composed_messages(session_factory: Any) -> dict:
    """Every composed message, newest first, with its state and push delivery counts."""
    async with session_factory() as db:
        revisions = await record_revisions(db, ComposedMessage)
        return {"messages": with_revisions([item.model_dump() for item in await service.list_messages(db)], revisions)}


async def get_composed_message(session_factory: Any, message_id: str) -> dict:
    async with session_factory() as db:
        try:
            revisions = await record_revisions(db, ComposedMessage, [message_id])
            message = await service.to_out(db, await service.get_message(db, message_id))
            [item] = with_revisions([message.model_dump()], revisions)
            return item
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def create_composed_message(
    session_factory: Any,
    actor: str,
    *,
    channels: list[ComposedMessageToolChannel],
    title_nl: str | None = None,
    title_fr: str | None = None,
    title_en: str | None = None,
    body_nl: str | None = None,
    body_fr: str | None = None,
    body_en: str | None = None,
    level: AnnouncementLevel = "info",
    link_url: str | None = None,
) -> dict:
    body = validate_with_schema(
        ComposedMessageCreate,
        channels=channels,
        title_nl=title_nl,
        title_fr=title_fr,
        title_en=title_en,
        body_nl=body_nl,
        body_fr=body_fr,
        body_en=body_en,
        level=level,
        link_url=link_url,
    )
    async with session_factory() as db:
        try:
            return (await service.create_draft(db, actor=actor, body=body, request_id=None)).model_dump()
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def update_composed_message(
    session_factory: Any,
    actor: str,
    message_id: str,
    *,
    channels: list[ComposedMessageToolChannel] | None = None,
    title_nl: str | None = None,
    title_fr: str | None = None,
    title_en: str | None = None,
    body_nl: str | None = None,
    body_fr: str | None = None,
    body_en: str | None = None,
    level: AnnouncementLevel | None = None,
    link_url: str | None = None,
    clear_link_url: bool = False,
    expected_revision: str | None = None,
) -> dict:
    """Update a composed message that is still a draft.

    Omitted (``None``) leaves a field untouched; an explicit empty string clears a
    translation and ``clear_link_url`` removes the link. The merged result is validated.
    """
    provided: dict[str, Any] = {
        k: v
        for k, v in {
            "channels": channels,
            "title_nl": title_nl,
            "title_fr": title_fr,
            "title_en": title_en,
            "body_nl": body_nl,
            "body_fr": body_fr,
            "body_en": body_en,
            "level": level,
            "link_url": link_url,
        }.items()
        if v is not None
    }
    if clear_link_url:
        provided["link_url"] = None
    body = validate_with_schema(ComposedMessageUpdate, **provided)
    async with session_factory() as db:
        try:
            return await saved(
                (
                    await service.update_draft(
                        db,
                        actor=actor,
                        message_id=message_id,
                        body=body,
                        request_id=None,
                        expected_revision=expected_revision,
                    )
                ).model_dump(),
                get_composed_message(session_factory, message_id),
            )
        except RevisionConflictError:
            return revision_conflict(await get_composed_message(session_factory, message_id))
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def schedule_composed_message(
    session_factory: Any,
    actor: str,
    message_id: str,
    *,
    scheduled_at: datetime | None = None,
    expected_revision: str | None = None,
) -> dict:
    """Send a draft: ``scheduled_at`` omitted publishes as soon as the worker next polls."""
    body = validate_with_schema(ComposedMessageScheduleRequest, scheduled_at=scheduled_at)
    # Same in-process limiter and scope as the REST route: a low-volume, outward-facing action.
    if not check_rate_limit(actor, scope="composer-schedule", max_requests=10):
        raise MCPToolError("Too many requests. Please try again later.")
    async with session_factory() as db:
        try:
            return await saved(
                (
                    await service.schedule_send(
                        db,
                        actor=actor,
                        message_id=message_id,
                        scheduled_at=body.scheduled_at,
                        request_id=None,
                        expected_revision=expected_revision,
                    )
                ).model_dump(),
                get_composed_message(session_factory, message_id),
            )
        except RevisionConflictError:
            return revision_conflict(await get_composed_message(session_factory, message_id))
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc
