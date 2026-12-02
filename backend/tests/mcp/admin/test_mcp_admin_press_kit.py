"""Tests for the admin (write) press kit MCP tools (#1806)."""

from __future__ import annotations

import pytest

from app.mcp.admin import press_kit as mcp_press_kit
from tests.helpers import mcp_session_factory


async def test_create_list_update_reorder_and_delete(db_session):
    factory = mcp_session_factory(db_session)
    first = await mcp_press_kit.create_press_kit_item(factory, "admin-1", title_nl="Logo", title_en="Logo EN")
    second = await mcp_press_kit.create_press_kit_item(factory, "admin-1", title_nl="Foto")
    assert first["published"] is False and first["file_type"] is None and "file" not in first
    assert [item["id"] for item in (await mcp_press_kit.list_press_kit_items(factory))["press_kit_items"]] == [
        first["id"],
        second["id"],
    ]

    cleared = await mcp_press_kit.update_press_kit_item(
        factory, "admin-1", first["id"], title_en="", description_nl="Beschrijving"
    )
    assert cleared["title_en"] is None and cleared["description_nl"] == "Beschrijving"

    reordered = await mcp_press_kit.reorder_press_kit_items(factory, "admin-1", ordered_ids=[second["id"], first["id"]])
    assert [item["id"] for item in reordered["press_kit_items"]] == [second["id"], first["id"]]
    with pytest.raises(ValueError, match="every existing item"):
        await mcp_press_kit.reorder_press_kit_items(factory, "admin-1", ordered_ids=[second["id"]])

    assert await mcp_press_kit.delete_press_kit_item(factory, "admin-1", first["id"]) == {
        "deleted": True,
        "id": first["id"],
    }
    assert len((await mcp_press_kit.list_press_kit_items(factory))["press_kit_items"]) == 1


async def test_publishing_needs_a_file_which_an_agent_cannot_upload(db_session):
    factory = mcp_session_factory(db_session)
    created = await mcp_press_kit.create_press_kit_item(factory, "admin-1", title_nl="Logo")
    with pytest.raises(ValueError, match="Upload a file"):
        await mcp_press_kit.update_press_kit_item(factory, "admin-1", created["id"], published=True)
    # An unpublish of an unpublished item is fine.
    assert (await mcp_press_kit.update_press_kit_item(factory, "admin-1", created["id"], published=False))[
        "published"
    ] is False


async def test_the_dutch_title_is_required_and_cannot_be_cleared(db_session):
    factory = mcp_session_factory(db_session)
    with pytest.raises(ValueError, match="title_nl"):
        await mcp_press_kit.create_press_kit_item(factory, "admin-1", title_nl=None)
    created = await mcp_press_kit.create_press_kit_item(factory, "admin-1", title_nl="Logo")
    with pytest.raises(ValueError, match="title_nl"):
        await mcp_press_kit.update_press_kit_item(factory, "admin-1", created["id"], title_nl="")


async def test_an_unknown_item_is_not_found(db_session):
    factory = mcp_session_factory(db_session)
    with pytest.raises(ValueError, match="not found"):
        await mcp_press_kit.update_press_kit_item(factory, "admin-1", "missing", published=False)
    with pytest.raises(ValueError, match="not found"):
        await mcp_press_kit.delete_press_kit_item(factory, "admin-1", "missing")
