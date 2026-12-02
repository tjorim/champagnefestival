"""Press mentions for the public "In the news" page (#1805, step 6 of #1670)."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, Index, String, Text, false, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.translations import resolve_text
from app.db.base import Base
from app.models.base import _utcnow


class NewsItem(Base):
    """One press mention: a link to an article somewhere else, not an article of our own.

    The Dutch title is required and French/English are optional translations; the excerpt is
    optional and translated the same way. Each text falls back to Dutch on its own, because a
    quotation is useful in the language it exists in even when the title was not translated.
    ``outlet`` (the newspaper or site) and ``url`` are the same in every language. ``url`` is an
    absolute ``http(s)`` address; the request schema validates it and a check constraint keeps any
    other scheme out of the table as well. ``published_on`` is the date of the article, not of the
    entry; ``published`` is the single visibility flag (Publish / Unpublish, ``docs/frontend-ui.md``).

    ``image`` is an optional managed upload (``/uploads/news/<name>.jpg``, ``app.services.news_images``,
    advisory lock 1805, ``docs/file-storage-contract.md``).
    """

    __tablename__ = "news_items"
    __table_args__ = (
        CheckConstraint("(length(trim(title_nl)) > 0) IS TRUE", name="ck_news_items_title_nl"),
        CheckConstraint("(length(trim(outlet)) > 0) IS TRUE", name="ck_news_items_outlet"),
        # Defence in depth: the schema validates the address, the table refuses `javascript:` or `data:`.
        CheckConstraint(
            "(substr(lower(url), 1, 7) = 'http://' OR substr(lower(url), 1, 8) = 'https://') IS TRUE",
            name="ck_news_items_url_scheme",
        ),
        Index("ix_news_items_published_on", "published_on"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title_nl: Mapped[str] = mapped_column(String(300), nullable=False)
    title_fr: Mapped[str | None] = mapped_column(String(300), nullable=True)
    title_en: Mapped[str | None] = mapped_column(String(300), nullable=True)
    outlet: Mapped[str] = mapped_column(String(200), nullable=False)
    published_on: Mapped[date] = mapped_column(Date, nullable=False)
    """The date of the article; the page lists items newest first and groups them by its year."""
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    excerpt_nl: Mapped[str | None] = mapped_column(Text, nullable=True)
    excerpt_fr: Mapped[str | None] = mapped_column(Text, nullable=True)
    excerpt_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    image: Mapped[str | None] = mapped_column(String(255), nullable=True)
    published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    """Whether visitors see the item (Publish / Unpublish). Unpublishing keeps the item."""
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, server_default=func.now()
    )

    def localized(self, locale: str | None) -> tuple[str, str]:
        """The ``(title, excerpt)`` for *locale*; each falls back to Dutch, the excerpt may be empty."""
        return (
            resolve_text({"nl": self.title_nl, "fr": self.title_fr, "en": self.title_en}, locale),
            resolve_text({"nl": self.excerpt_nl, "fr": self.excerpt_fr, "en": self.excerpt_en}, locale),
        )
