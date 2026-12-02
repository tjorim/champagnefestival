"""The rules of ``docs/file-storage-contract.md`` for one upload volume, written once.

A feature that keeps uploaded files in a directory of its own (the news images, #1805, and the press kit
downloads, #1806) declares a ``FileVolume`` and gets the same four rules from it instead of copying them:

* **fresh name**: ``add`` stores every file under ``<uuid>-<sha256>.<ext>``, opened with ``xb``, never rewritten;
* **write before commit, delete after commit**: ``add`` writes before the commit that references the file and
  removes it again on a rollback; ``retire`` defers the deletion of a dropped file until the commit that dropped
  its last reference (both through the session hooks of ``app.services.organization_logos``);
* **the feature's advisory lock**: ``lock`` is the transaction-scoped ``pg_advisory_xact_lock`` every writer and
  ``reconcile`` take before they touch a file or a reference, which the apps backup takes together with the others;
* **no dot-entries**: ``reconcile`` only touches names that match the volume's ``name`` pattern, never
  ``.backup-snapshot/``.

What differs per feature stays with the feature: which files it accepts, how it validates them and which column
references them. The logos and the edition artwork predate this helper and keep their own copies.
"""

import re
from collections.abc import Awaitable, Callable, Collection
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.services.organization_logos import defer_delete, remove, store


class FileVolume:
    """One directory of managed uploads, its pattern of managed names and its advisory lock."""

    def __init__(self, *, lock_key: int, root_setting: str, name: re.Pattern[str]) -> None:
        self.lock_key = lock_key
        self.root_setting = root_setting
        self.name = name

    def root(self) -> Path:
        """The directory, created when missing. Read from the settings on every call, so a test can point it elsewhere."""
        root = Path(getattr(settings, self.root_setting))
        root.mkdir(parents=True, exist_ok=True)
        return root

    async def lock(self, db: AsyncSession) -> None:
        """Serialise the writers of this volume and ``reconcile`` for the rest of the transaction."""
        await db.execute(text(f"SELECT pg_advisory_xact_lock({self.lock_key})"))

    def add(self, db: AsyncSession, data: bytes, *, extension: str) -> str:
        """Store *data* under a fresh name and return the name. Removed again if the transaction rolls back."""
        return store(db, self.root(), data, extension=extension)

    async def retire(
        self, db: AsyncSession, name: str | None, *, still_referenced: Callable[[], Awaitable[bool]]
    ) -> None:
        """Delete a replaced or cleared file after the commit, unless something still references it.

        An unmanaged value (a name that does not match the pattern) is never ours to delete.
        """
        if name is None or not self.name.fullmatch(name):
            return
        await db.flush()
        if not await still_referenced():
            defer_delete(db, self.root() / name)

    async def reconcile(self, db: AsyncSession, *, referenced: Callable[[], Awaitable[Collection[str]]]) -> int:
        """Remove the crash leftovers under the same lock as every mutation; returns how many were removed.

        *referenced* returns the names the database still points at. Only names that match the pattern are
        considered, so unrelated files and the backup's ``.backup-snapshot/`` link directory stay alone.
        """
        await self.lock(db)
        kept = set(await referenced())
        count = 0
        for path in self.root().iterdir():
            if self.name.fullmatch(path.name) and path.name not in kept:
                remove(path)
                count += 1
        await db.commit()
        return count
