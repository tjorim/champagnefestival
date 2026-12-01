"""Managed text pages: History and Practical information (#1802)."""

from __future__ import annotations

import re
from datetime import datetime

from pydantic import ConfigDict, field_validator

from app.core.vocabularies import Locale
from app.schemas.base import RequestModel, ResponseModel
from app.schemas.types import MarkdownSource, Text200


class ContentPageUpdate(RequestModel):
    """Partial update of a page. An omitted field is left alone; an empty French or English title or body
    clears that translation. The Dutch title cannot be cleared, the Dutch body may be empty while the page is
    unpublished (a draft) but not while it is published."""

    title_nl: Text200 | None = None
    title_fr: Text200 | None = None
    title_en: Text200 | None = None
    body_nl: MarkdownSource | None = None
    body_fr: MarkdownSource | None = None
    body_en: MarkdownSource | None = None
    published: bool | None = None

    @field_validator("title_nl", "title_fr", "title_en", mode="before")
    @classmethod
    def strip_title(cls, value: str | None) -> str | None:
        return value.strip() if isinstance(value, str) else value

    @field_validator("body_nl", "body_fr", "body_en", mode="before")
    @classmethod
    def tidy_body(cls, value: str | None) -> str | None:
        """Drop blank lines before and whitespace after the text, but keep the first line's indentation: in
        Markdown, four leading spaces make a code block."""
        return re.sub(r"^(?:[ \t]*\r?\n)+", "", value).rstrip() if isinstance(value, str) else value


class ContentPageOut(ResponseModel):
    """Admin shape: every language, published or not."""

    key: str
    title_nl: str
    title_fr: str | None
    title_en: str | None
    body_nl: str
    body_fr: str | None
    body_en: str | None
    published: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ContentPageSummaryOut(ResponseModel):
    """Public: a published page, named in the requested locale. The navigation lists these."""

    key: str
    title: str


class ContentPagePublicOut(ResponseModel):
    """Public: a published page rendered for one locale."""

    key: str
    title: str
    locale: Locale
    """The language `title` and `html` are written in: the requested one, or Dutch when that locale has no
    translation of both."""
    html: str
    """Sanitised HTML from the same renderer the privacy policy uses (no raw HTML, no images)."""
    updated_at: datetime
