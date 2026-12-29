"""HTTP and MCP report the same event day and apply the same check-in, on one synthetic edition (#1888)."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from sqlalchemy import select

from app.mcp.server import ChampagneFestivalMcpBackend
from app.mcp.tools import base as mcp_base_module
from app.mcp.utils import MCPToolError
from app.models import AuditEntry, Product, Registration
from app.services import check_in_service, registrations_service
from tests.helpers import (
    TABLE_TYPE_PAYLOAD,
    _create_event,
    _create_layout_prerequisites,
    _create_venue,
    mcp_session_factory,
)
from tests.mcp_fakes import make_access_token

EDITION = "edition-parity"


@pytest.fixture
def mcp(db_session):
    """Call an MCP tool against the test database with the given realm role."""
    backend = ChampagneFestivalMcpBackend(mcp_session_factory(db_session))

    async def call(tool: str, *args, role: str = "volunteer", **kwargs):
        token = make_access_token([role])
        token.claims["sub"] = f"mcp-{role}"
        with patch.object(mcp_base_module, "get_access_token", return_value=token):
            return await getattr(backend, tool)(*args, **kwargs)

    return call


async def _ok(response):
    assert response.status_code < 300, response.text
    return response.json()


async def _book(client, event: dict, name: str, guest_count: int, *, bottles: int = 0, **update) -> str:
    person = await _ok(await client.post("/api/people", json={"name": name}))
    items = [{"product_id": "champ", "quantity": bottles}] if bottles else []
    body = {"person_id": person["id"], "event_id": event["id"], "guest_count": guest_count, "order_items": items}
    registration = await _ok(await client.post("/api/registrations/admin", json=body))
    if update:
        await _ok(await client.put(f"/api/registrations/{registration['id']}", json=update))
    return registration["id"]


async def _deliver(client, registration_id: str, quantity: int) -> None:
    items = [{"product_id": "champ", "delivered_quantity": quantity}]
    await _ok(await client.put(f"/api/volunteer/registrations/{registration_id}", json={"order_items": items}))


@pytest.fixture
async def edition(client, db_session) -> dict:
    """Two events: mixed attendance and straps, partial delivery, a canceled booking with an order, another edition."""
    friday = await _create_event(client, edition_id=EDITION)
    saturday = await _ok(
        await client.post(
            "/api/events",
            json={
                "edition_id": EDITION,
                "title_nl": "Zaterdag",
                "date": "2099-03-22",
                "start_time": "10:00",
                "category": "general",
                "registration_required": True,
            },
        )
    )
    elsewhere = await _create_event(client, edition_id="edition-other", edition_active=False)
    db_session.add(Product(id="champ", event_id=friday["id"], name_nl="Brut", price=30, category="champagne"))
    await db_session.commit()

    layout_id = await _create_layout_prerequisites(client, event_id=friday["id"])
    table_type = await _ok(
        await client.post("/api/table-types", json={**TABLE_TYPE_PAYLOAD, "venue_id": await _create_venue(client)})
    )
    table = await _ok(
        await client.post(
            "/api/tables",
            json={"name": "T1", "x": 0, "y": 0, "table_type_id": table_type["id"], "layout_id": layout_id},
        )
    )

    seated = {"allocations": [{"table_id": table["id"], "guest_count": 4, "exclusive": False}]}
    group = await _book(client, friday, "Group", 4, bottles=3, checked_in=True, strap_issued=True, **seated)
    pair = await _book(client, friday, "Pair", 2, bottles=1, checked_in=True)
    waiting = await _book(client, friday, "Waiting", 3, status="pending")
    canceled = await _book(client, friday, "Canceled", 5, bottles=6)
    await _ok(await client.put(f"/api/registrations/{canceled}", json={"status": "cancelled"}))
    late = await _book(client, saturday, "Late", 1)
    await _book(client, elsewhere, "Elsewhere", 7, checked_in=True, strap_issued=True)
    await _deliver(client, group, 1)
    await _deliver(client, pair, 1)
    return {
        "friday": friday["id"],
        "saturday": saturday["id"],
        "table": table["id"],
        "group": group,
        "waiting": waiting,
        "canceled": canceled,
        "late": late,
    }


async def test_check_in_summary_matches_every_http_count(client, mcp, edition):
    summary = await mcp("get_check_in_summary", EDITION)

    events = summary.pop("events")
    assert summary == {
        "edition_id": EDITION,
        "total_registrations": 4,
        "checked_in_registrations": 2,
        "not_checked_in_registrations": 2,
        "total_guests": 10,
        "checked_in": 6,
        "not_checked_in": 4,
        "straps_issued": 1,
    }
    assert [(event["event_id"], event["total"], event["checked_in"]) for event in events] == [
        (edition["friday"], 9, 6),
        (edition["saturday"], 1, 0),
    ]
    # The entrance progress a volunteer sees, the dashboard and the edition trend.
    assert events == await _ok(await client.get("/api/events/checkin-stats", params={"edition_id": EDITION}))
    dashboard = (await _ok(await client.get("/api/registrations/stats")))["events"]
    assert {(e["event_id"], e["total"], e["checked_in"]) for e in dashboard if e["edition_id"] == EDITION} == {
        (e["event_id"], e["total"], e["checked_in"]) for e in events
    }
    trend = next(e for e in await _ok(await client.get("/api/editions/stats")) if e["edition_id"] == EDITION)
    assert (trend["total_registrations"], trend["total_guests"], trend["total_checked_in"]) == (4, 10, 6)
    # Without an argument the tool reports the current edition.
    assert await mcp("get_check_in_summary") == {**summary, "events": events}


async def test_check_in_summary_of_an_empty_or_unknown_edition(client, mcp):
    await _create_event(client, edition_id=EDITION)

    empty = await mcp("get_check_in_summary", EDITION)

    assert empty["total_registrations"] == empty["total_guests"] == empty["straps_issued"] == 0
    assert empty["events"] == []
    assert await mcp("get_check_in_summary", "nope") == {"message": "Edition 'nope' not found."}


async def test_delivery_summary_matches_the_volunteer_order_lines(client, mcp, edition):
    rows = await _ok(await client.get("/api/volunteer/registrations", params={"event_id": edition["friday"]}))
    lines = [item for row in rows if row["status"] != "cancelled" for item in row["order_items"]]
    assert any(row["status"] == "cancelled" and row["order_items"] for row in rows)

    [product] = (await mcp("get_champagne_delivery_summary", EDITION))["products"]

    assert product["ordered_quantity"] == sum(line["quantity"] for line in lines) == 4
    assert product["delivered_quantity"] == sum(line["delivered_quantity"] for line in lines) == 2
    assert (product["pending_quantity"], product["pending_lines"], product["partially_delivered_lines"]) == (2, 1, 1)
    [table] = (await mcp("get_undelivered_champagne_by_table", EDITION))["tables"]
    assert (table["table_id"], table["pending_quantity"]) == (edition["table"], 2)
    assert table["pending_registration_ids"] == [edition["group"]]


async def test_table_orders_match_the_volunteer_endpoint(client, mcp, edition):
    http = await _ok(await client.get("/api/volunteer/table-orders", params={"table_id": edition["table"]}))
    tool = await mcp("get_table_order_summary", edition["table"])

    def http_row(row):
        return (
            row["id"],
            row["name"],
            row["status"],
            row["guest_count"],
            row["checked_in"],
            [(item["product_id"], item["quantity"], item["delivered_quantity"]) for item in row["order_items"]],
        )

    def tool_row(row):
        return (
            row["registration_id"],
            row["person_name"],
            row["status"],
            row["guest_count"],
            row["checked_in"],
            [(item["product_id"], item["quantity"], item["delivered_quantity"]) for item in row["orders"]],
        )

    assert [tool_row(row) for row in tool["registrations"]] == [http_row(row) for row in http["registrations"]]
    assert tool["registration_count"] == http["count"] == 1
    # Role-specific redaction stays: only an admin gets the person reference.
    assert tool["registrations"][0]["person_id"] is None
    admin = await mcp("get_table_order_summary", edition["table"], role="admin")
    assert admin["registrations"][0]["person_id"]


async def test_order_status_says_that_a_booking_is_canceled(mcp, edition):
    assert (await mcp("get_guest_order_status", edition["canceled"]))["status"] == "cancelled"


# ---------------------------------------------------------------------------
# One write: checking in a booking
# ---------------------------------------------------------------------------


@pytest.fixture
def live_events(monkeypatch) -> list:
    """Every live event a check-in or registration update sends, still inside its transaction."""
    sent: list = []

    for module in (check_in_service, registrations_service):
        send = module.notify_live_event

        async def record(db, event, _send=send):
            sent.append(event)
            await _send(db, event)

        monkeypatch.setattr(module, "notify_live_event", record)
    return sent


async def _audit(db_session, registration_id: str) -> list[AuditEntry]:
    stmt = select(AuditEntry).where(
        AuditEntry.resource_id == registration_id, AuditEntry.action.in_(["check_in", "strap_issued"])
    )
    return list((await db_session.execute(stmt.order_by(AuditEntry.action))).scalars())


async def test_check_in_has_the_same_effects_and_converges_on_retry(client, db_session, mcp, edition, live_events):
    async def over_http(registration_id):
        body = {"checked_in": True, "strap_issued": True}
        return await _ok(await client.put(f"/api/registrations/{registration_id}", json=body))

    async def over_mcp(registration_id):
        return await mcp("check_in", registration_id, role="admin")

    outcomes = []
    for check_in, registration_id in ((over_http, edition["waiting"]), (over_mcp, edition["late"])):
        live_events.clear()
        first = await check_in(registration_id)
        assert first["checked_in"] is first["strap_issued"] is True
        audit = [
            (entry.action, entry.resource_type, entry.details) for entry in await _audit(db_session, registration_id)
        ]
        events = [(event.topic, event.action, event.scope.edition_id) for event in live_events]
        assert {event.scope.registration_id for event in live_events} == {registration_id}

        live_events.clear()
        await check_in(registration_id)
        assert len(await _audit(db_session, registration_id)) == len(audit)
        assert live_events == []
        outcomes.append((audit, events))

    assert outcomes[0] == outcomes[1]
    assert [action for action, _, _ in outcomes[0][0]] == ["check_in", "strap_issued"]
    assert outcomes[0][1]
    assert {entry.actor for entry in await _audit(db_session, edition["late"])} == {"mcp-admin"}


async def test_check_in_of_a_canceled_booking_changes_nothing(client, db_session, mcp, edition, live_events):
    canceled = edition["canceled"]

    volunteer = await client.post(f"/api/volunteer/registrations/{canceled}/check-in", json={})
    admin = await client.put(f"/api/registrations/{canceled}", json={"checked_in": True, "strap_issued": True})
    assert (volunteer.status_code, admin.status_code) == (409, 409)
    with pytest.raises(MCPToolError, match="cancelled"):
        await mcp("check_in", canceled, role="admin")

    await db_session.rollback()
    stored = await db_session.scalar(
        select(Registration).where(Registration.id == canceled).execution_options(populate_existing=True)
    )
    assert (stored.checked_in, stored.strap_issued) == (False, False)
    assert await _audit(db_session, canceled) == []
    assert live_events == []


async def test_denied_roles(volunteer_client, mcp):
    # The administrator's registration update is refused to a volunteer on both sides.
    assert (await volunteer_client.put("/api/registrations/reg", json={"checked_in": True})).status_code == 403
    with pytest.raises(PermissionError):
        await mcp("check_in", "reg")
    # The event-day reads are refused to a signed-in visitor.
    for tool, args in (
        ("get_check_in_summary", ()),
        ("get_champagne_delivery_summary", ()),
        ("get_undelivered_champagne_by_table", ()),
        ("get_table_order_summary", ("table",)),
        ("get_guest_order_status", ("reg",)),
    ):
        with pytest.raises(PermissionError):
            await mcp(tool, *args, role="visitor")


async def test_anonymous_reads_are_refused_over_http(unauth_client):
    for path in ("/api/events/checkin-stats", "/api/volunteer/table-orders", "/api/volunteer/registrations"):
        assert (await unauth_client.get(path)).status_code == 401, path
