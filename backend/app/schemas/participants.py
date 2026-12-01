"""The public overview of producers and sponsors across previous editions (#1804).

Derived from the lineups of the public previous editions (`app.services.past_editions_service`), never
from the organisation's own `type`: the role and sponsor level of each appearance come from the lineup
entry. Visitor-intended fields only: no contact person, contact details, archive state or per-language
text dump (the description is resolved for the requested locale, Dutch when a translation is missing).
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.core.vocabularies import SponsorTier
from app.schemas.base import ResponseModel
from app.schemas.editions import EditionType
from app.schemas.types import EditionMonthOut

ParticipantRole = Literal["producer", "sponsor"]


class ParticipantEditionOut(ResponseModel):
    """A public previous edition in which at least one producer or sponsor took part."""

    id: str
    year: int
    month: EditionMonthOut
    edition_type: EditionType


class ParticipantAppearanceOut(ResponseModel):
    """One lineup entry: the part an organisation played in one edition."""

    edition_id: str
    role: ParticipantRole
    sponsor_tier: SponsorTier | None = Field(
        default=None, description="Sponsor level in that edition; null for producers and untiered sponsors."
    )


class ParticipantOut(ResponseModel):
    id: int
    name: str
    image: str = Field(description="The accepted public logo path or URL; empty when there is none.")
    website: str = Field(description="An http(s) address; empty when there is none or it is not a web address.")
    description: str = Field(description="Resolved for the requested locale, Dutch when it is not translated.")
    appearances: list[ParticipantAppearanceOut] = Field(description="Newest edition first.")


class ParticipantsOut(ResponseModel):
    editions: list[ParticipantEditionOut] = Field(description="Newest first.")
    participants: list[ParticipantOut] = Field(description="Alphabetical by name.")
