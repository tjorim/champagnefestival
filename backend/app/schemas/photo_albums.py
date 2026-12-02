"""Photo albums and their photos (#1807)."""

from __future__ import annotations

from datetime import datetime
from typing import Self

from pydantic import ConfigDict, Field, field_validator, model_validator

from app.schemas.base import RequestModel, ResponseModel
from app.schemas.editions import EditionType
from app.schemas.types import EditionMonthOut, ResourceKey, Text200, Text300, Text500, Text2000

_ALBUM_TEXT_FIELDS = ("title_nl", "title_fr", "title_en", "description_nl", "description_fr", "description_en")
_PHOTO_TEXT_FIELDS = ("alt_nl", "alt_fr", "alt_en", "caption_nl", "caption_fr", "caption_en")


def _blank_to_none(value: object) -> object:
    return value.strip() or None if isinstance(value, str) else value


class PhotoAlbumCreate(RequestModel):
    """A new album of an edition: the Dutch title is required, the translations and the descriptions are optional
    (a blank one is stored as ``None``). It is always created as an unpublished draft without photos."""

    edition_id: ResourceKey
    title_nl: Text200
    title_fr: Text200 | None = None
    title_en: Text200 | None = None
    description_nl: Text2000 | None = None
    description_fr: Text2000 | None = None
    description_en: Text2000 | None = None

    _strip = field_validator(*_ALBUM_TEXT_FIELDS, mode="before")(_blank_to_none)

    @field_validator("title_nl", mode="after")
    @classmethod
    def require_title(cls, value: str | None) -> str:
        if not value:
            raise ValueError("This field is required.")
        return value


class PhotoAlbumUpdate(RequestModel):
    """Partial update. An omitted field is left alone; an empty translation or description clears it. The Dutch
    title is required, so it cannot be cleared. ``published`` publishes or unpublishes; publishing needs a photo.
    The edition of an album does not change."""

    title_nl: Text200 | None = None
    title_fr: Text200 | None = None
    title_en: Text200 | None = None
    description_nl: Text2000 | None = None
    description_fr: Text2000 | None = None
    description_en: Text2000 | None = None
    published: bool | None = None

    _strip = field_validator(*_ALBUM_TEXT_FIELDS, mode="before")(_blank_to_none)

    @model_validator(mode="after")
    def keep_the_dutch_title(self) -> Self:
        if "title_nl" in self.model_fields_set and self.title_nl is None:
            raise ValueError("title_nl cannot be cleared.")
        return self


class AlbumPhotoUpdate(RequestModel):
    """Partial update of a photo's texts. An omitted field is left alone; an empty one clears it."""

    alt_nl: Text300 | None = None
    alt_fr: Text300 | None = None
    alt_en: Text300 | None = None
    caption_nl: Text500 | None = None
    caption_fr: Text500 | None = None
    caption_en: Text500 | None = None

    _strip = field_validator(*_PHOTO_TEXT_FIELDS, mode="before")(_blank_to_none)


class AlbumPhotoReorder(RequestModel):
    """The complete, ordered list of an album's photo IDs: the only way to change the order, all at once so a
    reorder cannot be partial or race another admin's (the same contract as the FAQ)."""

    ordered_ids: list[str] = Field(min_length=1)


class AlbumPhotoOut(ResponseModel):
    """Admin shape of a photo: every language, with the size it counts against the budget and where its smallest
    rendition is read (admin-only route, so an unpublished album's photos can be checked)."""

    id: str
    album_id: str
    position: int
    alt_nl: str | None
    alt_fr: str | None
    alt_en: str | None
    caption_nl: str | None
    caption_fr: str | None
    caption_en: str | None
    width: int
    height: int
    size_bytes: int
    thumbnail_url: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PhotoAlbumOut(ResponseModel):
    """Admin shape of an album: every language, published or not."""

    id: str
    edition_id: str
    title_nl: str
    title_fr: str | None
    title_en: str | None
    description_nl: str | None
    description_fr: str | None
    description_en: str | None
    published: bool
    edition_published: bool
    """Whether the edition is published: an album of an unpublished edition is not public, whatever its own flag."""
    photo_count: int
    size_bytes: int
    created_at: datetime
    updated_at: datetime


class PhotoAlbumDetailOut(PhotoAlbumOut):
    """An album with its photos in display order."""

    photos: list[AlbumPhotoOut]


class PhotoEditionUsageOut(ResponseModel):
    edition_id: str
    used_bytes: int


class PhotoStorageOut(ResponseModel):
    """What the albums may use: the largest upload per photo and the budget per edition, with what each edition
    has used so far."""

    max_photo_bytes: int
    edition_budget_bytes: int
    editions: list[PhotoEditionUsageOut]


class PhotoRenditionPublicOut(ResponseModel):
    width: int
    height: int
    url: str


class PhotoPublicOut(ResponseModel):
    """A published photo for one locale (alt text and caption already resolved, empty when there is none)."""

    id: str
    alt: str
    caption: str
    width: int
    height: int
    renditions: list[PhotoRenditionPublicOut]
    """Narrowest first; the last one is the largest."""


class PhotoAlbumPublicOut(ResponseModel):
    """A public album for one locale, as a row of the gallery list."""

    id: str
    title: str
    description: str
    edition_id: str
    edition_year: int
    edition_month: EditionMonthOut
    edition_type: EditionType
    edition_archived: bool
    """Whether the edition has a page of its own in the archive of previous editions (the album links to it)."""
    photo_count: int
    cover: PhotoPublicOut
    updated_at: datetime


class PhotoAlbumPublicDetailOut(PhotoAlbumPublicOut):
    """A public album with all its photos in display order."""

    photos: list[PhotoPublicOut]
