"""The managed text pages as public pages (#1802, step 5 of #1670).

One `PublicPage` per standalone page definition in `app.services.content_page_defs` (History at `/geschiedenis`,
`/en/history`, `/fr/histoire`; Practical information at `/praktisch`, `/en/practical-information`,
`/fr/pratique`). A page answers 404 and drops out of the sitemap until an admin publishes it, so an
unpublished draft is never rendered, listed or linked. The slugs equal the page items in
`frontend/src/config/navigation.ts`.
"""

from __future__ import annotations

import html as html_module
import re
from typing import cast

import nh3
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.vocabularies import Locale
from app.services import content_pages_service
from app.services.content_page_defs import CONTENT_PAGE_DEFINITIONS, ContentPageDefinition
from app.services.frontend_i18n_snippets import FESTIVAL_NAME
from app.services.policy_markdown import render_markdown
from app.services.public_page_registry import PageContext, PageInstance, PublicPage, RenderedPage
from app.services.public_render import render_content_page_content

_DESCRIPTION_LENGTH = 160


def plain_description(html_body: str) -> str:
    """The start of the sanitised page as plain text, for the meta description (`<=160` characters)."""
    text = html_module.unescape(nh3.clean(html_body, tags=set()))
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= _DESCRIPTION_LENGTH:
        return text
    return text[: _DESCRIPTION_LENGTH - 1].rsplit(" ", 1)[0].rstrip(",;:.") + "…"


def _renderer(definition: ContentPageDefinition):
    async def render(ctx: PageContext) -> RenderedPage:
        page = await content_pages_service.get_published(ctx.db, definition.key)
        title, body, language = page.localized(ctx.locale)
        html_body = render_markdown(body)
        return RenderedPage(
            title=f"{title} — {FESTIVAL_NAME}",
            description=plain_description(html_body) or title,
            content=render_content_page_content(title=title, html_body=html_body),
            content_locale=cast(Locale, language),
        )

    return render


def _lister(definition: ContentPageDefinition):
    async def list_instances(db: AsyncSession) -> list[PageInstance]:
        page = await content_pages_service.find_published(db, definition.key)
        return [] if page is None else [PageInstance(lastmod=page.updated_at.date())]

    return list_instances


def _public_page(definition: ContentPageDefinition) -> PublicPage:
    return PublicPage(
        key=f"content-{definition.key}",
        slugs=definition.slugs,
        render=_renderer(definition),
        list_instances=_lister(definition),
        changefreq="yearly",
        priority=0.6,
    )


CONTENT_PAGES: tuple[PublicPage, ...] = tuple(
    _public_page(definition) for definition in CONTENT_PAGE_DEFINITIONS if definition.standalone
)
