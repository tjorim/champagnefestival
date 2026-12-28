"""Public and administrative announcement endpoints."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_actor_id, require_admin
from app.db.session import get_db
from app.models import Announcement
from app.schemas import (
    AnnouncementCreate,
    AnnouncementOut,
    AnnouncementPublicOut,
    AnnouncementReorder,
    AnnouncementUpdate,
    FaqLocale,
)
from app.services import announcements_service as service
from app.services.errors import ServiceError, to_http_exception

router = APIRouter(prefix="/api/announcements", tags=["announcements"])


@router.get("/active", response_model=list[AnnouncementPublicOut])
async def list_active_announcements(
    locale: FaqLocale = Query(default="nl"), db: AsyncSession = Depends(get_db)
) -> list[dict]:
    """Published announcements inside their schedule window in display order, in `locale` (Dutch
    when that locale has no text)."""
    now = datetime.now(UTC)
    result = await db.execute(
        select(Announcement)
        .where(
            Announcement.published.is_(True),
            or_(Announcement.starts_at.is_(None), Announcement.starts_at <= now),
            or_(Announcement.ends_at.is_(None), Announcement.ends_at > now),
        )
        .order_by(Announcement.sort_order)
    )
    return [
        {
            "id": item.id,
            "text": item.localized_text(locale),
            "level": item.level,
            "link_url": item.link_url,
            "link_label": item.localized_link_label(locale),
        }
        for item in result.scalars()
    ]


@router.get("", response_model=list[AnnouncementOut], dependencies=[Depends(require_admin)])
async def list_announcements(db: AsyncSession = Depends(get_db)) -> list[AnnouncementOut]:
    return await service.list_all(db)


async def _call(operation):
    try:
        return await operation
    except ServiceError as exc:
        raise to_http_exception(exc) from exc


@router.post(
    "", response_model=AnnouncementOut, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)]
)
async def create_announcement(
    body: AnnouncementCreate, request: Request, db: AsyncSession = Depends(get_db), actor: str = Depends(get_actor_id)
) -> dict:
    return await _call(
        service.create(db, actor=actor, body=body, request_id=getattr(request.state, "request_id", None))
    )


@router.put("/{item_id}", response_model=AnnouncementOut, dependencies=[Depends(require_admin)])
async def update_announcement(
    item_id: str,
    body: AnnouncementUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> dict:
    return await _call(
        service.update(
            db, actor=actor, item_id=item_id, body=body, request_id=getattr(request.state, "request_id", None)
        )
    )


@router.post("/reorder", response_model=list[AnnouncementOut], dependencies=[Depends(require_admin)])
async def reorder_announcements(
    body: AnnouncementReorder, request: Request, db: AsyncSession = Depends(get_db), actor: str = Depends(get_actor_id)
) -> list[dict]:
    return await _call(
        service.reorder(
            db, actor=actor, ordered_ids=body.ordered_ids, request_id=getattr(request.state, "request_id", None)
        )
    )


@router.delete("/{item_id}", status_code=204, dependencies=[Depends(require_admin)])
async def delete_announcement(
    item_id: str, request: Request, db: AsyncSession = Depends(get_db), actor: str = Depends(get_actor_id)
) -> None:
    await _call(service.delete(db, actor=actor, item_id=item_id, request_id=getattr(request.state, "request_id", None)))
