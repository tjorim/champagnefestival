"""The press mentions page as a public page (#1805, step 6 of #1670).

`NEWS` (`/in-de-pers`, `/en/in-the-news`, `/fr/dans-la-presse`) lists the published press mentions, newest
article first and grouped by year, each linking to the article on the publisher's own site. The page answers
404 and drops out of the sitemap while nothing is published, so an empty page is never rendered, listed or
linked. The slugs equal the `newsPageItem` in `frontend/src/config/navigation.ts`.
"""

from __future__ import annotations

from itertools import groupby

from sqlalchemy.ext.asyncio import AsyncSession

from app.services import news_service
from app.services.errors import NotFoundError
from app.services.frontend_i18n_snippets import FESTIVAL_NAME, NEWS_LEAD, NEWS_TITLE, format_date
from app.services.public_page_registry import PageContext, PageInstance, PublicPage, RenderedPage
from app.services.public_render import render_news_content


async def _render_news(ctx: PageContext) -> RenderedPage:
    items = await news_service.list_published(ctx.db, ctx.locale)
    if not items:
        raise NotFoundError("There are no press mentions to show.", code="news_page_not_found")
    years = [
        {
            "year": year,
            "items": [
                {
                    "title": item.title,
                    "url": item.url,
                    "outlet": item.outlet,
                    "date": format_date(item.published_on, ctx.locale),
                    "excerpt": item.excerpt,
                }
                for item in group
            ],
        }
        for year, group in ((year, list(group)) for year, group in groupby(items, key=lambda i: i.published_on.year))
    ]
    return RenderedPage(
        title=f"{NEWS_TITLE[ctx.locale]} — {FESTIVAL_NAME}",
        description=NEWS_LEAD[ctx.locale],
        content=render_news_content(title=NEWS_TITLE[ctx.locale], lead=NEWS_LEAD[ctx.locale], years=years),
        content_locale=ctx.locale,
    )


async def _list_news(db: AsyncSession) -> list[PageInstance]:
    lastmod = await news_service.last_modified(db)
    return [PageInstance(lastmod=lastmod)] if lastmod is not None else []


NEWS = PublicPage(
    key="news",
    slugs={"nl": "in-de-pers", "en": "in-the-news", "fr": "dans-la-presse"},
    render=_render_news,
    list_instances=_list_news,
    changefreq="monthly",
    priority=0.5,
)
