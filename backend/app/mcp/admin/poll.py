"""Admin (write) MCP tool implementations for the volunteer poll: questions, meal options and answers.

Mirrors ``app.routers.poll_questions`` and ``app.routers.poll_options``. Business logic lives in
``app.services.poll_questions_service`` and ``app.services.poll_options_service`` and is shared with the REST
routers; this module is responsible only for validating MCP kwargs into a schema instance and translating
``HTTPException`` into ``MCPToolError`` at its own boundary.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import HTTPException

from app.core.translations import Language
from app.mcp.utils import (
    as_value_error,
    find_item,
    get_or_error,
    revision_conflict,
    saved,
    validate_with_schema,
    with_revisions,
)
from app.models import EditionPollOption, EditionPollQuestion
from app.schemas import (
    AdminPollOrderIn,
    DietaryTag,
    PollAttendanceItem,
    PollChoiceItem,
    PollOptionCreate,
    PollOptionReorder,
    PollOptionUpdate,
    PollQuestionCopy,
    PollQuestionCreate,
    PollQuestionKind,
    PollQuestionReorder,
    PollQuestionUpdate,
    PollRatingItem,
    PollSelectionItem,
    PollTextItem,
)
from app.services import poll_options_service, poll_questions_service
from app.services.errors import RevisionConflictError
from app.services.record_revision import poll_order_revision, record_revisions

# --- Questions ------------------------------------------------------------------------------------


async def list_poll_questions(session_factory: Any, edition_id: str, locale: Language | None = None) -> list[dict]:
    async with session_factory() as db:
        try:
            option_revisions = await record_revisions(db, EditionPollOption)
            revisions = await record_revisions(db, EditionPollQuestion)
            questions = [
                item.model_dump() for item in await poll_questions_service.list_poll_questions(db, edition_id, locale)
            ]
            for question in questions:
                with_revisions(question["options"], option_revisions)
            return with_revisions(questions, revisions)
        except HTTPException as exc:
            raise as_value_error(exc) from exc


async def create_poll_question(
    session_factory: Any,
    actor: str,
    *,
    edition_id: str,
    kind: PollQuestionKind,
    title_nl: str | None = None,
    title_fr: str | None = None,
    title_en: str | None = None,
    description_nl: str | None = None,
    description_fr: str | None = None,
    description_en: str | None = None,
    event_id: str | None = None,
    closes_at: datetime | None = None,
) -> dict:
    body = validate_with_schema(
        PollQuestionCreate,
        edition_id=edition_id,
        event_id=event_id,
        kind=kind,
        title_nl=title_nl,
        title_fr=title_fr,
        title_en=title_en,
        description_nl=description_nl,
        description_fr=description_fr,
        description_en=description_en,
        closes_at=closes_at,
    )
    async with session_factory() as db:
        try:
            return (await poll_questions_service.create_poll_question(db, body, actor=actor)).model_dump()
        except HTTPException as exc:
            raise as_value_error(exc) from exc


async def update_poll_question(
    session_factory: Any,
    actor: str,
    question_id: str,
    *,
    title_nl: str | None = None,
    title_fr: str | None = None,
    title_en: str | None = None,
    description_nl: str | None = None,
    description_fr: str | None = None,
    description_en: str | None = None,
    event_id: str | None = None,
    closes_at: datetime | None = None,
    clear_event: bool = False,
    reopen: bool = False,
    expected_revision: str | None = None,
) -> dict:
    """Partially update a question. ``closes_at`` sets when volunteers can no longer change their answer (a
    past time closes the question now); ``reopen=True`` clears it. Omitted fields stay as they are, and an
    empty string clears a translation. ``event_id`` links a volunteer-only event; ``clear_event`` unlinks it before answers exist."""
    if clear_event and event_id is not None:
        raise as_value_error(HTTPException(422, "Give event_id or clear_event, not both."))
    if reopen and closes_at is not None:
        raise as_value_error(HTTPException(422, "Give either closes_at or reopen, not both."))
    provided: dict[str, Any] = {
        name: value
        for name, value in {
            "title_nl": title_nl,
            "title_fr": title_fr,
            "title_en": title_en,
            "description_nl": description_nl,
            "description_fr": description_fr,
            "description_en": description_en,
        }.items()
        if value is not None
    }
    if clear_event:
        provided["event_id"] = None
    elif event_id is not None:
        provided["event_id"] = event_id
    if reopen:
        provided["closes_at"] = None
    elif closes_at is not None:
        provided["closes_at"] = closes_at
    body = validate_with_schema(PollQuestionUpdate, **provided)
    async with session_factory() as db:
        try:
            return await saved(
                (
                    await poll_questions_service.update_poll_question(
                        db, question_id, body, actor=actor, expected_revision=expected_revision
                    )
                ).model_dump(),
                _current_question(session_factory, question_id),
            )
        except RevisionConflictError:
            return revision_conflict(await _current_question(session_factory, question_id))
        except HTTPException as exc:
            raise as_value_error(exc) from exc


async def delete_poll_question(
    session_factory: Any,
    actor: str,
    question_id: str,
    *,
    confirm_answers: bool = False,
    notify: bool = True,
    expected_revision: str | None = None,
) -> dict:
    async with session_factory() as db:
        try:
            await poll_questions_service.delete_poll_question(
                db,
                question_id,
                actor=actor,
                confirm_answers=confirm_answers,
                notify=notify,
                expected_revision=expected_revision,
            )
        except RevisionConflictError:
            return revision_conflict(await _current_question(session_factory, question_id))
        except HTTPException as exc:
            raise as_value_error(exc) from exc
    return {"deleted": True, "id": question_id}


async def reorder_poll_questions(session_factory: Any, actor: str, *, edition_id: str, ordered_ids: list[str]) -> dict:
    body = validate_with_schema(PollQuestionReorder, edition_id=edition_id, ordered_ids=ordered_ids)
    async with session_factory() as db:
        try:
            return {
                "questions": [
                    item.model_dump()
                    for item in await poll_questions_service.reorder_poll_questions(db, body, actor=actor)
                ]
            }
        except HTTPException as exc:
            raise as_value_error(exc) from exc


async def copy_poll_questions(session_factory: Any, actor: str, *, from_edition_id: str, to_edition_id: str) -> dict:
    body = validate_with_schema(PollQuestionCopy, from_edition_id=from_edition_id, to_edition_id=to_edition_id)
    async with session_factory() as db:
        try:
            return {
                "created": [
                    item.model_dump()
                    for item in await poll_questions_service.copy_poll_questions(db, body, actor=actor)
                ]
            }
        except HTTPException as exc:
            raise as_value_error(exc) from exc


# --- Meal options ---------------------------------------------------------------------------------


async def create_poll_option(
    session_factory: Any,
    actor: str,
    *,
    question_id: str,
    label_nl: str | None = None,
    label_fr: str | None = None,
    label_en: str | None = None,
    dietary_tags: list[DietaryTag] | None = None,
) -> dict:
    body = validate_with_schema(
        PollOptionCreate,
        question_id=question_id,
        label_nl=label_nl,
        label_fr=label_fr,
        label_en=label_en,
        dietary_tags=dietary_tags or [],
    )
    async with session_factory() as db:
        try:
            return (await poll_options_service.create_poll_option(db, body, actor=actor)).model_dump()
        except HTTPException as exc:
            raise as_value_error(exc) from exc


async def list_poll_options(
    session_factory: Any,
    question_id: str | None = None,
    edition_id: str | None = None,
    locale: Language | None = None,
) -> list[dict]:
    async with session_factory() as db:
        revisions = await record_revisions(db, EditionPollOption)
        options = await poll_options_service.list_poll_options(
            db, question_id=question_id, edition_id=edition_id, locale=locale
        )
        return with_revisions([item.model_dump() for item in options], revisions)


async def update_poll_option(
    session_factory: Any,
    actor: str,
    option_id: str,
    *,
    label_nl: str | None = None,
    label_fr: str | None = None,
    label_en: str | None = None,
    dietary_tags: list[DietaryTag] | None = None,
    expected_revision: str | None = None,
) -> dict:
    provided: dict[str, Any] = {
        k: v
        for k, v in {
            "label_nl": label_nl,
            "label_fr": label_fr,
            "label_en": label_en,
            "dietary_tags": dietary_tags,
        }.items()
        if v is not None
    }
    body = validate_with_schema(PollOptionUpdate, **provided)
    async with session_factory() as db:
        try:
            return await saved(
                (
                    await poll_options_service.update_poll_option(
                        db, option_id, body, actor=actor, expected_revision=expected_revision
                    )
                ).model_dump(),
                _current_option(session_factory, option_id),
            )
        except RevisionConflictError:
            return revision_conflict(await _current_option(session_factory, option_id))
        except HTTPException as exc:
            raise as_value_error(exc) from exc


async def delete_poll_option(
    session_factory: Any,
    actor: str,
    option_id: str,
    *,
    confirm_selections: bool = False,
    notify: bool = True,
    expected_revision: str | None = None,
) -> dict:
    async with session_factory() as db:
        try:
            await poll_options_service.delete_poll_option(
                db,
                option_id,
                actor=actor,
                confirm_selections=confirm_selections,
                notify=notify,
                expected_revision=expected_revision,
            )
        except RevisionConflictError:
            return revision_conflict(await _current_option(session_factory, option_id))
        except HTTPException as exc:
            raise as_value_error(exc) from exc
        return {"deleted": True, "id": option_id}


async def reorder_poll_options(session_factory: Any, actor: str, *, question_id: str, ordered_ids: list[str]) -> dict:
    body = validate_with_schema(PollOptionReorder, question_id=question_id, ordered_ids=ordered_ids)
    async with session_factory() as db:
        try:
            return {
                "options": [
                    item.model_dump() for item in await poll_options_service.reorder_poll_options(db, body, actor=actor)
                ]
            }
        except HTTPException as exc:
            raise as_value_error(exc) from exc


# --- Answers --------------------------------------------------------------------------------------


async def list_poll_orders(session_factory: Any, edition_id: str, locale: Language | None = None) -> dict:
    async with session_factory() as db:
        try:
            orders = await poll_questions_service.list_poll_orders(db, edition_id, locale)
            revisions = {order.volunteer_id: poll_order_revision(order) for order in orders.volunteers}
            result = orders.model_dump()
            with_revisions(result["volunteers"], revisions, key="volunteer_id")
            return result
        except HTTPException as exc:
            raise as_value_error(exc) from exc


async def set_volunteer_poll_order(
    session_factory: Any,
    actor: str,
    *,
    edition_id: str,
    volunteer_id: str,
    selections: list[PollSelectionItem] | None = None,
    attendance: list[PollAttendanceItem] | None = None,
    choices: list[PollChoiceItem] | None = None,
    texts: list[PollTextItem] | None = None,
    ratings: list[PollRatingItem] | None = None,
    note: str | None = None,
    confirm_closed: bool = False,
    expected_revision: str | None = None,
) -> dict:
    """Enter or correct a volunteer's answers. ``selections`` and ``attendance`` replace all their picks and
    yes/no answers for the edition. ``choices``, ``texts`` and ``ratings`` also replace the corresponding
    answers (omitted lists clear them); ``note`` omitted keeps their note and an empty string clears it. A change
    to a closed question needs ``confirm_closed``."""
    body = validate_with_schema(
        AdminPollOrderIn,
        selections=selections or [],
        attendance=attendance or [],
        choices=choices or [],
        texts=texts or [],
        ratings=ratings or [],
        note=note,
        confirm_closed=confirm_closed,
    )
    async with session_factory() as db:
        try:
            return await saved(
                (
                    await poll_questions_service.set_volunteer_poll_order(
                        db, edition_id, volunteer_id, body, actor=actor, expected_revision=expected_revision
                    )
                ).model_dump(),
                _current_order(session_factory, edition_id, volunteer_id),
            )
        except RevisionConflictError:
            return revision_conflict(await _current_order(session_factory, edition_id, volunteer_id))
        except HTTPException as exc:
            raise as_value_error(exc) from exc


# --- Current records, for conflicts and answers ---------------------------------------------------


async def _current_question(session_factory: Any, question_id: str) -> dict:
    async with session_factory() as db:
        question = await get_or_error(db, EditionPollQuestion, question_id, "Poll question not found.")
        edition_id = question.edition_id
    return find_item(await list_poll_questions(session_factory, edition_id), question_id)


async def _current_option(session_factory: Any, option_id: str) -> dict:
    async with session_factory() as db:
        option = await get_or_error(db, EditionPollOption, option_id, "Poll option not found.")
        question_id = option.question_id
    return find_item(await list_poll_options(session_factory, question_id=question_id), option_id)


async def _current_order(session_factory: Any, edition_id: str, volunteer_id: str) -> dict:
    orders = await list_poll_orders(session_factory, edition_id)
    return find_item(orders["volunteers"], volunteer_id, key="volunteer_id")
