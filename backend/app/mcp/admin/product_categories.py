"""Admin (write) MCP tool implementations for product categories.

Mirrors ``app.routers.product_categories``; business logic lives in
``app.services.product_categories_service``.
"""

from __future__ import annotations

from typing import Any

from app.mcp.utils import MCPToolError, find_item, revision_conflict, saved, validate_with_schema, with_revisions
from app.models import ProductCategory
from app.schemas import CategoryCreate, CategoryUpdate
from app.services import product_categories_service
from app.services.errors import RevisionConflictError, ServiceError
from app.services.record_revision import record_revisions


async def list_product_categories(session_factory: Any, locale: str | None = None) -> dict:
    async with session_factory() as db:
        revisions = await record_revisions(db, ProductCategory)
        items = [item.model_dump() for item in await product_categories_service.list_categories(db, locale=locale)]
        return {"product_categories": with_revisions(items, revisions, key="key")}


async def create_product_category(
    session_factory: Any,
    actor: str,
    *,
    key: str,
    label_nl: str | None = None,
    label_fr: str | None = None,
    label_en: str | None = None,
    sort_order: int = 0,
) -> dict:
    body = validate_with_schema(
        CategoryCreate,
        key=key,
        label_nl=label_nl,
        label_fr=label_fr,
        label_en=label_en,
        sort_order=sort_order,
    )
    async with session_factory() as db:
        try:
            return (await product_categories_service.create_category(db, actor=actor, body=body)).model_dump()
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def update_product_category(
    session_factory: Any,
    actor: str,
    key: str,
    *,
    label_nl: str | None = None,
    label_fr: str | None = None,
    label_en: str | None = None,
    sort_order: int | None = None,
    expected_revision: str | None = None,
) -> dict:
    """Partially update a category; omitted fields are left unchanged and an empty
    string clears a translation (the Dutch label cannot be cleared)."""
    provided = {
        name: value
        for name, value in {
            "label_nl": label_nl,
            "label_fr": label_fr,
            "label_en": label_en,
            "sort_order": sort_order,
        }.items()
        if value is not None
    }
    body = validate_with_schema(CategoryUpdate, **provided)
    async with session_factory() as db:
        try:
            return await saved(
                (
                    await product_categories_service.update_category(
                        db, actor=actor, key=key, body=body, expected_revision=expected_revision
                    )
                ).model_dump(),
                _current(session_factory, key),
            )
        except RevisionConflictError:
            return revision_conflict(await _current(session_factory, key))
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def delete_product_category(
    session_factory: Any, actor: str, key: str, *, expected_revision: str | None = None
) -> dict:
    async with session_factory() as db:
        try:
            return await product_categories_service.delete_category(
                db, actor=actor, key=key, expected_revision=expected_revision
            )
        except RevisionConflictError:
            return revision_conflict(await _current(session_factory, key))
        except ServiceError as exc:
            raise MCPToolError(str(exc)) from exc


async def _current(session_factory: Any, key: str) -> dict:
    return find_item((await list_product_categories(session_factory))["product_categories"], key, key="key")
