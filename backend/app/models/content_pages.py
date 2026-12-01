"""Managed text pages (#1802, step 5 of #1670)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, String, Text, false, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.base import _utcnow


class ContentPage(Base):
    """A page of Markdown text that changes rarely (History, Practical information).

    ``key`` is the stable name of the page; the page's translated URL slugs belong to the key and
    live in code (``app.services.content_page_defs``), not in a column, so an admin cannot break a
    link that the navigation, the sitemap and search engines already know. Like other translated
    content the Dutch title is required and French/English are optional translations; a language is
    shown only when its title *and* body have text, otherwise visitors read the Dutch page. The body
    is Markdown rendered by ``app.services.policy_markdown.render_markdown`` (sanitised, no images).

    Not a versioned legal document: there is no draft/publish history, one row is edited in place and
    ``published`` is the single visibility flag (Publish / Unpublish, see ``docs/frontend-ui.md``).
    """

    __tablename__ = "content_pages"
    __table_args__ = (
        CheckConstraint("(length(trim(title_nl)) > 0) IS TRUE", name="ck_content_pages_title_nl"),
        # A page that visitors can open always has text to show.
        CheckConstraint("(NOT published OR length(trim(body_nl)) > 0) IS TRUE", name="ck_content_pages_published_body"),
    )

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    title_nl: Mapped[str] = mapped_column(String(200), nullable=False)
    title_fr: Mapped[str | None] = mapped_column(String(200), nullable=True)
    title_en: Mapped[str | None] = mapped_column(String(200), nullable=True)
    body_nl: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    body_fr: Mapped[str | None] = mapped_column(Text, nullable=True)
    body_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    """Whether visitors can open the page (Publish / Unpublish). Unpublishing keeps the text."""
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, server_default=func.now()
    )

    def localized(self, locale: str | None) -> tuple[str, str, str]:
        """``(title, body, language)`` for *locale*: a language needs both a title and a body, else Dutch."""
        translations = {
            "fr": (self.title_fr, self.body_fr),
            "en": (self.title_en, self.body_en),
        }
        title, body = translations.get(locale or "", (None, None))
        if title and title.strip() and body and body.strip():
            return title, body, str(locale)
        return self.title_nl, self.body_nl, "nl"
