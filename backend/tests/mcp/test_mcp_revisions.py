"""Conflict-safe MCP writes (#1889): a stale update or delete changes nothing and returns the current record."""

from __future__ import annotations

import asyncio
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.mcp.server import ChampagneFestivalMcpBackend, create_mcp_server
from app.mcp.tools import base as mcp_base_module
from app.models import AuditEntry, PaymentTransaction, Product
from tests.helpers import (
    TABLE_TYPE_PAYLOAD,
    _create_event,
    _create_layout_prerequisites,
    _create_venue,
    mcp_session_factory,
    requires_postgres,
)
from tests.mcp_fakes import make_access_token

pytestmark = pytest.mark.anyio

EDITION = "edition-revisions"
STALE = "0" * 32


async def _ok(response):
    assert response.status_code < 300, response.text
    return response.json()


@pytest.fixture
def mcp(db_session):
    """Call a tool as an admin on rows read afresh, as every request does with its own session."""
    backend = ChampagneFestivalMcpBackend(mcp_session_factory(db_session))
    token = make_access_token(["admin"])
    token.claims["sub"] = "mcp-admin"

    async def call(tool: str, *args, **kwargs):
        db_session.expunge_all()
        with patch.object(mcp_base_module, "get_access_token", return_value=token):
            return await getattr(backend, tool)(*args, **kwargs)

    return call


@pytest.fixture
async def ids(client, db_session) -> dict[str, str]:
    event = await _create_event(client, edition_id=EDITION)
    db_session.add(Product(id="champ", event_id=event["id"], name_nl="Brut", price=30, category="champagne"))
    await db_session.commit()
    layout = await _create_layout_prerequisites(client, event_id=event["id"])
    table_type = {**TABLE_TYPE_PAYLOAD, "venue_id": await _create_venue(client)}
    table_type_id = (await _ok(await client.post("/api/table-types", json=table_type)))["id"]
    table = {"name": "T1", "x": 10, "y": 10, "table_type_id": table_type_id, "layout_id": layout}
    table_id = (await _ok(await client.post("/api/tables", json=table)))["id"]
    area = {"layout_id": layout, "label": "Bar", "x": 10, "y": 10}
    area_id = (await _ok(await client.post("/api/areas", json=area)))["id"]
    person = await _ok(await client.post("/api/people", json={"name": "Guest"}))
    booking = {
        "person_id": person["id"],
        "event_id": event["id"],
        "guest_count": 2,
        "order_items": [{"product_id": "champ", "quantity": 1}],
    }
    registration = await _ok(await client.post("/api/registrations/admin", json=booking))
    return {
        "edition": EDITION,
        "event": event["id"],
        "layout": layout,
        "table": table_id,
        "area": area_id,
        "registration": registration["id"],
    }


async def _read(mcp, family: str, record_id: str) -> dict:
    if family == "registration":
        return (await mcp("get_guest_registration", record_id))["registration"]
    return await mcp(f"get_{family}", record_id)


async def _audit_count(db_session) -> int:
    return await db_session.scalar(select(func.count()).select_from(AuditEntry))


UPDATES = [
    ("edition", {"month": "april"}, {"month": "october"}),
    ("event", {"title_nl": "Nieuw"}, {"title_nl": "Ouder"}),
    ("table", {"x": 25}, {"x": 30.5}),
    ("area", {"label": "Toog"}, {"label": "Podium"}),
    ("registration", {"notes": "First"}, {"notes": "Second"}),
]


@pytest.mark.parametrize(("family", "first", "second"), UPDATES)
async def test_a_stale_update_changes_nothing_and_returns_the_current_record(
    db_session, mcp, ids, family, first, second
):
    record_id = ids[family]
    read = await _read(mcp, family, record_id)
    updated = await mcp(f"update_{family}", record_id, read["revision"], **first)
    audited = await _audit_count(db_session)

    conflict = await mcp(f"update_{family}", record_id, read["revision"], **second)

    assert conflict["outcome"] == "revision_conflict"
    [(field, value)] = first.items()
    assert conflict["current"][field] == value
    # The write answer, the conflict and a later read all name the same revision.
    current = conflict["current"]["revision"]
    assert current != read["revision"]
    assert updated["revision"] == current == (await _read(mcp, family, record_id))["revision"]
    assert await _audit_count(db_session) == audited

    # The current revision lets the same change through.
    retried = await mcp(f"update_{family}", record_id, current, **second)
    assert "outcome" not in retried
    [(field, value)] = second.items()
    assert retried[field] == value


@pytest.mark.parametrize("family", ["edition", "event", "layout", "table", "area", "registration"])
async def test_a_stale_delete_deletes_nothing(db_session, mcp, ids, family):
    audited = await _audit_count(db_session)

    conflict = await mcp(f"delete_{family}", ids[family], STALE)

    assert conflict["outcome"] == "revision_conflict"
    assert conflict["current"]["id"] == ids[family]
    assert conflict["current"]["revision"] == (await _read(mcp, family, ids[family]))["revision"]
    assert await _audit_count(db_session) == audited


async def test_a_current_revision_deletes(mcp, ids):
    for family in ("area", "table", "layout", "registration", "event", "edition"):
        read = await _read(mcp, family, ids[family])
        assert await mcp(f"delete_{family}", ids[family], read["revision"]) == {"deleted": True, "id": ids[family]}


@pytest.mark.parametrize(("family", "listing"), [("table", "tables"), ("area", "areas"), ("layout", "layouts")])
async def test_lists_carry_the_same_revision(mcp, ids, family, listing):
    [row] = (await mcp(f"list_{listing}"))[listing]
    assert row["revision"] == (await _read(mcp, family, ids[family]))["revision"]


async def test_registration_reads_agree_and_only_admins_get_the_revision(db_session, mcp, ids):
    [listed] = (await mcp("list_registrations"))["registrations"]
    ledger = await mcp("list_payment_transactions", ids["registration"])
    read = await _read(mcp, "registration", ids["registration"])
    assert listed["revision"] == ledger["revision"] == read["revision"]

    backend = ChampagneFestivalMcpBackend(mcp_session_factory(db_session))
    with patch.object(mcp_base_module, "get_access_token", return_value=make_access_token(["volunteer"])):
        assert "revision" not in (await backend.get_guest_registration(ids["registration"]))["registration"]


async def test_changes_to_child_rows_make_the_parent_stale(client, mcp, ids):
    """None of these touches the parent's ``updated_at``."""
    registration, layout, edition = [
        await _read(mcp, family, ids[family]) for family in ("registration", "layout", "edition")
    ]
    allocation = {"table_id": ids["table"], "guest_count": 2, "exclusive": False}
    await _ok(await client.put(f"/api/registrations/{ids['registration']}", json={"allocations": [allocation]}))
    seated = await _read(mcp, "layout", ids["layout"])
    await _ok(await client.put(f"/api/tables/{ids['table']}", json={"x": 60}))
    await _ok(await client.put(f"/api/events/{ids['event']}", json={"title_nl": "Anders"}))

    assert (await _read(mcp, "registration", ids["registration"]))["revision"] != registration["revision"]
    assert layout["revision"] != seated["revision"] != (await _read(mcp, "layout", ids["layout"]))["revision"]
    assert (await _read(mcp, "edition", EDITION))["revision"] != edition["revision"]


async def test_the_private_scratchpad_does_not_make_an_edition_stale(client, mcp, ids):
    before = await _read(mcp, "edition", EDITION)
    await _ok(await client.put(f"/api/editions/{EDITION}/scratchpad", json={"content": "Buy ice"}))
    after = await _read(mcp, "edition", EDITION)

    assert after["updated_at"] != before["updated_at"]
    assert after["revision"] == before["revision"]


async def test_a_stale_restore_keeps_the_floor_plan(mcp, ids):
    await mcp("save_layout_revision", ids["layout"], "Before")
    read = await _read(mcp, "layout", ids["layout"])
    table = await _read(mcp, "table", ids["table"])
    await mcp("update_table", ids["table"], table["revision"], x=70)

    conflict = await mcp("restore_layout_revision", ids["layout"], 1, read["revision"])
    assert conflict["outcome"] == "revision_conflict"
    assert [table["x"] for table in conflict["current"]["tables"]] == [70]

    restored = await mcp("restore_layout_revision", ids["layout"], 1, conflict["current"]["revision"])
    assert [table["x"] for table in restored["tables"]] == [10]
    assert restored["revision"] == (await _read(mcp, "layout", ids["layout"]))["revision"]


async def test_a_payment_on_a_changed_booking_is_not_recorded_but_a_retry_replays(db_session, mcp, ids):
    async def pay(amount, revision, key):
        return await mcp(
            "create_payment_transaction", ids["registration"], amount, "2026-12-01", revision, idempotency_key=key
        )

    read = await mcp("list_payment_transactions", ids["registration"])
    paid = await pay(10, read["revision"], "key-1")
    assert float(paid["amount"]) == 10

    conflict = await pay(20, read["revision"], "key-2")
    assert conflict["outcome"] == "revision_conflict"
    assert conflict["current"]["amount_paid"] == 10
    # The first payment made its own revision stale; repeating it still answers with the original.
    assert (await pay(10, read["revision"], "key-1"))["id"] == paid["id"]
    assert await db_session.scalar(select(func.count()).select_from(PaymentTransaction)) == 1

    ledger = await mcp("list_payment_transactions", ids["registration"])
    assert ledger["revision"] == conflict["current"]["revision"]
    assert float((await pay(20, ledger["revision"], "key-2"))["amount"]) == 20


async def test_every_covered_tool_requires_the_revision():
    tools = {
        tool.name: tool for tool in await create_mcp_server(session_factory=MagicMock()).local_provider.list_tools()
    }
    families = ("edition", "event", "table", "area", "registration")
    covered = {f"{verb}_{family}" for verb in ("update", "delete") for family in families}
    covered |= {"delete_layout", "restore_layout_revision", "create_payment_transaction"}

    assert {name for name, tool in tools.items() if "expected_revision" in tool.parameters["properties"]} == covered
    for name in covered:
        assert "expected_revision" in tools[name].parameters["required"], name


@requires_postgres("row locks decide which concurrent write sees the other")
@pytest.mark.parametrize(("family", "first", "second"), UPDATES)
async def test_concurrent_writes_with_one_revision_let_one_through(engine, db_session, mcp, ids, family, first, second):
    read = await _read(mcp, family, ids[family])
    await db_session.rollback()  # `get_table` locks its row until the request ends
    backend = ChampagneFestivalMcpBackend(async_sessionmaker(engine, expire_on_commit=False))

    with patch.object(mcp_base_module, "get_access_token", return_value=make_access_token(["admin"])):
        results = await asyncio.wait_for(
            asyncio.gather(
                *(
                    getattr(backend, f"update_{family}")(ids[family], read["revision"], **change)
                    for change in (first, second)
                )
            ),
            timeout=10,
        )

    assert sorted(result.get("outcome", "saved") for result in results) == ["revision_conflict", "saved"]
