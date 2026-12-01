"""The public archive of previous editions (#1803, step 4 of #1670).

One rule says which editions are public, and every reader goes through it (the REST endpoints in
`app.routers.editions` and the server-rendered pages in `app.services.public_page_defs`):

* the edition is **published** (an admin opted it in; existing editions migrated unpublished),
* it is **not the current edition** (the current one has the landing page), and
* it has **ended**: its last programme date is before today. An edition without a programme never ends,
  so it is never public.

The programme is the edition's published events that are not volunteers-only (staff shifts are not for
visitors). Nothing from registrations, orders, tables, people or payments is read here, so the retention
rules of `docs/decisions/934-data-retention-and-erasure.md` never apply to what leaves this module: the
output holds dates, the venue, artwork, programme titles and the organisations of the lineup.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Edition, Event, Venue
from app.schemas import EditionItemOut
from app.schemas.past_editions import PastEditionOut, PastEditionSummaryOut, PastEditionVenueOut, PastEventOut
from app.services import editions_service

logger = logging.getLogger(__name__)


def programme(edition: Edition) -> list[Event]:
    """The events visitors may see: published and not volunteers-only (the events load date-ordered)."""
    return [event for event in edition.events if event.published and not event.volunteers_only]


def is_public(edition: Edition, *, today: date | None = None) -> bool:
    """Published, not current and ended: the one rule of the archive."""
    if not edition.published or edition.is_current:
        return False
    events = programme(edition)
    if not events:
        return False
    return events[-1].date < (today or datetime.now(UTC).date())


def last_modified(edition: Edition) -> date:
    """When the edition or one of its events last changed (what the sitemap's `lastmod` says)."""
    return max(edition.updated_at, *(event.updated_at for event in edition.events)).date()


def end_date(edition: Edition) -> date:
    return programme(edition)[-1].date


async def load_public_editions(db: AsyncSession) -> list[Edition]:
    """Every public past edition, newest first."""
    stmt = (
        select(Edition)
        .options(selectinload(Edition.events))
        .where(Edition.published.is_(True), Edition.is_current.is_(False))
    )
    today = datetime.now(UTC).date()
    editions = [edition for edition in (await db.scalars(stmt)).all() if is_public(edition, today=today)]
    return sorted(editions, key=lambda edition: (end_date(edition), edition.year, edition.id), reverse=True)


async def find_public_edition(db: AsyncSession, edition_id: str) -> Edition | None:
    """The edition when it is public, else ``None``: unknown, unpublished, current and unfinished all look alike."""
    edition = (
        await db.scalars(select(Edition).options(selectinload(Edition.events)).where(Edition.id == edition_id))
    ).first()
    return edition if edition is not None and is_public(edition) else None


async def _venues(db: AsyncSession, editions: Sequence[Edition]) -> dict[str, PastEditionVenueOut]:
    ids = {edition.venue_id for edition in editions}
    if not ids:
        return {}
    venues = (await db.scalars(select(Venue).where(Venue.id.in_(ids)))).all()
    return {
        venue.id: PastEditionVenueOut(name=venue.name, address=venue.address, city=venue.city, country=venue.country)
        for venue in venues
    }


def _summary(edition: Edition, venue: PastEditionVenueOut) -> dict:
    events = programme(edition)
    return {
        "id": edition.id,
        "year": edition.year,
        "month": edition.month,
        "edition_type": edition.edition_type,
        "start_date": events[0].date,
        "end_date": events[-1].date,
        "venue": venue,
        "flyer_image": edition.flyer_image,
        "hero_image": edition.hero_image,
    }


async def summaries(db: AsyncSession, editions: Sequence[Edition]) -> list[PastEditionSummaryOut]:
    venues = await _venues(db, editions)
    result = []
    for edition in editions:
        if edition.venue_id not in venues:
            logger.warning("Skipping archived edition: venue is missing. edition_id=%s", edition.id)
            continue
        result.append(PastEditionSummaryOut.model_validate(_summary(edition, venues[edition.venue_id])))
    return result


async def detail(db: AsyncSession, edition: Edition, *, locale: str | None = None) -> PastEditionOut | None:
    """The archive page of one public edition, or ``None`` when its venue no longer exists."""
    venues = await _venues(db, [edition])
    venue = venues.get(edition.venue_id)
    if venue is None:
        logger.warning("Skipping archived edition: venue is missing. edition_id=%s", edition.id)
        return None
    # An organisation archived after the edition keeps its place there: past editions keep their names and logos.
    organization_ids = {*edition.lineup_organization_ids}
    if edition.co_organizer_organization_id:
        organization_ids.add(edition.co_organizer_organization_id)
    organizations = await editions_service.load_organizations_by_ids(db, organization_ids, include_archived=True)
    producers, sponsors, _vendors = editions_service.resolve_organizations(edition, organizations)
    co_organizer: EditionItemOut | None = (
        organizations.get(edition.co_organizer_organization_id) if edition.co_organizer_organization_id else None
    )
    events = programme(edition)
    return PastEditionOut.model_validate(
        {
            **_summary(edition, venue),
            "share_image": edition.share_image,
            "dates": list(dict.fromkeys(event.date for event in events)),
            "events": [
                PastEventOut(
                    id=event.id,
                    date=event.date,
                    start_time=event.start_time.isoformat(timespec="minutes"),
                    end_time=event.end_time.isoformat(timespec="minutes") if event.end_time is not None else None,
                    title=event.localized_title(locale),
                    description=event.localized_description(locale),
                )
                for event in events
            ],
            "producers": producers,
            "sponsors": sponsors,
            "co_organizer": co_organizer,
        }
    )
