"""Admin (write) MCP tool implementations for FAQ item management.

Mirrors ``app.routers.faq``. Business logic lives in
``app.services.faq_service`` and is shared with the REST router.
"""

from __future__ import annotations

from typing import Any

from app.mcp.utils import MCPToolError, find_item, revision_conflict, saved, validate_with_schema, with_revisions
from app.models import FaqItem
from app.schemas import FaqItemCreate, FaqItemReorder, FaqItemUpdate
from app.services import faq_service
from app.services.errors import RevisionConflictError, ServiceError
from app.services.record_revision import record_revisions


async def create_faq_item(
    session_factory: Any,
    actor: str,
    *,
    question_nl: str | None = None,
    question_fr: str | None = None,
    question_en: str | None = None,
    answer_nl: str | None = None,
    answer_fr: str | None = None,
    answer_en: str | None = None,
    published: bool = True,
) -> dict:
    body = validate_with_schema(
        FaqItemCreate,
        question_nl=question_nl,
        question_fr=question_fr,
        question_en=question_en,
        answer_nl=answer_nl,
        answer_fr=answer_fr,
        answer_en=answer_en,
        published=published,
    )
    async with session_factory() as db:
        try:
            return (await faq_service.create_faq_item(db, actor=actor, body=body)).model_dump()
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def list_faq_items(session_factory: Any) -> dict:
    """Every FAQ item and every locale, published or not, in display order (admin shape)."""
    async with session_factory() as db:
        revisions = await record_revisions(db, FaqItem)
        return {
            "faq_items": with_revisions([item.model_dump() for item in await faq_service.list_faq_items(db)], revisions)
        }


async def update_faq_item(
    session_factory: Any,
    actor: str,
    faq_item_id: str,
    *,
    question_nl: str | None = None,
    question_fr: str | None = None,
    question_en: str | None = None,
    answer_nl: str | None = None,
    answer_fr: str | None = None,
    answer_en: str | None = None,
    published: bool | None = None,
    expected_revision: str | None = None,
) -> dict:
    """Update an FAQ item.

    Omitted (``None``) leaves a field untouched; an explicit empty string clears a
    translation (Dutch keeps its question and answer, so it cannot be cleared).
    """
    provided = {
        k: v
        for k, v in {
            "question_nl": question_nl,
            "question_fr": question_fr,
            "question_en": question_en,
            "answer_nl": answer_nl,
            "answer_fr": answer_fr,
            "answer_en": answer_en,
            "published": published,
        }.items()
        if v is not None
    }
    body = validate_with_schema(FaqItemUpdate, **provided)
    async with session_factory() as db:
        try:
            return await saved(
                (
                    await faq_service.update_faq_item(
                        db, actor=actor, faq_item_id=faq_item_id, body=body, expected_revision=expected_revision
                    )
                ).model_dump(),
                _current(session_factory, faq_item_id),
            )
        except RevisionConflictError:
            return revision_conflict(await _current(session_factory, faq_item_id))
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def delete_faq_item(
    session_factory: Any, actor: str, faq_item_id: str, *, expected_revision: str | None = None
) -> dict:
    async with session_factory() as db:
        try:
            return await faq_service.delete_faq_item(
                db, actor=actor, faq_item_id=faq_item_id, expected_revision=expected_revision
            )
        except RevisionConflictError:
            return revision_conflict(await _current(session_factory, faq_item_id))
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def reorder_faq_items(session_factory: Any, actor: str, *, ordered_ids: list[str]) -> dict:
    """Reassign every FAQ item's display position to match ``ordered_ids``.

    ``ordered_ids`` must name every existing FAQ item exactly once — the same
    semantics the admin UI's reorder control uses (#836).
    """
    body = validate_with_schema(FaqItemReorder, ordered_ids=ordered_ids)
    async with session_factory() as db:
        try:
            return {
                "faq_items": [
                    item.model_dump()
                    for item in await faq_service.reorder_faq_items(db, actor=actor, ordered_ids=body.ordered_ids)
                ]
            }
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def _current(session_factory: Any, faq_item_id: str) -> dict:
    return find_item((await list_faq_items(session_factory))["faq_items"], faq_item_id)
