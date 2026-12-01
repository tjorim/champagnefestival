"""The producers and participants overview as a public page (#1804, step 4 of #1670).

`PARTICIPANTS` (`/producenten`, `/en/producers`, `/fr/producteurs`) lists the producers and sponsors
of the public previous editions, each with the editions and roles it appeared in and a link to those
edition pages. What counts is decided once, in `app.services.participants_service` (itself built on
`past_editions_service`); the page answers 404 and drops out of the sitemap while there is nothing to
show. The slugs equal the `participantsPageItem` in `frontend/src/config/navigation.ts`.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.vocabularies import Locale
from app.schemas.participants import ParticipantAppearanceOut
from app.services import participants_service
from app.services.errors import NotFoundError
from app.services.frontend_i18n_snippets import (
    FESTIVAL_NAME,
    PARTICIPANT_ROLE_LABEL,
    PARTICIPANTS_LEAD,
    PARTICIPANTS_TITLE,
    past_edition_name,
)
from app.services.public_page_editions import EDITION
from app.services.public_page_registry import PageContext, PageInstance, PublicPage, RenderedPage, page_path
from app.services.public_render import render_participants_content


def _role(appearance: ParticipantAppearanceOut, locale: Locale) -> str:
    return PARTICIPANT_ROLE_LABEL[appearance.sponsor_tier or appearance.role][locale]


async def _render_participants(ctx: PageContext) -> RenderedPage:
    overview = await participants_service.load(ctx.db, locale=ctx.locale)
    if not overview.participants:
        raise NotFoundError("There are no producers or sponsors to show.")
    editions = {edition.id: edition for edition in overview.editions}
    return RenderedPage(
        title=f"{PARTICIPANTS_TITLE[ctx.locale]} — {FESTIVAL_NAME}",
        description=PARTICIPANTS_LEAD[ctx.locale],
        content=render_participants_content(
            title=PARTICIPANTS_TITLE[ctx.locale],
            lead=PARTICIPANTS_LEAD[ctx.locale],
            participants=[
                {
                    "name": participant.name,
                    "description": participant.description,
                    "website": participant.website,
                    "appearances": [
                        {
                            "name": past_edition_name(
                                edition_type=editions[a.edition_id].edition_type,
                                month=editions[a.edition_id].month,
                                year=editions[a.edition_id].year,
                                locale=ctx.locale,
                            ),
                            "href": page_path(EDITION, ctx.locale, {"id": a.edition_id}),
                            "role": _role(a, ctx.locale),
                        }
                        for a in participant.appearances
                    ],
                }
                for participant in overview.participants
            ],
        ),
        content_locale=ctx.locale,
    )


async def _list_participants(db: AsyncSession) -> list[PageInstance]:
    overview, lastmod = await participants_service.load_with_last_modified(db)
    return [PageInstance(lastmod=lastmod)] if overview.participants else []


PARTICIPANTS = PublicPage(
    key="participants",
    slugs={"nl": "producenten", "en": "producers", "fr": "producteurs"},
    render=_render_participants,
    list_instances=_list_participants,
    changefreq="yearly",
    priority=0.5,
)
