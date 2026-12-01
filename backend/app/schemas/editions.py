"""Editions of the festival: the edition itself, its lineup items and scratchpad."""

from __future__ import annotations

from datetime import date as dt_date
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Self

from pydantic import AfterValidator, ConfigDict, Field, field_validator, model_validator

from app.core.vocabularies import EditionMonth, EditionType, LineupRole, OrganizationType, SponsorTier
from app.schemas.base import RequestModel, ResponseModel
from app.schemas.types import EditionMonthOut, EditionYear, ResourceKey


class EditionSummaryOut(ResponseModel):
    id: str
    year: int
    month: EditionMonthOut
    edition_type: EditionType
    is_current: bool

    model_config = ConfigDict(from_attributes=True)


# Older forms invited administrators to enter a month name in their own language.
_MONTH_ALIASES = {
    "januari": "january",
    "janvier": "january",
    "februari": "february",
    "février": "february",
    "maart": "march",
    "mars": "march",
    "avril": "april",
    "mei": "may",
    "mai": "may",
    "juni": "june",
    "juin": "june",
    "juli": "july",
    "juillet": "july",
    "augustus": "august",
    "août": "august",
    "oktober": "october",
    "octobre": "october",
    "novembre": "november",
    "décembre": "december",
}


class EditionMonthInput(RequestModel):
    @field_validator("month", mode="before", check_fields=False)
    @classmethod
    def normalize_month(cls, value: object) -> object:
        if isinstance(value, str):
            month = value.strip().lower()
            return _MONTH_ALIASES.get(month, month)
        return value


class EditionLineupEntryIn(RequestModel):
    """One organization's part in an edition. The position is the entry's index in the list."""

    organization_id: int
    role: LineupRole = Field(
        description=(
            "The organization's part in this edition. `organizations.type` only suggests it; "
            "this value is what the site, signage and exports show."
        )
    )
    sponsor_tier: SponsorTier | None = Field(
        default=None,
        description=(
            "Sponsor level; only for the `sponsor` role. A sponsor without one is untiered. On update, "
            "leaving the field out keeps the level already stored for that sponsor; null clears it."
        ),
    )

    @model_validator(mode="after")
    def tier_only_for_sponsors(self) -> Self:
        if self.sponsor_tier is not None and self.role != "sponsor":
            raise ValueError("sponsor_tier can only be set on the sponsor role.")
        return self


def _unique_organizations(entries: list[EditionLineupEntryIn]) -> list[EditionLineupEntryIn]:
    ids = [entry.organization_id for entry in entries]
    if len(ids) != len(set(ids)):
        raise ValueError("An organization can appear in the lineup only once.")
    return entries


Lineup = Annotated[list[EditionLineupEntryIn], AfterValidator(_unique_organizations)]


class EditionLineupEntryOut(ResponseModel):
    organization_id: int
    role: LineupRole
    sponsor_tier: SponsorTier | None = Field(
        default=None, description="Sponsor level for this edition; null for other roles and untiered sponsors."
    )
    position: int = Field(description="Zero-based place in the admin-defined order.")


class EditionCreate(EditionMonthInput):
    id: ResourceKey
    year: EditionYear
    month: EditionMonth
    venue_id: str
    edition_type: EditionType = "festival"
    lineup: Lineup = Field(default_factory=list, description="The lineup entries in display order.")
    co_organizer_organization_id: int | None = None
    is_current: bool = True
    published: bool = Field(
        default=False,
        description=(
            "Opt the edition into the public archive of previous editions. It becomes visible only "
            "once it has ended and is no longer the current edition."
        ),
    )


class EditionUpdate(EditionMonthInput):
    year: EditionYear | None = None
    month: EditionMonth | None = None
    venue_id: str | None = None
    edition_type: EditionType | None = None
    lineup: Lineup | None = Field(
        default=None, description="Replaces the whole lineup (organizations, roles, tiers and order) when given."
    )
    co_organizer_organization_id: int | None = None
    is_current: bool | None = None
    published: bool | None = None

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> Self:
        for field in ("month", "edition_type", "is_current", "published"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} may be omitted but cannot be null.")
        return self


class EditionItemOut(ResponseModel):
    """Slim organization shape embedded in the public edition response.
    Archived organizations are left out of the current edition's payloads; the archive of previous
    editions keeps them, as they took part (`app.services.past_editions_service`). The contact
    person and the archive state are intentionally excluded — they are internal admin data."""

    description_nl: str | None = None
    description_fr: str | None = None
    description_en: str | None = None
    id: int
    name: str
    image: str
    website: str
    type: OrganizationType
    sponsor_tier: SponsorTier | None = Field(
        default=None, description="Sponsor level for this edition; null for non-sponsors and untiered sponsors."
    )

    model_config = ConfigDict(from_attributes=True)


class EditionScratchpadUpdate(RequestModel):
    content: str = Field(max_length=20000)


class EditionScratchpadOut(ResponseModel):
    content: str
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class EditionAttendanceStats(ResponseModel):
    edition_id: str
    year: int
    month: EditionMonthOut
    edition_type: EditionType
    start_date: dt_date | None
    events_count: int
    total_registrations: int
    total_guests: int
    total_checked_in: int
    total_paid: Decimal
    total_due: Decimal
    total_received: Decimal = Decimal(0)
    """Sum of `payment`-kind ledger entries (#1019) — gross money taken in,
    before refunds; compare with `total_refunded`."""
    total_refunded: Decimal = Decimal(0)
    """Sum of `refund`-kind ledger entries, as a positive amount."""
    total_outstanding: Decimal = Decimal(0)
    """Sum, per booking, of max(amount_due - net paid, 0) — money still owed."""
    total_refund_liability: Decimal = Decimal(0)
    """Sum, per booking, of max(net paid - amount_due, 0) — overpaid amounts
    a refund may be owed against."""
