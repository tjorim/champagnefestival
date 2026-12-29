"""Admin (write) MCP tool implementations for product management.

Mirrors ``app.routers.products``. Business logic — bundle-target validation,
the create/update/delete transitions, and audit-detail assembly — lives in
``app.services.products_service`` and is shared with the REST router; this
module is responsible only for validating MCP kwargs into a schema instance
and translating ``HTTPException`` into ``MCPToolError`` at its own boundary.
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from app.mcp.utils import as_value_error, revision_conflict, saved, validate_with_schema, with_revisions
from app.models import Product
from app.schemas import ProductCreate, ProductUpdate
from app.services import products_service
from app.services.errors import RevisionConflictError
from app.services.record_revision import record_revisions
from app.services.serializers import product_to_out


async def create_product(
    session_factory: Any,
    actor: str,
    *,
    event_id: str,
    price: float,
    category: str,
    name_nl: str | None = None,
    name_fr: str | None = None,
    name_en: str | None = None,
    description_nl: str | None = None,
    description_fr: str | None = None,
    description_en: str | None = None,
    purchasable: bool = True,
    required: bool = False,
    unit: str = "item",
    stock: int | None = None,
    inclusions: list[dict] | None = None,
) -> dict:
    body = validate_with_schema(
        ProductCreate,
        event_id=event_id,
        name_nl=name_nl,
        name_fr=name_fr,
        name_en=name_en,
        description_nl=description_nl,
        description_fr=description_fr,
        description_en=description_en,
        price=price,
        category=category,
        purchasable=purchasable,
        required=required,
        unit=unit,
        stock=stock,
        **({} if inclusions is None else {"inclusions": inclusions}),
    )
    async with session_factory() as db:
        try:
            product = await products_service.create_product(db, body, actor=actor)
        except HTTPException as exc:
            raise as_value_error(exc) from exc
        return product_to_out(product).model_dump(exclude_unset=True)


async def get_product(session_factory: Any, product_id: str) -> dict:
    async with session_factory() as db:
        try:
            revisions = await record_revisions(db, Product, [product_id])
            product = await products_service.get_product_or_404(db, product_id)
        except HTTPException as exc:
            raise as_value_error(exc) from exc
        [item] = with_revisions([product_to_out(product).model_dump(exclude_unset=True)], revisions)
        return item


async def list_products(session_factory: Any, event_id: str | None = None) -> list[dict]:
    async with session_factory() as db:
        revisions = await record_revisions(db, Product)
        products = await products_service.list_products(db, event_id)
        return with_revisions([product_to_out(p).model_dump(exclude_unset=True) for p in products], revisions)


async def update_product(
    session_factory: Any,
    actor: str,
    product_id: str,
    *,
    name_nl: str | None = None,
    name_fr: str | None = None,
    name_en: str | None = None,
    description_nl: str | None = None,
    description_fr: str | None = None,
    description_en: str | None = None,
    price: float | None = None,
    category: str | None = None,
    purchasable: bool | None = None,
    required: bool | None = None,
    unit: str | None = None,
    stock: int | None = None,
    inclusions: list[dict] | None = None,
    clear_stock: bool = False,
    clear_inclusions: bool = False,
    update_existing_contents: bool = False,
    update_existing_prices: bool = False,
    confirm_shortage: bool = False,
    preview_token: str | None = None,
    expected_revision: str | None = None,
) -> dict:
    """Partially update a product; omitted fields are left unchanged.

    ``stock`` is nullable with no natural "clear" value via a plain optional
    parameter (there's no ambiguity-free way to tell "leave unchanged" apart
    from "unset it" through a bare ``None`` default) — pass ``clear_stock=True``
    to null it out, and ``clear_inclusions=True`` (or ``inclusions=[]``) to
    remove every included product. A product edit that touches existing bookings' contents or
    prices requires a fresh ``preview_token`` from a prior call with
    ``update_existing_contents``/``update_existing_prices`` set — call this
    tool once to preview (its result includes ``preview_token``), then again
    with that token to save; see ``app.services.product_changes.change_product``.

    Name and description are per language: the Dutch name must be kept, a
    description needs Dutch text whenever it has any, and an empty string clears a
    translation.
    """
    provided: dict[str, Any] = {
        k: v
        for k, v in {
            "name_nl": name_nl,
            "name_fr": name_fr,
            "name_en": name_en,
            "description_nl": description_nl,
            "description_fr": description_fr,
            "description_en": description_en,
            "price": price,
            "category": category,
            "purchasable": purchasable,
            "required": required,
            "unit": unit,
            "stock": stock,
            "inclusions": inclusions,
        }.items()
        if v is not None
    }
    if clear_stock:
        provided["stock"] = None
    if clear_inclusions:
        provided["inclusions"] = []
    provided["update_existing_contents"] = update_existing_contents
    provided["update_existing_prices"] = update_existing_prices
    provided["confirm_shortage"] = confirm_shortage
    provided["preview_token"] = preview_token
    body = validate_with_schema(ProductUpdate, **provided)

    async with session_factory() as db:
        try:
            product = await products_service.update_product(
                db, product_id, body, actor=actor, expected_revision=expected_revision
            )
        except RevisionConflictError:
            return revision_conflict(await get_product(session_factory, product_id))
        except HTTPException as exc:
            raise as_value_error(exc) from exc
        return await saved(
            product_to_out(product).model_dump(exclude_unset=True), get_product(session_factory, product_id)
        )


async def delete_product(
    session_factory: Any, actor: str, product_id: str, *, expected_revision: str | None = None
) -> dict:
    async with session_factory() as db:
        try:
            await products_service.delete_product(db, product_id, actor=actor, expected_revision=expected_revision)
        except RevisionConflictError:
            return revision_conflict(await get_product(session_factory, product_id))
        except HTTPException as exc:
            raise as_value_error(exc) from exc
        return {"deleted": True, "id": product_id}
