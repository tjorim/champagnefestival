"""Press kit downloads for the public press kit page (#1806)."""

from __future__ import annotations

from datetime import datetime
from typing import Self

from pydantic import ConfigDict, Field, field_validator, model_validator

from app.schemas.base import RequestModel, ResponseModel
from app.schemas.types import Text200, Text2000

_TEXT_FIELDS = ("title_nl", "title_fr", "title_en", "description_nl", "description_fr", "description_en")


def _blank_to_none(value: object) -> object:
    return value.strip() or None if isinstance(value, str) else value


class PressKitItemCreate(RequestModel):
    """A new download: the Dutch title is required, the translations and the descriptions are optional (a blank
    one is stored as ``None``). It is always created as an unpublished draft: it has no file yet (upload it with
    ``POST /api/press-kit/{id}/file``) and an item can only be published once it has one."""

    title_nl: Text200
    title_fr: Text200 | None = None
    title_en: Text200 | None = None
    description_nl: Text2000 | None = None
    description_fr: Text2000 | None = None
    description_en: Text2000 | None = None

    _strip = field_validator(*_TEXT_FIELDS, mode="before")(_blank_to_none)

    @field_validator("title_nl", mode="after")
    @classmethod
    def require_title(cls, value: str | None) -> str:
        if not value:
            raise ValueError("This field is required.")
        return value


class PressKitItemUpdate(RequestModel):
    """Partial update. An omitted field is left alone; an empty translation or description clears it. The Dutch
    title is required, so it cannot be cleared. ``published`` publishes or unpublishes; publishing needs a file."""

    title_nl: Text200 | None = None
    title_fr: Text200 | None = None
    title_en: Text200 | None = None
    description_nl: Text2000 | None = None
    description_fr: Text2000 | None = None
    description_en: Text2000 | None = None
    published: bool | None = None

    _strip = field_validator(*_TEXT_FIELDS, mode="before")(_blank_to_none)

    @model_validator(mode="after")
    def keep_the_dutch_title(self) -> Self:
        if "title_nl" in self.model_fields_set and self.title_nl is None:
            raise ValueError("title_nl cannot be cleared.")
        return self


class PressKitReorder(RequestModel):
    """The complete, ordered list of every download's ID: the only way to change the order, all at once so a
    reorder cannot be partial or race another admin's (the same contract as the FAQ)."""

    ordered_ids: list[str] = Field(min_length=1)


class PressKitItemOut(ResponseModel):
    """Admin shape: every language, published or not, with the file's details (never its storage name)."""

    id: str
    title_nl: str
    title_fr: str | None
    title_en: str | None
    description_nl: str | None
    description_fr: str | None
    description_en: str | None
    file_type: str | None
    """Media type of the uploaded file; ``None`` until one is uploaded."""
    file_size: int | None
    """Size of the uploaded file in bytes."""
    position: int
    published: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PressKitItemPublicOut(ResponseModel):
    """Public shape: one locale's title and description, already resolved (Dutch where not translated)."""

    id: str
    title: str
    description: str
    """The description, or an empty string when the item has none."""
    file_type: str
    file_size: int
    download_url: str
    """Where the file is downloaded; it answers 404 as soon as the item is unpublished."""
