"""Downloads of the public press kit page (#1806, step 7 of #1670)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Integer, String, Text, UniqueConstraint, false, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.translations import resolve_text
from app.db.base import Base
from app.models.base import _utcnow


class PressKitItem(Base):
    """One downloadable press asset: a logo, edition artwork or a press text, with a title and a description.

    The Dutch title is required; French/English titles and every description are optional, and each text
    falls back to Dutch on its own. ``position`` is the manual order of the page (deferrable-unique, like the FAQ),
    changed only by the all-at-once reorder. ``published`` is the single visibility flag (Publish / Unpublish,
    ``docs/frontend-ui.md``) and cannot be true without a file.

    The file is the managed upload ``file`` (``<uuid>-<sha256>.<ext>`` in a **private** directory, see
    ``app.services.press_kit_files`` and ``docs/press-kit.md``): it has no public URL of its own. Visitors get it
    through ``GET /api/press-kit/{id}/download``, which answers only while the item is published. ``file_type``
    is the media type found by looking at the bytes, ``file_size`` their length.
    """

    __tablename__ = "press_kit_items"
    __table_args__ = (
        # Deferred so a reorder can move several rows in one transaction (same as ``faq_items``).
        UniqueConstraint("position", name="uq_press_kit_items_position", deferrable=True, initially="DEFERRED"),
        CheckConstraint("(length(trim(title_nl)) > 0) IS TRUE", name="ck_press_kit_items_title_nl"),
        # A visitor can only be offered what exists.
        CheckConstraint("(NOT published OR file IS NOT NULL) IS TRUE", name="ck_press_kit_items_published_file"),
        CheckConstraint(
            "((file IS NULL) = (file_type IS NULL) AND (file IS NULL) = (file_size IS NULL)) IS TRUE",
            name="ck_press_kit_items_file_details",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title_nl: Mapped[str] = mapped_column(String(200), nullable=False)
    title_fr: Mapped[str | None] = mapped_column(String(200), nullable=True)
    title_en: Mapped[str | None] = mapped_column(String(200), nullable=True)
    description_nl: Mapped[str | None] = mapped_column(Text, nullable=True)
    description_fr: Mapped[str | None] = mapped_column(Text, nullable=True)
    description_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    file: Mapped[str | None] = mapped_column(String(255), nullable=True)
    """The managed name of the stored file (not a URL); ``None`` until a file is uploaded."""
    file_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    """The media type found by sniffing the bytes (``image/png``, ``application/pdf``, ...), never the client's."""
    file_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    """Size of the stored file in bytes."""
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    """Whether visitors can see and download the item. Unpublishing keeps the item and its file."""
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, server_default=func.now()
    )

    def localized(self, locale: str | None) -> tuple[str, str]:
        """The ``(title, description)`` for *locale*; each falls back to Dutch, the description may be empty."""
        return (
            resolve_text({"nl": self.title_nl, "fr": self.title_fr, "en": self.title_en}, locale),
            resolve_text({"nl": self.description_nl, "fr": self.description_fr, "en": self.description_en}, locale),
        )
