"""The files of the photo albums (#1807, step 7 of #1670).

A photo is uploaded once and stored as a few **resized renditions** only (WebP at ``WIDTHS``, never larger than the
source): the original is discarded after processing, so the server never keeps more than the site shows, and every
rendition is built from the decoded pixels alone, so the source's EXIF (GPS position in particular), XMP, comments
and embedded colour profile are not carried over. A profile is applied to the pixels first, so a wide-gamut photo
keeps its colours in sRGB.

Like the press kit files, the renditions are **private**: they live in ``settings.photo_album_root``
(``uploads/private/photo-albums``), which no web server maps to a URL, and the API serves one only while its album is
public (``app.routers.photo_album_files``). Visibility is therefore the one ``published`` flag, checked on every
request, and no file moves when an album is published or unpublished.

The storage rules are those of ``docs/file-storage-contract.md``, written once in
``app.services.file_volumes.FileVolume``: a fresh name ``<uuid>-<sha256>.webp`` per file, written before the commit
that references it and deleted after the commit that drops its last reference, every change under the advisory lock
``LOCK_KEY`` (1807), no dot-entries. Run ``python -m app.services.album_photo_files`` after a crash to remove
unreferenced files; it takes the same lock as every writer.

What may be uploaded is decided by the **bytes** (PNG, JPEG or WebP signature, decoded far enough to be a real, still
image of a sane size), never by the client's ``Content-Type`` or the file name, at most
``settings.photo_album_max_photo_bytes`` per photo. Stable errors: ``photo_unsupported_type`` (415),
``photo_too_large`` (413), ``photo_invalid`` (400).
"""

import asyncio
import hashlib
import re
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from fastapi import UploadFile
from PIL import Image, ImageCms, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import PhotoRendition
from app.services.errors import ServiceError
from app.services.file_volumes import FileVolume

LOCK_KEY = 1807
WIDTHS = (480, 960, 1920)
"""The rendition widths in pixels: a grid thumbnail, the album page and a full-screen view. A photo narrower than
a width is not upscaled; its own width is its largest rendition."""
QUALITY = 80
MAX_PIXELS = 50_000_000
NAME = re.compile(r"[a-f0-9]{32}-[a-f0-9]{64}\.webp\Z")
MEDIA_TYPE = "image/webp"

_CODES = {
    400: "photo_invalid",
    413: "photo_too_large",
    415: "photo_unsupported_type",
}
_FORMATS = {"png": "PNG", "jpeg": "JPEG", "webp": "WEBP"}

_VOLUME = FileVolume(lock_key=LOCK_KEY, root_setting="photo_album_root", name=NAME)


@dataclass(frozen=True)
class Rendition:
    width: int
    height: int
    data: bytes


@dataclass(frozen=True)
class ProcessedPhoto:
    """An upload after validation and resizing: the renditions (narrowest first) and the digest of the source."""

    renditions: tuple[Rendition, ...]
    source_sha256: str

    @property
    def width(self) -> int:
        return self.renditions[-1].width

    @property
    def height(self) -> int:
        return self.renditions[-1].height

    @property
    def size_bytes(self) -> int:
        return sum(len(rendition.data) for rendition in self.renditions)


def root() -> Path:
    return _VOLUME.root()


async def lock(db: AsyncSession) -> None:
    """Serialise writers of album photos and ``reconcile`` for the rest of the transaction."""
    await _VOLUME.lock(db)


def _reject(message: str, status_code: int) -> ServiceError:
    return ServiceError(message, status_code=status_code, code=_CODES[status_code])


def sniff(data: bytes) -> str | None:
    """The image format of *data* by its first bytes (``png``, ``jpeg`` or ``webp``), or ``None``."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def rendition_widths(source_width: int) -> list[int]:
    """The widths to store for a photo *source_width* pixels wide: every ``WIDTHS`` entry clearly below it (so two
    renditions are never nearly the same size) plus the largest one the source can give, capped at ``WIDTHS[-1]``."""
    widths = {width for width in WIDTHS if width < source_width * 0.8}
    widths.add(min(source_width, WIDTHS[-1]))
    return sorted(widths)


def _to_srgb(image: Image.Image) -> Image.Image:
    """Apply an embedded colour profile to the pixels (the profile itself is dropped), so wide-gamut photos keep
    their colours. A missing, unreadable or unusable profile leaves the pixels as they are."""
    profile = image.info.get("icc_profile")
    if not profile:
        return image
    try:
        source = ImageCms.ImageCmsProfile(BytesIO(profile))
        target = ImageCms.createProfile("sRGB")
        converted = ImageCms.profileToProfile(image, source, target, outputMode="RGB")
    except ImageCms.PyCMSError, OSError, ValueError:
        return image
    return converted if isinstance(converted, Image.Image) else image


def _decode(data: bytes, kind: str) -> Image.Image:
    """The upright RGB pixels of *data*; a transparent image is flattened onto white."""
    try:
        with Image.open(BytesIO(data), formats=[_FORMATS[kind]]) as image:
            if image.width * image.height > MAX_PIXELS:
                raise _reject("The photo has too many pixels (at most 50 megapixels).", 413)
            if getattr(image, "n_frames", 1) != 1:
                raise _reject("Use a still photo, not an animation.", 400)
            if kind == "jpeg":
                # Decode a JPEG at reduced scale when the largest rendition is much smaller than the source.
                image.draft("RGB", (WIDTHS[-1] * 2, WIDTHS[-1] * 2))
            image.load()
            upright = ImageOps.exif_transpose(image)
            if upright.mode in ("RGBA", "LA", "P"):
                upright = upright.convert("RGBA")
                background = Image.new("RGBA", upright.size, (255, 255, 255, 255))
                background.alpha_composite(upright)
                upright = background
            return _to_srgb(upright.convert("RGB") if upright.mode != "RGB" else upright)
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise _reject("The file is not a valid PNG, JPEG or WebP photo.", 400) from exc


def _clean_webp(image: Image.Image) -> bytes:
    """Encode *image* as WebP from a fresh image: nothing of the source (EXIF, XMP, comments, profile) is passed on."""
    clean = Image.new("RGB", image.size)
    clean.paste(image)
    output = BytesIO()
    clean.save(output, format="WEBP", quality=QUALITY, method=4)
    return output.getvalue()


def process(data: bytes, *, max_bytes: int | None = None) -> ProcessedPhoto:
    """Validate an upload and build its renditions. Raises ``ServiceError`` with a stable code for a file over
    *max_bytes* (413), of another kind than PNG, JPEG or WebP (415), or damaged, animated or empty (400)."""
    limit = settings.photo_album_max_photo_bytes if max_bytes is None else max_bytes
    if len(data) > limit:
        raise _reject(f"The photo must be at most {limit // (1024 * 1024)} MiB.", 413)
    if not data:
        raise _reject("The file is empty.", 400)
    kind = sniff(data)
    if kind is None:
        raise _reject("Upload a PNG, JPEG or WebP photo.", 415)
    image = _decode(data, kind)
    width, height = image.size
    renditions = []
    for target in rendition_widths(width):
        resized = (
            image
            if target == width
            else image.resize((target, max(1, round(height * target / width))), Image.Resampling.LANCZOS)
        )
        renditions.append(Rendition(width=resized.width, height=resized.height, data=_clean_webp(resized)))
    return ProcessedPhoto(renditions=tuple(renditions), source_sha256=hashlib.sha256(data).hexdigest())


async def read_upload(file: UploadFile) -> ProcessedPhoto:
    """Read, validate and resize an upload. The client's media type and file name are not consulted."""
    limit = settings.photo_album_max_photo_bytes
    data = await file.read(limit + 1)
    return await asyncio.to_thread(process, data, max_bytes=limit)


def add(db: AsyncSession, data: bytes) -> str:
    """Store one rendition and return its managed name. Removed again if the transaction rolls back."""
    return _VOLUME.add(db, data, extension="webp")


async def retire(db: AsyncSession, name: str | None) -> None:
    """Delete a dropped file after commit, unless a rendition still references it."""

    async def still_referenced() -> bool:
        return await db.scalar(select(PhotoRendition.photo_id).where(PhotoRendition.file == name).limit(1)) is not None

    await _VOLUME.retire(db, name, still_referenced=still_referenced)


def path_of(name: str | None) -> Path | None:
    """The path of a stored file, or ``None`` when the name is not managed or the file is missing.

    The name comes from the database, never from a request, and must match ``NAME`` and be a plain file in the
    volume, so it cannot point anywhere else.
    """
    if name is None or not NAME.fullmatch(name):
        return None
    directory = root().resolve()
    path = next((entry for entry in directory.iterdir() if entry.name == name), None)
    if path is None or path.is_symlink() or not path.is_file():
        return None
    return path


def sha256_of(name: str) -> str:
    """The content hash that is part of a managed name (the ``ETag`` of the file)."""
    return name.split("-", 1)[1].split(".", 1)[0]


async def reconcile(db: AsyncSession) -> int:
    """Remove crash leftovers under the same lock as every album photo mutation."""

    async def referenced() -> set[str]:
        return set((await db.scalars(select(PhotoRendition.file))).all())

    return await _VOLUME.reconcile(db, referenced=referenced)


async def main() -> None:
    from app.db.session import async_session_factory

    async with async_session_factory() as db:
        print(f"Removed {await reconcile(db)} unreferenced album photo files.")


if __name__ == "__main__":
    asyncio.run(main())
