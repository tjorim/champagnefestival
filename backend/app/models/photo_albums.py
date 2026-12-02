"""Photo albums of the public gallery (#1807, step 7 of #1670)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.translations import resolve_text
from app.db.base import Base
from app.models.base import _utcnow


class PhotoAlbum(Base):
    """A set of photos of one edition, shown on ``/fotos`` while it is published.

    The Dutch title is required; French/English titles and every description are optional and each text falls
    back to Dutch on its own. ``published`` is the single visibility flag (Publish / Unpublish,
    ``docs/frontend-ui.md``); the album is public only when its edition is published too and it has a photo
    (``app.services.photo_albums_service``). The first photo (lowest ``position``) is the cover.
    """

    __tablename__ = "photo_albums"
    __table_args__ = (CheckConstraint("(length(trim(title_nl)) > 0) IS TRUE", name="ck_photo_albums_title_nl"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    edition_id: Mapped[str] = mapped_column(
        String(100), ForeignKey("editions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title_nl: Mapped[str] = mapped_column(String(200), nullable=False)
    title_fr: Mapped[str | None] = mapped_column(String(200), nullable=True)
    title_en: Mapped[str | None] = mapped_column(String(200), nullable=True)
    description_nl: Mapped[str | None] = mapped_column(Text, nullable=True)
    description_fr: Mapped[str | None] = mapped_column(Text, nullable=True)
    description_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    """Whether visitors can see the album and its photos. Unpublishing keeps the album and its files."""
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, server_default=func.now()
    )

    photos: Mapped[list[AlbumPhoto]] = relationship(
        back_populates="album",
        cascade="all, delete-orphan",
        order_by="AlbumPhoto.position",
        lazy="selectin",
    )

    def localized(self, locale: str | None) -> tuple[str, str]:
        """The ``(title, description)`` for *locale*; each falls back to Dutch, the description may be empty."""
        return (
            resolve_text({"nl": self.title_nl, "fr": self.title_fr, "en": self.title_en}, locale),
            resolve_text({"nl": self.description_nl, "fr": self.description_fr, "en": self.description_en}, locale),
        )


class AlbumPhoto(Base):
    """One photo of an album: its texts, its place and its resized files (``renditions``).

    The original upload is never kept (``docs/photo-albums.md``): the server resizes it to a few widths, strips
    its metadata and stores only those. ``width``/``height`` are the dimensions of the largest rendition (what a
    layout needs to reserve space), ``size_bytes`` the sum of all renditions (what counts against the edition's
    budget) and ``source_sha256`` the digest of the uploaded bytes: a second upload of the same bytes to the same
    album is the same photo, which is what makes an upload safe to retry.
    """

    __tablename__ = "album_photos"
    __table_args__ = (
        # Deferred so a reorder can move several rows in one transaction (same as ``faq_items``).
        UniqueConstraint(
            "album_id", "position", name="uq_album_photos_position", deferrable=True, initially="DEFERRED"
        ),
        UniqueConstraint("album_id", "source_sha256", name="uq_album_photos_source"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    album_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("photo_albums.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    alt_nl: Mapped[str | None] = mapped_column(String(300), nullable=True)
    alt_fr: Mapped[str | None] = mapped_column(String(300), nullable=True)
    alt_en: Mapped[str | None] = mapped_column(String(300), nullable=True)
    caption_nl: Mapped[str | None] = mapped_column(String(500), nullable=True)
    caption_fr: Mapped[str | None] = mapped_column(String(500), nullable=True)
    caption_en: Mapped[str | None] = mapped_column(String(500), nullable=True)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    source_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, server_default=func.now())

    album: Mapped[PhotoAlbum] = relationship(back_populates="photos")
    renditions: Mapped[list[PhotoRendition]] = relationship(
        back_populates="photo",
        cascade="all, delete-orphan",
        order_by="PhotoRendition.width",
        lazy="selectin",
    )

    def localized(self, locale: str | None) -> tuple[str, str]:
        """The ``(alt text, caption)`` for *locale*; each falls back to Dutch and may be empty."""
        return (
            resolve_text({"nl": self.alt_nl, "fr": self.alt_fr, "en": self.alt_en}, locale),
            resolve_text({"nl": self.caption_nl, "fr": self.caption_fr, "en": self.caption_en}, locale),
        )


class PhotoRendition(Base):
    """One resized file of a photo: a width, its real height, the managed file name and its size."""

    __tablename__ = "album_photo_renditions"
    __table_args__ = (UniqueConstraint("file", name="uq_album_photo_renditions_file"),)

    photo_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("album_photos.id", ondelete="CASCADE"), primary_key=True
    )
    width: Mapped[int] = mapped_column(Integer, primary_key=True)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    file: Mapped[str] = mapped_column(String(255), nullable=False)
    """The managed name ``<uuid>-<sha256>.webp`` in the private volume; never a URL."""
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)

    photo: Mapped[AlbumPhoto] = relationship(back_populates="renditions")
