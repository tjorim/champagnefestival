"""Versioned legal/policy document endpoints: admin draft/publish workflow plus public output.

Business logic lives in ``app.services.policies_service``; this router is a thin
adapter that translates ``ServiceError`` into ``HTTPException`` (see #944).
"""

from typing import cast

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_actor_id, require_admin
from app.db.session import get_db
from app.schemas import (
    FaqLocale,
    PolicyDraftCreate,
    PolicyDraftUpdate,
    PolicyOut,
    PolicyPublicOut,
    PolicyRenderOut,
    PolicyRenderRequest,
    PolicyVersionOut,
)
from app.services import policies_service as service
from app.services.errors import ServiceError, to_http_exception
from app.services.policy_markdown import render_markdown

router = APIRouter(prefix="/api/policies", tags=["policies"])


async def _call(operation):
    try:
        return await operation
    except ServiceError as exc:
        raise to_http_exception(exc) from exc


@router.get("/{policy_key}/current", response_model=PolicyPublicOut)
async def get_current_policy(
    policy_key: str,
    locale: FaqLocale = Query(default="nl"),
    db: AsyncSession = Depends(get_db),
) -> PolicyPublicOut:
    """Public: the latest published version, rendered for `locale`.

    A locale without content gets Dutch instead, and
    `locale` in the response names the language the HTML is written in.
    """
    policy, version = await _call(service.get_published(db, policy_key=policy_key))
    title, content, language = service.resolve_published(policy, version, locale)
    return PolicyPublicOut(
        key=policy.key,
        title=title,
        locale=cast(FaqLocale, language),
        html=render_markdown(content),
        version_number=version.version_number,
        published_at=version.published_at,
    )


@router.post("/render", response_model=PolicyRenderOut, dependencies=[Depends(require_admin)])
async def render_policy_preview(body: PolicyRenderRequest) -> PolicyRenderOut:
    """Admin: render not-yet-saved Markdown with the exact same renderer/sanitizer
    used for public output, for live preview while editing a draft."""
    return PolicyRenderOut(html=render_markdown(body.markdown))


@router.get("", response_model=list[PolicyOut], dependencies=[Depends(require_admin)])
async def list_policies(db: AsyncSession = Depends(get_db)) -> list[PolicyOut]:
    return await service.list_policies(db)


@router.get("/{policy_key}", response_model=PolicyOut, dependencies=[Depends(require_admin)])
async def get_policy(policy_key: str, db: AsyncSession = Depends(get_db)) -> dict:
    return await _call(service.get_policy(db, policy_key=policy_key))


@router.post(
    "/{policy_key}/draft",
    response_model=PolicyVersionOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
)
async def create_policy_draft(
    policy_key: str,
    body: PolicyDraftCreate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> dict:
    return await _call(
        service.create_draft(
            db, actor=actor, policy_key=policy_key, body=body, request_id=getattr(request.state, "request_id", None)
        )
    )


@router.put("/{policy_key}/draft", response_model=PolicyVersionOut, dependencies=[Depends(require_admin)])
async def update_policy_draft(
    policy_key: str,
    body: PolicyDraftUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> dict:
    return await _call(
        service.update_draft(
            db, actor=actor, policy_key=policy_key, body=body, request_id=getattr(request.state, "request_id", None)
        )
    )


@router.delete("/{policy_key}/draft", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_admin)])
async def discard_policy_draft(
    policy_key: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> None:
    await _call(
        service.discard_draft(
            db, actor=actor, policy_key=policy_key, request_id=getattr(request.state, "request_id", None)
        )
    )


@router.post("/{policy_key}/draft/publish", response_model=PolicyVersionOut, dependencies=[Depends(require_admin)])
async def publish_policy_draft(
    policy_key: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(get_actor_id),
) -> dict:
    return await _call(
        service.publish_draft(
            db, actor=actor, policy_key=policy_key, request_id=getattr(request.state, "request_id", None)
        )
    )
