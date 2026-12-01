"""Managed text pages: History and Practical information (#1802, step 5 of #1670).

Used by ``app.routers.content_pages`` (REST) and the public page registry
(``app.services.public_page_content``). One row per page key, edited in place: no versions and no
draft/publish history (these are not legal documents, see ``app.services.policies_service`` for those),
``published`` is the one visibility switch.

Which pages exist is decided in code (``app.services.content_page_defs``): migration 025 seeds a row for each
as an unpublished draft and ``ensure_pages`` creates a missing one at startup (a SQLite development instance
has no migration). A page is never created or deleted through the API, so its URL cannot go away or change by
accident; an admin edits the text and publishes or unpublishes it.
"""

from __future__ import annotations

from typing import cast

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.vocabularies import Locale
from app.models import ContentPage
from app.schemas import ContentPageOut, ContentPagePublicOut, ContentPageSummaryOut, ContentPageUpdate
from app.services.audit_service import write_audit_entry
from app.services.content_page_defs import CONTENT_PAGE_DEFINITIONS, DEFINITIONS_BY_KEY, ContentPageDefinition
from app.services.errors import NotFoundError, ValidationFailedError
from app.services.policy_markdown import render_markdown
from app.services.public_render_cache import notify_render_cache_invalidate

_TRANSLATED_FIELDS = ("title_fr", "title_en", "body_fr", "body_en")  # optional: empty clears


def _new_page(definition: ContentPageDefinition) -> ContentPage:
    return ContentPage(
        key=definition.key,
        title_nl=definition.titles["nl"],
        title_fr=definition.titles["fr"],
        title_en=definition.titles["en"],
        body_nl="",
        published=False,
    )


async def ensure_pages(db: AsyncSession) -> None:
    """Create the rows that are missing, as unpublished drafts. Idempotent, and safe when two workers start at once."""
    existing = set((await db.execute(select(ContentPage.key))).scalars().all())
    missing = [definition for definition in CONTENT_PAGE_DEFINITIONS if definition.key not in existing]
    if not missing:
        return
    db.add_all(_new_page(definition) for definition in missing)
    try:
        await db.commit()
    except IntegrityError:  # another worker created them first
        await db.rollback()


async def list_pages(db: AsyncSession) -> list[ContentPageOut]:
    """Every page and every language, published or not, in the order of the definitions (admin shape)."""
    rows = {page.key: page for page in (await db.execute(select(ContentPage))).scalars().all()}
    return [ContentPageOut.model_validate(rows[d.key]) for d in CONTENT_PAGE_DEFINITIONS if d.key in rows]


async def update_page(
    db: AsyncSession, *, actor: str, key: str, body: ContentPageUpdate, request_id: str | None = None
) -> ContentPageOut:
    definition = DEFINITIONS_BY_KEY.get(key)
    if definition is None:
        raise NotFoundError(f"Content page '{key}' not found.", code="content_page_not_found")
    page = (await db.execute(select(ContentPage).where(ContentPage.key == key).with_for_update())).scalar_one_or_none()
    if page is None:  # a database that was never seeded: the page exists in code, so start it as a draft
        await ensure_pages(db)  # tolerates another worker doing the same at the same moment
        page = (await db.execute(select(ContentPage).where(ContentPage.key == key).with_for_update())).scalar_one()

    changes = body.model_dump(exclude_unset=True)
    # Dutch is required: a null leaves it alone, an empty title is refused, an empty body is a draft.
    title_nl = changes.get("title_nl")
    if title_nl is not None and not title_nl:
        raise ValidationFailedError("A page requires a Dutch title.", code="content_page_title_required")
    body_nl = changes.get("body_nl")
    published = changes.get("published")
    will_publish = page.published if published is None else published
    if will_publish and not (page.body_nl if body_nl is None else body_nl).strip():
        raise ValidationFailedError(
            "A published page requires Dutch text; unpublish it or add the text.", code="content_page_body_required"
        )
    if title_nl is not None:
        page.title_nl = title_nl
    if body_nl is not None:
        page.body_nl = body_nl
    for field in _TRANSLATED_FIELDS:
        if field in changes:
            value = changes[field]
            setattr(page, field, value if value and value.strip() else None)  # a blank translation is a cleared one
    if published is not None:
        page.published = published

    await write_audit_entry(
        db,
        actor=actor,
        action="content_page_updated",
        resource_type="content_page",
        resource_id=page.key,
        request_id=request_id,
        details={"fields_changed": sorted(changes), "published": page.published},
    )
    await notify_render_cache_invalidate(db)
    await db.commit()
    await db.refresh(page)
    return ContentPageOut.model_validate(page)


async def find_published(db: AsyncSession, key: str) -> ContentPage | None:
    """The page with *key* when visitors can open it, else ``None``: unknown, unpublished, or without Dutch text."""
    if key not in DEFINITIONS_BY_KEY:
        return None
    page = (
        await db.execute(select(ContentPage).where(ContentPage.key == key, ContentPage.published.is_(True)))
    ).scalar_one_or_none()
    return page if page is not None and page.body_nl.strip() else None


async def get_published(db: AsyncSession, key: str) -> ContentPage:
    page = await find_published(db, key)
    if page is None:
        raise NotFoundError(f"Content page '{key}' is not published.", code="content_page_not_found")
    return page


async def list_published(db: AsyncSession, locale: Locale) -> list[ContentPageSummaryOut]:
    """The published pages in the order of the definitions, named in *locale* (Dutch when not translated)."""
    rows = {
        page.key: page
        for page in (await db.execute(select(ContentPage).where(ContentPage.published.is_(True)))).scalars().all()
        if page.body_nl.strip()
    }
    return [
        ContentPageSummaryOut(key=d.key, title=rows[d.key].localized(locale)[0])
        for d in CONTENT_PAGE_DEFINITIONS
        if d.key in rows
    ]


def to_public_out(page: ContentPage, locale: Locale) -> ContentPagePublicOut:
    title, body, language = page.localized(locale)
    return ContentPagePublicOut(
        key=page.key,
        title=title,
        locale=cast(Locale, language),
        html=render_markdown(body),
        updated_at=page.updated_at,
    )
