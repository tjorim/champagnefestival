"""The archive of previous editions as public pages (#1803, step 4 of #1670).

`EDITIONS` (`/edities`, `/en/editions`, `/fr/editions-precedentes`) lists the public past editions and
`EDITION` (`/edities/{id}` and the same under the other slugs) shows one. Which editions are public is
decided once, by `app.services.past_editions_service`: published, not current and ended. Both pages
answer 404 and drop out of the sitemap for anything else, so an unpublished edition is never listed
or rendered, and the list page itself 404s while there is nothing to show. The slugs equal the
`editions` page item in `frontend/src/config/navigation.ts`.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.vocabularies import Locale
from app.services import jsonld_service, past_editions_service, photo_albums_service
from app.services.errors import NotFoundError
from app.services.frontend_i18n_snippets import (
    FESTIVAL_NAME,
    PAST_EDITIONS_LEAD,
    PAST_EDITIONS_TITLE,
    format_date,
    format_date_range,
    past_edition_name,
    photo_count_text,
)
from app.services.public_page_registry import PageContext, PageInstance, PublicPage, RenderedPage, page_path
from app.services.public_render import render_past_edition_content, render_past_editions_list_content


def _name(edition, locale: Locale) -> str:
    return past_edition_name(edition_type=edition.edition_type, month=edition.month, year=edition.year, locale=locale)


def _venue_line(venue) -> str:
    return ", ".join(part for part in (venue.name, venue.city) if part)


async def _render_editions(ctx: PageContext) -> RenderedPage:
    editions = await past_editions_service.summaries(ctx.db, await past_editions_service.load_public_editions(ctx.db))
    if not editions:
        raise NotFoundError("There are no public previous editions.")
    return RenderedPage(
        title=f"{PAST_EDITIONS_TITLE[ctx.locale]} — {FESTIVAL_NAME}",
        description=PAST_EDITIONS_LEAD[ctx.locale],
        content=render_past_editions_list_content(
            title=PAST_EDITIONS_TITLE[ctx.locale],
            lead=PAST_EDITIONS_LEAD[ctx.locale],
            editions=[
                {
                    "name": _name(edition, ctx.locale),
                    "href": page_path(EDITION, ctx.locale, {"id": edition.id}),
                    "dates": format_date_range(edition.start_date, edition.end_date, ctx.locale),
                    "venue": _venue_line(edition.venue),
                }
                for edition in editions
            ],
        ),
        content_locale=ctx.locale,
    )


async def _list_editions(db: AsyncSession) -> list[PageInstance]:
    editions = await past_editions_service.load_public_editions(db)
    if not editions:
        return []
    return [PageInstance(lastmod=max(past_editions_service.last_modified(edition) for edition in editions))]


def _album_href(album_id: str, locale: Locale) -> str:
    from app.services.public_page_photos import ALBUM

    return page_path(ALBUM, locale, {"id": album_id})


async def _render_edition(ctx: PageContext) -> RenderedPage:
    edition = await past_editions_service.find_public_edition(ctx.db, ctx.params["id"])
    payload = await past_editions_service.detail(ctx.db, edition, locale=ctx.locale) if edition is not None else None
    if payload is None:
        raise NotFoundError("Edition not found.")
    name = _name(payload, ctx.locale)
    venue = _venue_line(payload.venue)
    dates = format_date_range(payload.start_date, payload.end_date, ctx.locale)
    image = jsonld_service.edition_share_image(payload.model_dump(), base_url=settings.public_url)
    albums = await photo_albums_service.list_public(ctx.db, ctx.locale, edition_id=payload.id)
    return RenderedPage(
        title=f"{name} — {FESTIVAL_NAME}",
        description=f"{name}: {dates}, {venue}.",
        content=render_past_edition_content(
            name=name,
            dates=dates,
            venue=venue,
            events=[
                {
                    "date": format_date(event.date, ctx.locale),
                    "start_time": event.start_time,
                    "title": event.title,
                    "description": event.description,
                }
                for event in payload.events
            ],
            producers=[producer.name for producer in payload.producers],
            sponsors=[{"name": sponsor.name, "tier": sponsor.sponsor_tier} for sponsor in payload.sponsors],
            locale=ctx.locale,
            # Linked here, defined in `public_page_photos`, which itself links back to this page.
            albums=[
                {
                    "title": album.title,
                    "href": _album_href(album.id, ctx.locale),
                    "count": photo_count_text(album.photo_count, ctx.locale),
                }
                for album in albums
            ],
        ),
        content_locale=ctx.locale,
        image=image,
    )


async def _list_edition_instances(db: AsyncSession) -> list[PageInstance]:
    return [
        PageInstance(params={"id": edition.id}, lastmod=past_editions_service.last_modified(edition))
        for edition in await past_editions_service.load_public_editions(db)
    ]


EDITIONS = PublicPage(
    key="editions",
    slugs={"nl": "edities", "en": "editions", "fr": "editions-precedentes"},
    render=_render_editions,
    list_instances=_list_editions,
    changefreq="yearly",
    priority=0.6,
)

EDITION = PublicPage(
    key="edition",
    slugs={"nl": "edities/{id}", "en": "editions/{id}", "fr": "editions-precedentes/{id}"},
    render=_render_edition,
    list_instances=_list_edition_instances,
    changefreq="yearly",
    priority=0.5,
)
