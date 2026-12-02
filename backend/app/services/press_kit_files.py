"""The files of the press kit downloads (#1806, step 7 of #1670).

Unlike the logos, the artwork and the news images, a press kit file is **private**: it lives in
``settings.press_kit_root`` (``uploads/private/press-kit``), which no web server maps to a URL, and the API serves
it only while its item is published (``app.routers.press_kit``). Moving a file between a public and a private
directory when an item is published would put a file operation inside every publish, so visibility is instead the
one ``published`` flag, checked on every request.

The storage rules are those of ``docs/file-storage-contract.md``, written once in
``app.services.file_volumes.FileVolume``: a fresh name ``<uuid>-<sha256>.<ext>`` per file, written before the commit
that references it and deleted after the commit that drops its last reference, every change under the advisory lock
``LOCK_KEY`` (1806), no dot-entries. Run ``python -m app.services.press_kit_files`` after a crash to remove
unreferenced files; it takes the same lock as every writer.

What a visitor can download is an allow-list of kinds, found by looking at the **bytes** (magic numbers), never at the
client's ``Content-Type`` or the file's name, which an uploader controls:

* images: PNG, JPEG and WebP, decoded far enough to know they are images (and not too many pixels), but kept
  exactly as uploaded: a journalist wants the original logo, not a re-encoded copy;
* PDF: starts with ``%PDF-``;
* ZIP: has the local-file-header signature and a readable central directory. It is only ever served, never opened.

Anything else is refused: SVG and HTML (they can run script), executables, Office documents. At most ``LIMIT`` bytes.
"""

import asyncio
import re
import zipfile
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from fastapi import UploadFile
from PIL import Image, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PressKitItem
from app.services.errors import ServiceError
from app.services.file_volumes import FileVolume

LOCK_KEY = 1806
LIMIT = 25 * 1024 * 1024
MAX_PIXELS = 100_000_000
EXTENSIONS = ("png", "jpg", "webp", "pdf", "zip")
NAME = re.compile(rf"[a-f0-9]{{32}}-[a-f0-9]{{64}}\.({'|'.join(EXTENSIONS)})\Z")

_CODES = {
    400: "press_kit_file_invalid",
    413: "press_kit_file_too_large",
    415: "press_kit_file_unsupported_type",
}


@dataclass(frozen=True)
class FileKind:
    """An accepted kind of file: the stored extension, the media type served and the group shown to visitors."""

    extension: str
    media_type: str
    group: str  # "image", "pdf" or "zip"


PNG = FileKind("png", "image/png", "image")
JPEG = FileKind("jpg", "image/jpeg", "image")
WEBP = FileKind("webp", "image/webp", "image")
PDF = FileKind("pdf", "application/pdf", "pdf")
ZIP = FileKind("zip", "application/zip", "zip")
KINDS: tuple[FileKind, ...] = (PNG, JPEG, WEBP, PDF, ZIP)
BY_EXTENSION = {kind.extension: kind for kind in KINDS}
BY_MEDIA_TYPE = {kind.media_type: kind for kind in KINDS}

_VOLUME = FileVolume(lock_key=LOCK_KEY, root_setting="press_kit_root", name=NAME)


def root() -> Path:
    return _VOLUME.root()


async def lock(db: AsyncSession) -> None:
    """Serialise writers of press kit files and ``reconcile`` for the rest of the transaction."""
    await _VOLUME.lock(db)


def _reject(message: str, status_code: int) -> ServiceError:
    return ServiceError(message, status_code=status_code, code=_CODES[status_code])


def sniff(data: bytes) -> FileKind | None:
    """The kind of *data* by its first bytes, or ``None`` when it is not an allowed kind."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return PNG
    if data.startswith(b"\xff\xd8\xff"):
        return JPEG
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return WEBP
    if data.startswith(b"%PDF-"):
        return PDF
    if data.startswith(b"PK\x03\x04"):
        return ZIP
    return None


def _check_image(data: bytes, kind: FileKind) -> None:
    """Decode far enough to know the bytes are the image their signature claims, within a sane size."""
    format_name = {"png": "PNG", "jpg": "JPEG", "webp": "WEBP"}[kind.extension]
    try:
        with Image.open(BytesIO(data), formats=[format_name]) as image:
            if image.width * image.height > MAX_PIXELS:
                raise _reject("The image has too many pixels (at most 100 megapixels).", 413)
            image.verify()
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise _reject("The file is not a valid image.", 400) from exc


def _check_zip(data: bytes) -> None:
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            if not archive.namelist():
                raise _reject("The ZIP file is empty.", 400)
    except zipfile.BadZipFile as exc:
        raise _reject("The file is not a valid ZIP file.", 400) from exc


def validate(data: bytes) -> FileKind:
    """The kind of *data* when it is allowed. 413 for too large, 415 for an unknown kind, 400 for a damaged file."""
    if len(data) > LIMIT:
        raise _reject(f"The file must be at most {LIMIT // (1024 * 1024)} MiB.", 413)
    if not data:
        raise _reject("The file is empty.", 400)
    kind = sniff(data)
    if kind is None:
        raise _reject("Upload a PNG, JPEG or WebP image, a PDF or a ZIP file.", 415)
    if kind.group == "image":
        _check_image(data, kind)
    elif kind is ZIP:
        _check_zip(data)
    return kind


async def read_upload(file: UploadFile) -> tuple[bytes, FileKind]:
    """Read and validate an upload. The client's media type and file name are not consulted."""
    data = await file.read(LIMIT + 1)
    return data, await asyncio.to_thread(validate, data)


def add(db: AsyncSession, data: bytes, kind: FileKind) -> str:
    """Store *data* and return its managed name. Removed again if the transaction rolls back."""
    return _VOLUME.add(db, data, extension=kind.extension)


async def retire(db: AsyncSession, name: str | None) -> None:
    """Delete a replaced or dropped file after commit, unless another item still references it."""

    async def still_referenced() -> bool:
        return await db.scalar(select(PressKitItem.id).where(PressKitItem.file == name).limit(1)) is not None

    await _VOLUME.retire(db, name, still_referenced=still_referenced)


def path_of(name: str | None) -> Path | None:
    """The path of a stored file, or ``None`` when the name is not managed or the file is missing.

    The name comes from the database, never from a request, and must match ``NAME`` and be a plain file in
    the volume, so it cannot point anywhere else.
    """
    if name is None or not NAME.fullmatch(name):
        return None
    directory = root().resolve()
    path = next((entry for entry in directory.iterdir() if entry.name == name), None)
    if path is None or path.is_symlink() or not path.is_file():
        return None
    return path


def sha256_of(name: str) -> str:
    """The content hash that is part of a managed name (the download's ``ETag``)."""
    return name.split("-", 1)[1].split(".", 1)[0]


async def reconcile(db: AsyncSession) -> int:
    """Remove crash leftovers under the same lock as every press kit file mutation."""

    async def referenced() -> set[str]:
        return {name for name in (await db.scalars(select(PressKitItem.file))).all() if name}

    return await _VOLUME.reconcile(db, referenced=referenced)


async def main() -> None:
    from app.db.session import async_session_factory

    async with async_session_factory() as db:
        print(f"Removed {await reconcile(db)} unreferenced press kit files.")


if __name__ == "__main__":
    asyncio.run(main())
