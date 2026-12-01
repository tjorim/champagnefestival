"""Edition management endpoints.

Business logic — the create/update transition, payload building, and shared
lookup/validation helpers — lives in ``app.services.editions_service`` and is
shared with ``app.mcp.admin.editions``; see that module's docstring for why
editions use ``HTTPException`` directly rather than the ``ServiceError``
convention other services follow.
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, UploadFile, status
from sqlalchemy import Numeric, func, select, type_coerce
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_actor_id, require_admin
from app.core.translations import Language
from app.db.session import get_db
from app.models import Event, PaymentTransaction, Registration
from app.schemas import (
    EditionAttendanceStats,
    EditionCreate,
    EditionOut,
    EditionPlanOut,
    EditionPublicOut,
    EditionScratchpadOut,
    EditionScratchpadUpdate,
    EditionStandsOut,
    EditionType,
    EditionUpdate,
)
from app.schemas.participants import ParticipantsOut
from app.schemas.past_editions import PastEditionOut, PastEditionSummaryOut
from app.services import edition_artwork, editions_service, participants_service, past_editions_service, stands_service
from app.services.errors import ServiceError, to_http_exception

router = APIRouter(prefix="/api/editions", tags=["editions"])
logger = logging.getLogger(__name__)


@router.get("/active", response_model=EditionPublicOut)
async def get_active_edition(
    db: AsyncSession = Depends(get_db),
    edition_type: EditionType | None = Query(default=None),
    locale: Language | None = Query(default=None),
) -> EditionOut | EditionPublicOut:
    """Return the current edition that is on now or next upcoming, optionally filtered by type.

    The URL keeps the name `active` (a stable public path); the editions it returns are the
    ones with `is_current` set.

    `locale` resolves each event's `title`/`description` for that language, falling
    back to Dutch; every stored language is returned too.

    Only the edition's published events are considered: an unpublished (draft/cancelled)
    event neither keeps an otherwise-finished edition classified as upcoming, nor
    appears in the response. Unauthenticated — products are the visitor-safe
    shape (see `EditionPublicOut`), not the admin one `EditionOut` carries.
    """
    current = await editions_service.find_current_edition(db, edition_type=edition_type)
    if current is None:
        raise HTTPException(status_code=404, detail="No active or upcoming editions found.")
    return await editions_service.edition_payload(db, current, active_only=True, public=True, locale=locale)


@router.get("/upcoming", response_model=list[EditionPublicOut])
async def list_upcoming_editions(
    db: AsyncSession = Depends(get_db),
    edition_type: EditionType | None = Query(default=None),
    locale: Language | None = Query(default=None),
) -> list[EditionOut | EditionPublicOut]:
    """List upcoming current editions across all supported edition types.

    `locale` behaves as on `get_active_edition`.

    Only each edition's published events count toward its upcoming status, and only
    published events are serialized in the response; see `get_active_edition`.
    """
    today = datetime.now(UTC).date()
    editions = await editions_service.load_editions(db, include_not_current=False, edition_type=edition_type)
    upcoming = [
        edition
        for edition in editions
        if (editions_service.edition_end_date(editions_service.active_events(edition)) or date.min) >= today
    ]
    return await editions_service.edition_payloads(
        db, editions_service.sorted_editions(upcoming, active_only=True), active_only=True, public=True, locale=locale
    )


@router.get("/past", response_model=list[PastEditionSummaryOut])
async def list_past_editions(response: Response, db: AsyncSession = Depends(get_db)) -> list[PastEditionSummaryOut]:
    """The archive of previous editions (#1803), newest first.

    Unauthenticated and safe to cache. Lists only editions that an admin published, that are no
    longer the current edition and that have ended; see `app.services.past_editions_service` for the
    one rule. Unpublished, current and unfinished editions never appear, and the rows carry dates,
    venue and artwork only.
    """
    response.headers["Cache-Control"] = "public, max-age=60"
    return await past_editions_service.summaries(db, await past_editions_service.load_public_editions(db))


@router.get("/participants", response_model=ParticipantsOut)
async def list_participants(
    response: Response,
    db: AsyncSession = Depends(get_db),
    locale: Language | None = Query(default=None),
) -> ParticipantsOut:
    """The producers and sponsors of the public previous editions (#1804), alphabetical.

    Unauthenticated and safe to cache. Derived from those editions' lineups
    (`app.services.participants_service`): an organisation appears only when it took part in an edition
    that is public, with the role and sponsor level of its lineup entry. Name, logo, website and the
    description for `locale` (Dutch when it is not translated); no contact details.
    """
    response.headers["Cache-Control"] = "public, max-age=60"
    return await participants_service.load(db, locale=locale)


@router.get("/past/{edition_id}", response_model=PastEditionOut)
async def get_past_edition(
    edition_id: str,
    response: Response,
    db: AsyncSession = Depends(get_db),
    locale: Language | None = Query(default=None),
) -> PastEditionOut:
    """One previous edition (#1803): dates, venue, artwork, programme, producers and sponsors by tier.

    Unauthenticated. An edition that is unknown, unpublished, current or not yet finished answers the
    same 404, so the response never says that it exists. `locale` resolves the programme texts, falling
    back to Dutch. No registration, product or personal data is part of this shape.
    """
    edition = await past_editions_service.find_public_edition(db, edition_id)
    payload = await past_editions_service.detail(db, edition, locale=locale) if edition is not None else None
    if payload is None:
        raise HTTPException(status_code=404, detail="Edition not found.")
    response.headers["Cache-Control"] = "public, max-age=60"
    return payload


@router.get("/{edition_id}/stands", response_model=EditionStandsOut)
async def get_edition_stands(
    edition_id: str,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> EditionStandsOut:
    """Public "where is producer X?" lookup for a current edition (#1223).

    Unauthenticated and safe to cache: per lineup organization, the label, room
    and day of each stand — nothing from tables, registrations or allocations
    (see `app.services.stands_service`). Stands are only published while the
    festival is on (first event day through a short grace period after the
    last); outside that window `organizations` is empty. Editions that are not current 404
    so a draft's plan is never exposed.
    """
    edition = await editions_service.get_edition_or_404(db, edition_id)
    if not edition.is_current:
        raise HTTPException(status_code=404, detail="Edition not found.")
    response.headers["Cache-Control"] = "public, max-age=60"
    return await stands_service.load_edition_stands(db, edition)


@router.get("/{edition_id}/plan", response_model=EditionPlanOut)
async def get_edition_plan(
    edition_id: str,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> EditionPlanOut:
    """Public floor plan of a current edition (#1253).

    Unauthenticated and safe to cache: per published event day and room, the room
    geometry and its areas (stands, stage, entrance, ...) — nothing from tables,
    registrations or allocations (see `app.services.stands_service`). Published in
    the same window as the stands and empty outside it. Editions that are not current 404.
    """
    edition = await editions_service.get_edition_or_404(db, edition_id)
    if not edition.is_current:
        raise HTTPException(status_code=404, detail="Edition not found.")
    response.headers["Cache-Control"] = "public, max-age=60"
    return await stands_service.load_edition_plan(db, edition)


@router.get("", response_model=list[EditionOut], dependencies=[Depends(require_admin)])
async def list_editions(
    db: AsyncSession = Depends(get_db),
    include_not_current: bool = Query(False),
) -> list[EditionOut | EditionPublicOut]:
    """Admin listing: exposes every event (published or not) for management purposes."""
    editions = await editions_service.load_editions(db, include_not_current=include_not_current)
    return await editions_service.edition_payloads(
        db, editions_service.sorted_editions(editions, active_only=False), active_only=False
    )


@router.get("/stats", response_model=list[EditionAttendanceStats], dependencies=[Depends(require_admin)])
async def list_edition_attendance_stats(
    db: AsyncSession = Depends(get_db),
    edition_type: EditionType | None = Query(default=None),
) -> list[dict]:
    """Per-edition attendance/check-in totals, oldest first, for a cross-edition trend view.

    Includes editions that are not current (past) since the point is historical comparison.
    Registered but cancelled bookings are excluded from every count.
    """
    editions = await editions_service.load_editions(db, include_not_current=True, edition_type=edition_type)
    editions = editions_service.sorted_editions(editions, active_only=False)

    stmt = (
        select(
            Event.edition_id,
            func.count(Registration.id).label("total_registrations"),
            func.coalesce(func.sum(Registration.guest_count), 0).label("total_guests"),
            func.coalesce(func.sum(Registration.guest_count).filter(Registration.checked_in_at.is_not(None)), 0).label(
                "total_checked_in"
            ),
            func.coalesce(func.sum(Registration.amount_paid), 0).label("total_paid"),
            func.coalesce(func.sum(Registration.amount_due), 0).label("total_due"),
            # #1019: outstanding/refund-liability are per-booking max()s (a
            # partly-paid booking's shortfall and an overpaid one's excess
            # can't both cancel out in a single group SUM), so each is
            # clamped with GREATEST(..., 0) before being summed.
            type_coerce(
                func.coalesce(
                    func.sum(func.greatest(func.coalesce(Registration.amount_due, 0) - Registration.amount_paid, 0)), 0
                ),
                Numeric(10, 2),
            ).label("total_outstanding"),
            type_coerce(
                func.coalesce(
                    func.sum(func.greatest(Registration.amount_paid - func.coalesce(Registration.amount_due, 0), 0)), 0
                ),
                Numeric(10, 2),
            ).label("total_refund_liability"),
        )
        .join(Event, Event.id == Registration.event_id)
        .where(Registration.status != "cancelled")
        .group_by(Event.edition_id)
    )
    stats_by_edition = {row.edition_id: row for row in (await db.execute(stmt)).all()}

    # Received/refunded come from the ledger itself (not the synced
    # amount_paid column) so a booking's gross payments and gross refunds are
    # reported separately instead of netted together.
    txn_stmt = (
        select(
            Event.edition_id,
            func.coalesce(func.sum(PaymentTransaction.amount).filter(PaymentTransaction.amount > 0), 0).label(
                "total_received"
            ),
            func.coalesce(func.sum(PaymentTransaction.amount).filter(PaymentTransaction.amount < 0) * -1, 0).label(
                "total_refunded"
            ),
        )
        .select_from(PaymentTransaction)
        .join(Registration, Registration.id == PaymentTransaction.registration_id)
        .join(Event, Event.id == Registration.event_id)
        .where(Registration.status != "cancelled")
        .group_by(Event.edition_id)
    )
    txn_stats_by_edition = {row.edition_id: row for row in (await db.execute(txn_stmt)).all()}

    payloads = []
    for edition in editions:
        stats = stats_by_edition.get(edition.id)
        txn_stats = txn_stats_by_edition.get(edition.id)
        payloads.append(
            {
                "edition_id": edition.id,
                "year": edition.year,
                "month": edition.month,
                "edition_type": edition.edition_type,
                "start_date": editions_service.edition_start_date(edition.events),
                "events_count": len(edition.events),
                "total_registrations": stats.total_registrations if stats else 0,
                "total_guests": stats.total_guests if stats else 0,
                "total_checked_in": stats.total_checked_in if stats else 0,
                "total_paid": stats.total_paid if stats else 0,
                "total_due": stats.total_due if stats else 0,
                "total_outstanding": stats.total_outstanding if stats else 0,
                "total_refund_liability": stats.total_refund_liability if stats else 0,
                "total_received": txn_stats.total_received if txn_stats else 0,
                "total_refunded": txn_stats.total_refunded if txn_stats else 0,
            }
        )
    return payloads


@router.get("/{edition_id}", response_model=EditionOut, dependencies=[Depends(require_admin)])
async def get_edition(edition_id: str, db: AsyncSession = Depends(get_db)) -> EditionOut | EditionPublicOut:
    edition = await editions_service.get_edition_or_404(db, edition_id)
    return await editions_service.edition_payload(db, edition, active_only=False)


@router.post(
    "",
    response_model=EditionOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
)
async def create_edition(
    body: EditionCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> EditionOut | EditionPublicOut:
    return await editions_service.create_edition(
        db, body=body, actor=actor, request_id=getattr(request.state, "request_id", None)
    )


@router.put("/{edition_id}", response_model=EditionOut, dependencies=[Depends(require_admin)])
async def update_edition(
    edition_id: str,
    body: EditionUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> EditionOut | EditionPublicOut:
    edition = await editions_service.get_edition_or_404(db, edition_id)
    return await editions_service.apply_edition_update(
        db, edition, body, actor=actor, request_id=getattr(request.state, "request_id", None)
    )


@router.post("/{edition_id}/artwork/{slot}", response_model=EditionOut, dependencies=[Depends(require_admin)])
async def upload_edition_artwork(
    edition_id: str,
    slot: edition_artwork.Slot,
    file: UploadFile,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> EditionOut | EditionPublicOut:
    """Publish the edition's `flyer`, `hero` or `share` image immediately (#1224).

    Multipart field `file`: PNG, JPEG or WebP, validated per slot and re-encoded as
    a metadata-free JPEG. Replaces (and deletes) the slot's previous file; the public
    pages and the home page's `og:image` pick it up without a deployment. 413/415/422
    explain a rejected image. See `docs/edition-artwork.md`.
    """
    await editions_service.get_edition_or_404(db, edition_id)
    try:
        data = await edition_artwork.read_upload(file, slot)
    except ServiceError as exc:
        raise to_http_exception(exc) from exc
    return await editions_service.upload_edition_artwork(
        db, edition_id, slot, data, actor=actor, request_id=getattr(request.state, "request_id", None)
    )


@router.delete("/{edition_id}/artwork/{slot}", response_model=EditionOut, dependencies=[Depends(require_admin)])
async def clear_edition_artwork(
    edition_id: str,
    slot: edition_artwork.Slot,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> EditionOut | EditionPublicOut:
    """Empty an artwork slot, deleting its file; the site falls back to its static image."""
    await editions_service.get_edition_or_404(db, edition_id)
    return await editions_service.clear_edition_artwork(
        db, edition_id, slot, actor=actor, request_id=getattr(request.state, "request_id", None)
    )


@router.get("/{edition_id}/scratchpad", response_model=EditionScratchpadOut, dependencies=[Depends(require_admin)])
async def get_edition_scratchpad(edition_id: str, db: AsyncSession = Depends(get_db)) -> EditionScratchpadOut:
    """A free-text planning notepad scoped to one edition. Deliberately its own
    lightweight resource rather than a field on `EditionOut`/`EditionUpdate`,
    so editing it doesn't require fetching or resubmitting the much heavier
    full edition payload (venue, events, producers, ...). Browser-only, no
    MCP equivalent, matching `app.routers.contact`/`app.routers.waitlist`."""
    return await editions_service.get_edition_scratchpad(db, edition_id)


@router.put("/{edition_id}/scratchpad", response_model=EditionScratchpadOut, dependencies=[Depends(require_admin)])
async def update_edition_scratchpad(
    edition_id: str,
    body: EditionScratchpadUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> EditionScratchpadOut:
    edition = await editions_service.get_edition_or_404(db, edition_id)
    return await editions_service.update_edition_scratchpad(
        db, edition, body=body, actor=actor, request_id=getattr(request.state, "request_id", None)
    )


@router.delete(
    "/{edition_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_admin)],
)
async def delete_edition(
    edition_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> None:
    edition = await editions_service.get_edition_or_404(db, edition_id)
    await editions_service.delete_edition(
        db, edition, actor=actor, request_id=getattr(request.state, "request_id", None)
    )
