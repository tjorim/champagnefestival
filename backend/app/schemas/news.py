"""Press mentions for the "In the news" page (#1805)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Self
from urllib.parse import urlsplit

from pydantic import ConfigDict, field_validator, model_validator

from app.schemas.base import RequestModel, ResponseModel
from app.schemas.types import Text200, Text300, Text2000

MAX_URL_LENGTH = 2048
_TEXT_FIELDS = ("title_nl", "title_fr", "title_en", "excerpt_nl", "excerpt_fr", "excerpt_en")
_REQUIRED_FIELDS = ("title_nl", "outlet", "published_on", "url")


def validate_press_url(value: str) -> str:
    """An absolute ``http(s)`` address with a host and no credentials; anything else is refused.

    Only the scheme decides what a visitor's browser does with the link, so ``javascript:``, ``data:``,
    ``file:``, ``mailto:`` and scheme-relative or relative addresses are all refused here, and the table
    refuses them again (``ck_news_items_url_scheme``). Whitespace and control characters are refused too:
    a browser strips some of them before it reads the scheme.
    """
    address = value.strip()
    if not address or len(address) > MAX_URL_LENGTH:
        raise ValueError(f"The address must be between 1 and {MAX_URL_LENGTH} characters.")
    if any(character.isspace() or ord(character) < 0x20 or ord(character) == 0x7F for character in address):
        raise ValueError("The address must not contain spaces or control characters.")
    try:
        parts = urlsplit(address)
        host = parts.hostname
    except ValueError as exc:  # an unbalanced "[" in the host, for example
        raise ValueError("The address is not a valid web address.") from exc
    if parts.scheme.lower() not in ("http", "https") or not host or parts.username or parts.password:
        raise ValueError("The address must be an http:// or https:// web address without a user name or password.")
    return address


def _blank_to_none(value: object) -> object:
    return value.strip() or None if isinstance(value, str) else value


def _check_url(value: object) -> object:
    return validate_press_url(value) if isinstance(value, str) else value


class NewsItemCreate(RequestModel):
    """A new press mention: the Dutch title, the outlet, the article's date and its address are required,
    the translations and the excerpt are optional (a blank one is stored as ``None``). It starts unpublished
    unless ``published`` says otherwise; the image is uploaded separately."""

    title_nl: Text300
    title_fr: Text300 | None = None
    title_en: Text300 | None = None
    outlet: Text200
    published_on: date
    url: str
    excerpt_nl: Text2000 | None = None
    excerpt_fr: Text2000 | None = None
    excerpt_en: Text2000 | None = None
    published: bool = False

    _strip = field_validator(*_TEXT_FIELDS, "outlet", mode="before")(_blank_to_none)
    _address = field_validator("url", mode="before")(_check_url)

    @field_validator("title_nl", "outlet", mode="after")
    @classmethod
    def require_text(cls, value: str | None) -> str:
        if not value:
            raise ValueError("This field is required.")
        return value


class NewsItemUpdate(RequestModel):
    """Partial update. An omitted field is left alone; an empty translation or excerpt clears it. The Dutch
    title, the outlet, the date and the address are required, so they cannot be cleared."""

    title_nl: Text300 | None = None
    title_fr: Text300 | None = None
    title_en: Text300 | None = None
    outlet: Text200 | None = None
    published_on: date | None = None
    url: str | None = None
    excerpt_nl: Text2000 | None = None
    excerpt_fr: Text2000 | None = None
    excerpt_en: Text2000 | None = None
    published: bool | None = None

    _strip = field_validator(*_TEXT_FIELDS, "outlet", mode="before")(_blank_to_none)
    _address = field_validator("url", mode="before")(_check_url)

    @model_validator(mode="after")
    def keep_required_fields(self) -> Self:
        for field in _REQUIRED_FIELDS:
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be cleared.")
        return self


class NewsItemOut(ResponseModel):
    """Admin shape: every language, published or not."""

    id: str
    title_nl: str
    title_fr: str | None
    title_en: str | None
    outlet: str
    published_on: date
    url: str
    excerpt_nl: str | None
    excerpt_fr: str | None
    excerpt_en: str | None
    image: str | None
    published: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class NewsItemPublicOut(ResponseModel):
    """Public shape: one locale's title and excerpt, already resolved (Dutch where it is not translated)."""

    id: str
    title: str
    outlet: str
    published_on: date
    url: str
    excerpt: str
    """The excerpt, or an empty string when the item has none."""
    image: str | None
