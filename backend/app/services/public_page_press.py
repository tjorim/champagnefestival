"""The press kit as a public page (#1806, step 7 of #1670).

`PRESS_KIT` (`/pers`, `/en/press`, `/fr/presse`) shows the managed introduction text (the content page `press`,
edited and published like History, ``app.services.content_page_defs``), the published downloads in their order with
file type and size, and a link to the contact section. The page answers 404 and drops out of the sitemap while it
has neither a published introduction nor a published download, so an empty page is never rendered, listed or linked.
The slugs are those of the `press` content page definition and equal the `pressPageItem` in
`frontend/src/config/navigation.ts`.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.services import content_pages_service, press_kit_files, press_kit_service
from app.services.content_page_defs import PRESS
from app.services.errors import NotFoundError
from app.services.frontend_i18n_snippets import (
    FESTIVAL_NAME,
    PRESS_CONTACT,
    PRESS_FILE_TYPE_LABEL,
    PRESS_LEAD,
    PRESS_TITLE,
    format_file_size,
)
from app.services.policy_markdown import render_markdown
from app.services.public_page_content import plain_description
from app.services.public_page_registry import (
    LOCALE_PREFIX,
    PageContext,
    PageInstance,
    PublicPage,
    RenderedPage,
)
from app.services.public_render import render_press_content


async def _render_press(ctx: PageContext) -> RenderedPage:
    intro = await content_pages_service.find_published(ctx.db, PRESS.key)
    items = await press_kit_service.list_published(ctx.db, ctx.locale)
    if intro is None and not items:
        raise NotFoundError("There is nothing in the press kit to show.", code="press_kit_page_not_found")
    intro_html = description = ""
    if intro is not None:
        _title, body, language = intro.localized(ctx.locale)
        description = plain_description(render_markdown(body))
        # A language without a translation reads Dutch: mark the text, the rest of the page is in the visitor's language.
        lang = "" if language == ctx.locale else f' lang="{language}"'
        intro_html = f"<div{lang}>{render_markdown(body)}</div>"
    downloads = [
        {
            "title": item.title,
            "description": item.description,
            "href": item.download_url,
            "type": PRESS_FILE_TYPE_LABEL[press_kit_files.BY_MEDIA_TYPE[item.file_type].group][ctx.locale],
            "size": format_file_size(item.file_size, ctx.locale),
        }
        for item in items
    ]
    return RenderedPage(
        title=f"{PRESS_TITLE[ctx.locale]} — {FESTIVAL_NAME}",
        description=description or PRESS_LEAD[ctx.locale],
        content=render_press_content(
            title=PRESS_TITLE[ctx.locale],
            lead=PRESS_LEAD[ctx.locale],
            intro_html=intro_html,
            downloads=downloads,
            contact_label=PRESS_CONTACT[ctx.locale],
            contact_href=f"{LOCALE_PREFIX[ctx.locale] or '/'}#contact",
        ),
        content_locale=ctx.locale,
    )


async def _list_press(db: AsyncSession) -> list[PageInstance]:
    intro = await content_pages_service.find_published(db, PRESS.key)
    downloaded = await press_kit_service.last_modified(db)
    days = [day for day in (downloaded, intro.updated_at.date() if intro else None) if day is not None]
    return [PageInstance(lastmod=max(days))] if days else []


PRESS_KIT = PublicPage(
    key="press",
    slugs=PRESS.slugs,
    render=_render_press,
    list_instances=_list_press,
    changefreq="monthly",
    priority=0.5,
)
