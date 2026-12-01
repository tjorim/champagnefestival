"""The public archive of previous editions (#1803): visitor-intended fields only.

Deliberately separate from `EditionPublicOut`: an archived edition carries no registration, product,
capacity, order-question or member/volunteer information and no per-language text dump. Every text is
resolved for the requested locale (Dutch when a translation is missing).
"""

from __future__ import annotations

from datetime import date as dt_date

from pydantic import Field

from app.schemas.base import ResponseModel
from app.schemas.editions import EditionItemOut, EditionType
from app.schemas.types import EditionMonthOut


class PastEditionVenueOut(ResponseModel):
    """Where the edition took place: the venue's public name and address, nothing else."""

    name: str
    address: str
    city: str
    country: str


class PastEventOut(ResponseModel):
    """One programme item of a past edition. No booking, capacity or price information."""

    id: str
    date: dt_date
    start_time: str
    end_time: str | None
    title: str
    description: str


class PastEditionSummaryOut(ResponseModel):
    """A row of the archive list."""

    id: str
    year: int
    month: EditionMonthOut
    edition_type: EditionType
    start_date: dt_date
    end_date: dt_date
    venue: PastEditionVenueOut
    flyer_image: str | None = Field(default=None, description="Uploaded flyer path, or null for none.")
    hero_image: str | None = Field(default=None, description="Uploaded hero photo path, or null for none.")


class PastEditionOut(PastEditionSummaryOut):
    """The archive detail of one finished, published edition."""

    share_image: str | None = Field(default=None, description="Uploaded 1200x630 sharing image path, or null for none.")
    dates: list[dt_date]
    events: list[PastEventOut]
    producers: list[EditionItemOut]
    sponsors: list[EditionItemOut] = Field(description="Ordered by sponsor tier (main first), then lineup order.")
    co_organizer: EditionItemOut | None = None
