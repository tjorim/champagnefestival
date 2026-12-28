"""Admin stamp card operations; check-ins use the shared service."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_actor_id, require_admin
from app.db.session import get_db
from app.schemas import StampCardOut, StampCardTypeOut, StampCardTypeWrite, StampRewardOut, StampRewardUpdate
from app.services import stamp_cards_service as service

router = APIRouter(prefix="/api/stamp-cards", tags=["stamp-cards"], dependencies=[Depends(require_admin)])


@router.get("/types", response_model=list[StampCardTypeOut])
async def list_stamp_card_types(db: AsyncSession = Depends(get_db)) -> list[StampCardTypeOut]:
    return await service.list_types(db)


@router.post("/types", status_code=201, response_model=StampCardTypeOut)
async def create_stamp_card_type(
    body: StampCardTypeWrite, db: AsyncSession = Depends(get_db), actor: str = Depends(get_actor_id)
) -> StampCardTypeOut:
    return await service.save_type(db, body=body, actor=actor)


@router.put("/types/{type_id}", response_model=StampCardTypeOut)
async def update_stamp_card_type(
    type_id: str, body: StampCardTypeWrite, db: AsyncSession = Depends(get_db), actor: str = Depends(get_actor_id)
) -> StampCardTypeOut:
    return await service.save_type(db, type_id=type_id, body=body, actor=actor)


@router.post("/types/{type_id}/archive", response_model=StampCardTypeOut)
async def archive_stamp_card_type(
    type_id: str, request: Request, db: AsyncSession = Depends(get_db), actor: str = Depends(get_actor_id)
) -> StampCardTypeOut:
    """Stop opening new cards of this type; issued cards keep it. Convergent: a repeat changes nothing."""
    return await service.set_type_archived(
        db, type_id=type_id, archived=True, actor=actor, request_id=getattr(request.state, "request_id", None)
    )


@router.post("/types/{type_id}/restore", response_model=StampCardTypeOut)
async def restore_stamp_card_type(
    type_id: str, request: Request, db: AsyncSession = Depends(get_db), actor: str = Depends(get_actor_id)
) -> StampCardTypeOut:
    """Offer an archived stamp card type again. Convergent: restoring one that is not archived changes nothing."""
    return await service.set_type_archived(
        db, type_id=type_id, archived=False, actor=actor, request_id=getattr(request.state, "request_id", None)
    )


@router.get("/people/{person_id}", response_model=list[StampCardOut])
async def list_person_stamp_cards(person_id: str, db: AsyncSession = Depends(get_db)) -> list[StampCardOut]:
    return await service.list_cards(db, person_id)


@router.put("/rewards/{reward_id}", response_model=StampRewardOut)
async def set_stamp_card_reward(
    reward_id: str, body: StampRewardUpdate, db: AsyncSession = Depends(get_db), actor: str = Depends(get_actor_id)
) -> StampRewardOut:
    return await service.set_reward(db, reward_id=reward_id, handed_out=body.handed_out, actor=actor)
