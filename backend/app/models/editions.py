"""Editions and the organizations taking part in them."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.vocabularies import EditionMonth, EditionType, LineupRole, SponsorTier
from app.db.base import Base
from app.models.base import _utcnow
from app.models.vocabulary import vocabulary_check

if TYPE_CHECKING:
    from app.models.events import Event


class Edition(Base):
    """A festival edition or related standalone event container."""

    __tablename__ = "editions"
    __table_args__ = (
        Index(
            "uq_editions_current_type",
            "edition_type",
            unique=True,
            postgresql_where=text("is_current = true"),
            sqlite_where=text("is_current = true"),
        ),
        vocabulary_check("ck_editions_month", "lower(trim(month))", EditionMonth),
        vocabulary_check("ck_editions_edition_type", "edition_type", EditionType),
    )

    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    """Slug-style identifier, e.g. '2026-march'."""

    year: Mapped[int] = mapped_column(Integer)
    month: Mapped[str] = mapped_column(String(20))

    venue_id: Mapped[str] = mapped_column(String(64), ForeignKey("venues.id", ondelete="RESTRICT"), nullable=False)
    edition_type: Mapped[str] = mapped_column(String(20), default="festival")
    lineup: Mapped[list[EditionOrganization]] = relationship(
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="EditionOrganization.position",
    )
    """The edition's lineup: one entry per organization taking part, each stating its part
    (`role`, and for sponsors the `sponsor_tier`) in this edition, in the admin-defined order
    (kept: sponsors appear on the public site in this order within their tier, #1226). The
    entry is the single statement of that part: `organizations.type` only suggests the role
    when an organization is added (#1654). Read and written as a list of entries; see
    `app.services.editions_service`."""

    @property
    def lineup_organization_ids(self) -> list[int]:
        return [entry.organization_id for entry in self.lineup]

    co_organizer_organization_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True
    )
    """The organization co-organizing this edition with the vzw, if any.

    Deliberately separate from `organizations`: co-organizing is a different
    relationship from being in the lineup, and it applies to editions (such as a
    bourse) that carry no lineup at all. The vzw remains the organizer either way.
    """

    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    """Whether this is the *current* edition of its `edition_type` (#1798; named `active` before
    migration 023). At most one edition per `edition_type` may be current at a time — enforced by the
    `uq_editions_current_type` partial unique index (created as `uq_editions_active_type` in migration
    009, renamed by 023) and, on the normal single-request path, by
    `app.services.editions_service.supersede_current_editions` transactionally ending the previous
    current edition of the same type. See #832. Not archived: an edition that is no longer current is
    already history."""

    published: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    """Whether an organiser has opted this edition into the public archive of previous editions
    (#1803, migration 024). Public only together with the other two rules, checked in
    `app.services.past_editions_service`: the edition has ended and is not the current edition.
    A current or still-running edition can be published in advance; it stays private until then.
    Existing editions migrated unpublished."""

    flyer_image: Mapped[str | None] = mapped_column(String(255), nullable=True)
    hero_image: Mapped[str | None] = mapped_column(String(255), nullable=True)
    share_image: Mapped[str | None] = mapped_column(String(255), nullable=True)
    """Optional admin-uploaded artwork (#1224): the flyer shown on the maintenance
    page, the wide hero photo and the 1200x630 sharing image (`og:image`, JSON-LD).
    Each holds a managed `/uploads/editions/<uuid>-<sha256>.jpg` path written only
    by `app.services.edition_artwork`; `None` falls back to the static site images."""

    scratchpad: Mapped[str] = mapped_column(Text, default="")
    """A free-text, deliberately unstructured planning notepad for this edition
    — reminders, ideas, anything an admin wants written down. Admin-only,
    never exposed through the public edition endpoints (``EditionPublicOut``
    excludes it) or the admin `EditionOut` list/detail shape; read/written
    only through the dedicated ``GET``/``PUT /api/editions/{id}/scratchpad``
    endpoints, so scratchpad edits don't force a refetch of the much heavier
    full edition payload."""

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    events: Mapped[list[Event]] = relationship(
        back_populates="edition",
        cascade="all, delete-orphan",
        order_by="Event.date, Event.start_time, Event.created_at",
    )


class EditionOrganization(Base):
    """One organization in an edition's lineup (see `Edition.lineup`)."""

    __tablename__ = "edition_organizations"
    __table_args__ = (
        vocabulary_check("ck_edition_organizations_sponsor_tier", "sponsor_tier", SponsorTier),
        vocabulary_check("ck_edition_organizations_role", "role", LineupRole),
    )

    edition_id: Mapped[str] = mapped_column(
        String(100), ForeignKey("editions.id", ondelete="CASCADE"), primary_key=True
    )
    organization_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    position: Mapped[int] = mapped_column(Integer, default=0)
    role: Mapped[str] = mapped_column(String(20))
    """The organization's part in this edition: ``producer``, ``sponsor`` or ``vendor``."""
    sponsor_tier: Mapped[str | None] = mapped_column(String(20), nullable=True)
    """Sponsor level; meaningful only for the ``sponsor`` role."""
