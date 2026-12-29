"""Admin (write) MCP tool implementations for press mentions ("In the news", #1805).

Mirrors ``app.routers.news``. Business logic lives in ``app.services.news_service`` and is shared with the REST
router. The optional image needs file bytes, so it is uploaded in the admin UI only; deleting an item here still
removes its image file, because the service does.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from app.mcp.utils import MCPToolError, find_item, revision_conflict, saved, validate_with_schema, with_revisions
from app.models import NewsItem
from app.schemas import NewsItemCreate, NewsItemUpdate
from app.services import news_service
from app.services.errors import RevisionConflictError, ServiceError
from app.services.record_revision import record_revisions


async def list_news_items(session_factory: Any) -> dict:
    """Every press mention and every language, published or not, newest article first (admin shape)."""
    async with session_factory() as db:
        revisions = await record_revisions(db, NewsItem)
        return {
            "news_items": with_revisions(
                [item.model_dump(mode="json") for item in await news_service.list_items(db)], revisions
            )
        }


async def create_news_item(
    session_factory: Any,
    actor: str,
    *,
    title_nl: str | None = None,
    title_fr: str | None = None,
    title_en: str | None = None,
    outlet: str | None = None,
    published_on: date | None = None,
    url: str | None = None,
    excerpt_nl: str | None = None,
    excerpt_fr: str | None = None,
    excerpt_en: str | None = None,
    published: bool = False,
) -> dict:
    body = validate_with_schema(
        NewsItemCreate,
        title_nl=title_nl,
        title_fr=title_fr,
        title_en=title_en,
        outlet=outlet,
        published_on=published_on,
        url=url,
        excerpt_nl=excerpt_nl,
        excerpt_fr=excerpt_fr,
        excerpt_en=excerpt_en,
        published=published,
    )
    async with session_factory() as db:
        try:
            return (await news_service.create_item(db, actor=actor, body=body)).model_dump(mode="json")
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def update_news_item(
    session_factory: Any,
    actor: str,
    item_id: str,
    *,
    title_nl: str | None = None,
    title_fr: str | None = None,
    title_en: str | None = None,
    outlet: str | None = None,
    published_on: date | None = None,
    url: str | None = None,
    excerpt_nl: str | None = None,
    excerpt_fr: str | None = None,
    excerpt_en: str | None = None,
    published: bool | None = None,
    expected_revision: str | None = None,
) -> dict:
    """Update a press mention. Omitted (``None``) leaves a field untouched; an explicit empty string clears
    a translation or an excerpt (the Dutch title, the outlet, the date and the address cannot be cleared)."""
    provided = {
        key: value
        for key, value in {
            "title_nl": title_nl,
            "title_fr": title_fr,
            "title_en": title_en,
            "outlet": outlet,
            "published_on": published_on,
            "url": url,
            "excerpt_nl": excerpt_nl,
            "excerpt_fr": excerpt_fr,
            "excerpt_en": excerpt_en,
            "published": published,
        }.items()
        if value is not None
    }
    body = validate_with_schema(NewsItemUpdate, **provided)
    async with session_factory() as db:
        try:
            return await saved(
                (
                    await news_service.update_item(
                        db, actor=actor, item_id=item_id, body=body, expected_revision=expected_revision
                    )
                ).model_dump(mode="json"),
                _current(session_factory, item_id),
            )
        except RevisionConflictError:
            return revision_conflict(await _current(session_factory, item_id))
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def delete_news_item(
    session_factory: Any, actor: str, item_id: str, *, expected_revision: str | None = None
) -> dict:
    async with session_factory() as db:
        try:
            return await news_service.delete_item(db, actor=actor, item_id=item_id, expected_revision=expected_revision)
        except RevisionConflictError:
            return revision_conflict(await _current(session_factory, item_id))
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def _current(session_factory: Any, item_id: str) -> dict:
    return find_item((await list_news_items(session_factory))["news_items"], item_id)
