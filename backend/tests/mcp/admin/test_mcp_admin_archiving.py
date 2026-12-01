"""MCP archive and restore for venues, rooms, table types and organizations (#1797)."""

from __future__ import annotations

import pytest

from app.mcp.admin import organizations as mcp_organizations
from app.mcp.admin import rooms as mcp_rooms
from app.mcp.admin import table_types as mcp_table_types
from app.mcp.admin import venues as mcp_venues
from app.mcp.utils import MCPToolError
from tests.helpers import mcp_session_factory


async def test_archive_and_restore_a_venue_room_and_table_type(db_session):
    factory = mcp_session_factory(db_session)
    venue = await mcp_venues.create_venue(factory, "admin-1", name="Hall")
    room = await mcp_rooms.create_room(factory, "admin-1", name="Main", venue_id=venue["id"], width_m=10, length_m=8)
    table_type = await mcp_table_types.create_table_type(
        factory, "admin-1", name="Round", venue_id=venue["id"], width_m=1.8, length_m=1.8, capacity=8, shape="round"
    )
    for module, setter, row in (
        (mcp_venues, "set_venue_archived", venue),
        (mcp_rooms, "set_room_archived", room),
        (mcp_table_types, "set_table_type_archived", table_type),
    ):
        assert row["archived_at"] is None and "active" not in row
        archived = await getattr(module, setter)(factory, "admin-1", row["id"], archived=True)
        assert archived["archived_at"] is not None
        again = await getattr(module, setter)(factory, "admin-1", row["id"], archived=True)
        assert again["archived_at"] == archived["archived_at"]
        restored = await getattr(module, setter)(factory, "admin-1", row["id"], archived=False)
        assert restored["archived_at"] is None


async def test_archive_and_restore_an_organization(db_session):
    factory = mcp_session_factory(db_session)
    organization = await mcp_organizations.create_organization(factory, "admin-1", name="Bollinger", type="producer")
    archived = await mcp_organizations.set_organization_archived(factory, "admin-1", organization["id"], archived=True)
    assert archived["archived_at"] is not None
    restored = await mcp_organizations.set_organization_archived(factory, "admin-1", organization["id"], archived=False)
    assert restored["archived_at"] is None


async def test_archiving_a_missing_row_is_a_tool_error(db_session):
    factory = mcp_session_factory(db_session)
    with pytest.raises(MCPToolError):
        await mcp_venues.set_venue_archived(factory, "admin-1", "missing", archived=True)
    with pytest.raises(ValueError):
        await mcp_organizations.set_organization_archived(factory, "admin-1", 999999, archived=True)
