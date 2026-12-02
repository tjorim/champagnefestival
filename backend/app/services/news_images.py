"""Optional images of press mentions (#1805, step 6 of #1670).

A third public directory beside the logos and the edition artwork, kept under the rules of
``docs/file-storage-contract.md``:

* every file has a fresh name, ``<uuid>-<sha256>.jpg``, opened with ``xb`` and never rewritten;
* a file is written before the commit that references it (``add``) and removed again if the
  transaction rolls back; an obsolete file is deleted only after the commit that dropped its last
  reference (``retire``);
* every transaction that writes a file or adds or drops a reference to one holds the transaction-scoped
  advisory lock ``LOCK_KEY`` (1805) first, which the apps backup takes together with the other locks;
* names never start with a dot, and the reconciler only touches names that match ``NAME``.

The validation and the metadata-free re-encoding are those of the edition artwork
(``app.services.edition_artwork.decode`` and ``clean_jpeg``); only the shape rules differ: a mention's image
is a thumbnail of the article or the outlet's logo, so any reasonable shape is kept (cropped by the page),
scaled down to fit ``MAX_SIZE``. Run ``python -m app.services.news_images`` after a crash to remove
unreferenced files; it takes the same lock as every writer.
"""

import asyncio
from pathlib import Path

from fastapi import UploadFile
from PIL import Image
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import NewsItem
from app.services import edition_artwork
from app.services.errors import ServiceError
from app.services.organization_logos import defer_delete, remove, store

LOCK_KEY = 1805
PREFIX = "/uploads/news/"
NAME = edition_artwork.NAME
LIMIT = edition_artwork.LIMIT
MAX_SIZE = (1200, 1200)
MIN_SIZE = (240, 120)
MIN_RATIO = 0.5
MAX_RATIO = 3.0

_CODES = {
    400: "news_image_invalid",
    413: "news_image_too_large",
    415: "news_image_unsupported_type",
    422: "news_image_shape",
}


def public_root() -> Path:
    root = Path(settings.news_image_public_root)
    root.mkdir(parents=True, exist_ok=True)
    return root


async def lock(db: AsyncSession) -> None:
    """Serialise writers of news images and ``reconcile`` for the rest of the transaction."""
    await db.execute(text(f"SELECT pg_advisory_xact_lock({LOCK_KEY})"))


def encode(data: bytes, content_type: str | None) -> bytes:
    """Validate *data* and return a clean, metadata-free JPEG that fits ``MAX_SIZE``."""
    try:
        image = edition_artwork.decode(data, content_type)
        width, height = image.size
        if width < MIN_SIZE[0] or height < MIN_SIZE[1] or not MIN_RATIO <= width / height <= MAX_RATIO:
            raise ServiceError(
                f"The image must be at least {MIN_SIZE[0]} x {MIN_SIZE[1]} pixels, at most three times as wide "
                "as it is tall and at most twice as tall as it is wide.",
                status_code=422,
            )
        image.thumbnail(MAX_SIZE, Image.Resampling.LANCZOS)
        return edition_artwork.clean_jpeg(image)
    except ServiceError as exc:
        raise ServiceError(exc.message, status_code=exc.status_code, code=_CODES.get(exc.status_code)) from exc


async def read_upload(file: UploadFile) -> bytes:
    data = await file.read(LIMIT + 1)
    return await asyncio.to_thread(encode, data, file.content_type)


def is_managed(url: str | None) -> bool:
    return url is not None and url.startswith(PREFIX) and bool(NAME.fullmatch(url[len(PREFIX) :]))


def add(db: AsyncSession, data: bytes) -> str:
    """Store *data* and return its public path. Removed again if the transaction rolls back."""
    return PREFIX + store(db, public_root(), data, extension="jpg")


async def retire(db: AsyncSession, url: str | None) -> None:
    """Delete a replaced or cleared file after commit, unless another item still references it."""
    if url is None or not is_managed(url):  # an unmanaged value is never ours to delete
        return
    await db.flush()
    if await db.scalar(select(NewsItem.id).where(NewsItem.image == url).limit(1)) is None:
        defer_delete(db, public_root() / url[len(PREFIX) :])


async def reconcile(db: AsyncSession) -> int:
    """Remove crash leftovers under the same lock as every news image mutation."""
    await lock(db)
    referenced = {url[len(PREFIX) :] for url in (await db.scalars(select(NewsItem.image))).all() if url}
    count = 0
    for path in public_root().iterdir():
        if NAME.fullmatch(path.name) and path.name not in referenced:
            remove(path)
            count += 1
    await db.commit()
    return count


async def main() -> None:
    from app.db.session import async_session_factory

    async with async_session_factory() as db:
        print(f"Removed {await reconcile(db)} unreferenced news images.")


if __name__ == "__main__":
    asyncio.run(main())
