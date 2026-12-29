"""Tests for the admin (write) press mention MCP tools (#1805)."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from app.mcp.admin import news as mcp_news
from tests.helpers import mcp_session_factory

VALID: dict[str, Any] = {
    "title_nl": "Champagnefestival in de krant",
    "outlet": "Het Nieuwsblad",
    "published_on": date(2025, 3, 10),
    "url": "https://www.nieuwsblad.example/a",
}


async def test_create_list_update_and_delete(db_session):
    factory = mcp_session_factory(db_session)
    created = await mcp_news.create_news_item(factory, "admin-1", **VALID, title_en="In the paper")
    assert created["published"] is False and created["published_on"] == "2025-03-10" and created["image"] is None
    listed = await mcp_news.list_news_items(factory)
    assert listed["news_items"][0].pop("revision")
    assert listed == {"news_items": [created]}

    published = await mcp_news.update_news_item(factory, "admin-1", created["id"], published=True)
    assert published["published"] is True and published["title_en"] == "In the paper"
    cleared = await mcp_news.update_news_item(factory, "admin-1", created["id"], title_en="", excerpt_nl="Een citaat")
    assert cleared["title_en"] is None and cleared["excerpt_nl"] == "Een citaat" and cleared["published"] is True
    unpublished = await mcp_news.update_news_item(factory, "admin-1", created["id"], published=False)
    assert unpublished["published"] is False

    assert await mcp_news.delete_news_item(factory, "admin-1", created["id"]) == {"deleted": True, "id": created["id"]}
    assert await mcp_news.list_news_items(factory) == {"news_items": []}


@pytest.mark.parametrize(
    "address",
    ["javascript:alert(1)", "data:text/html,x", "ftp://example.com/", "example.com", "https://u:p@example.com/"],
)
async def test_an_address_that_is_not_http_or_https_is_refused(db_session, address):
    factory = mcp_session_factory(db_session)
    with pytest.raises(ValueError, match="url"):
        await mcp_news.create_news_item(factory, "admin-1", **{**VALID, "url": address})
    created = await mcp_news.create_news_item(factory, "admin-1", **VALID)
    with pytest.raises(ValueError, match="url"):
        await mcp_news.update_news_item(factory, "admin-1", created["id"], url=address)
    assert len((await mcp_news.list_news_items(factory))["news_items"]) == 1


async def test_the_required_fields_are_required_and_cannot_be_cleared(db_session):
    factory = mcp_session_factory(db_session)
    with pytest.raises(ValueError, match="outlet"):
        missing: dict[str, Any] = {**VALID, "outlet": None}
        await mcp_news.create_news_item(factory, "admin-1", **missing)
    created = await mcp_news.create_news_item(factory, "admin-1", **VALID)
    for field in ("title_nl", "outlet", "url"):
        with pytest.raises(ValueError, match=field):
            empty: dict[str, Any] = {field: ""}
            await mcp_news.update_news_item(factory, "admin-1", created["id"], **empty)


async def test_an_unknown_item_is_not_found(db_session):
    factory = mcp_session_factory(db_session)
    with pytest.raises(ValueError, match="not found"):
        await mcp_news.update_news_item(factory, "admin-1", "missing", published=True)
    with pytest.raises(ValueError, match="not found"):
        await mcp_news.delete_news_item(factory, "admin-1", "missing")
