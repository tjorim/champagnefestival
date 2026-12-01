"""Producers and sponsors across the public previous editions (#1804, step 4 of #1670).

The read model behind `GET /api/editions/participants` and the `/producenten` pages. It is derived
from the lineups of the editions that `app.services.past_editions_service` calls public (the one rule:
published, not current, ended), so an organisation appears only when it took part in one of them:

* the **role** and **sponsor level** of an appearance are the lineup entry's, never `organizations.type`;
* only producers and sponsors are listed (vendors and the co-organiser are not shown on the edition
  pages either, so they are not here);
* an organisation **archived** after an edition keeps its place, as it does on the edition pages: it took
  part, and past editions keep their names and logos. Archiving only stops new use;
* the **logo** is `organizations.image`, the accepted public logo. A proposed logo waits in
  `organization_changes` and never reaches this module;
* the website is returned only when it is an http(s) address, and nothing about the contact person,
  contact details or the archive state leaves this module.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.translations import resolve_text
from app.models import Organization
from app.schemas.participants import (
    ParticipantAppearanceOut,
    ParticipantEditionOut,
    ParticipantOut,
    ParticipantsOut,
)
from app.services import past_editions_service

LISTED_ROLES = ("producer", "sponsor")


def web_address(website: str) -> str:
    """The website when it is an http(s) address, else ``""`` (an organiser may have typed anything)."""
    value = website.strip()
    return value if value.lower().startswith(("http://", "https://")) else ""


async def load(db: AsyncSession, *, locale: str | None = None) -> ParticipantsOut:
    """Every producer and sponsor of the public previous editions, with the editions they took part in."""
    return (await load_with_last_modified(db, locale=locale))[0]


async def load_with_last_modified(
    db: AsyncSession, *, locale: str | None = None
) -> tuple[ParticipantsOut, date | None]:
    """`load` plus when the listed editions or organisations last changed (the sitemap's `lastmod`)."""
    editions = await past_editions_service.load_public_editions(db)  # newest first
    entries = [(edition, entry) for edition in editions for entry in edition.lineup if entry.role in LISTED_ROLES]
    organization_ids = {entry.organization_id for _, entry in entries}
    organizations: dict[int, Organization] = {}
    if organization_ids:
        rows = await db.scalars(select(Organization).where(Organization.id.in_(organization_ids)))
        organizations = {organization.id: organization for organization in rows.all()}

    appearances: dict[int, list[ParticipantAppearanceOut]] = {}
    listed_editions: set[str] = set()
    for edition, entry in entries:
        if entry.organization_id not in organizations:
            continue
        listed_editions.add(edition.id)
        appearances.setdefault(entry.organization_id, []).append(
            ParticipantAppearanceOut.model_validate(
                {
                    "edition_id": edition.id,
                    "role": entry.role,
                    "sponsor_tier": entry.sponsor_tier if entry.role == "sponsor" else None,
                }
            )
        )

    participants = [
        ParticipantOut(
            id=organization.id,
            name=organization.name,
            image=organization.image,
            website=web_address(organization.website),
            description=resolve_text(
                {
                    "nl": organization.description_nl,
                    "fr": organization.description_fr,
                    "en": organization.description_en,
                },
                locale,
            ),
            appearances=appearances[organization.id],
        )
        for organization in organizations.values()
        if organization.id in appearances
    ]
    participants.sort(key=lambda participant: (participant.name.casefold(), participant.id))
    listed = [edition for edition in editions if edition.id in listed_editions]
    changed = [past_editions_service.last_modified(edition) for edition in listed]
    changed += [
        organization.updated_at.date() for organization in organizations.values() if organization.id in appearances
    ]
    overview = ParticipantsOut(
        editions=[
            ParticipantEditionOut.model_validate(
                {"id": edition.id, "year": edition.year, "month": edition.month, "edition_type": edition.edition_type}
            )
            for edition in listed
        ],
        participants=participants,
    )
    return overview, max(changed, default=None)
