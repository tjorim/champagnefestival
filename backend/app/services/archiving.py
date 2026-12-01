"""Archive and restore for entities kept for history but no longer offered (#1661, #1797).

``archived_at`` is the one statement of "archived": ``NULL`` is offered, a timestamp is not. Both operations
are convergent: archiving an archived row keeps its original timestamp and restoring a row that is not
archived changes nothing, so a repeat is a no-op that writes no second audit entry.
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import _utcnow
from app.services.audit_service import write_audit_entry


class Archivable(Protocol):
    archived_at: datetime | None


def archive(row: Archivable) -> bool:
    """Mark ``row`` archived now. Returns whether anything changed."""
    if row.archived_at is not None:
        return False
    row.archived_at = _utcnow()
    return True


def restore(row: Archivable) -> bool:
    """Clear ``row``'s archive mark. Returns whether anything changed."""
    if row.archived_at is None:
        return False
    row.archived_at = None
    return True


async def set_archived(
    db: AsyncSession,
    row: Archivable,
    *,
    archived: bool,
    actor: str,
    resource_type: str,
    resource_id: str,
    request_id: str | None = None,
) -> bool:
    """Archive or restore a row the caller has locked, audit it and commit. A repeat commits nothing.

    The audit action is ``<resource_type>_archived`` or ``<resource_type>_restored``. Returns whether the
    row changed; the caller refreshes it for the response.
    """
    if not (archive(row) if archived else restore(row)):
        return False
    await write_audit_entry(
        db,
        actor=actor,
        action=f"{resource_type}_{'archived' if archived else 'restored'}",
        resource_type=resource_type,
        resource_id=resource_id,
        request_id=request_id,
        details={},
    )
    await db.commit()
    await db.refresh(row)
    return True
