"""Archive and restore for venues, rooms, table types, organizations and stamp card types (#1797, #1661)."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import AuditEntry
from tests.helpers import ADMIN_HEADERS, ROOM_PAYLOAD, TABLE_TYPE_PAYLOAD, VENUE_PAYLOAD

STAMP_TYPE = {"name_nl": "Ruilbeurs", "box_count": 2, "reward_label_nl": "Een fles"}


async def _venue(client) -> dict:
    r = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    assert r.status_code == 201, r.text
    return r.json()


async def _room(client) -> dict:
    venue = await _venue(client)
    r = await client.post("/api/rooms", json={**ROOM_PAYLOAD, "venue_id": venue["id"]}, headers=ADMIN_HEADERS)
    assert r.status_code == 201, r.text
    return r.json()


async def _table_type(client) -> dict:
    venue = await _venue(client)
    r = await client.post(
        "/api/table-types", json={**TABLE_TYPE_PAYLOAD, "venue_id": venue["id"]}, headers=ADMIN_HEADERS
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _organization(client) -> dict:
    r = await client.post("/api/organizations", json={"name": "Bollinger", "type": "producer"}, headers=ADMIN_HEADERS)
    assert r.status_code == 201, r.text
    return r.json()


async def _stamp_type(client) -> dict:
    r = await client.post("/api/stamp-cards/types", json=STAMP_TYPE, headers=ADMIN_HEADERS)
    assert r.status_code == 201, r.text
    return r.json()


ENTITIES = [
    pytest.param(_venue, "/api/venues", "venue", id="venue"),
    pytest.param(_room, "/api/rooms", "room", id="room"),
    pytest.param(_table_type, "/api/table-types", "table_type", id="table-type"),
    pytest.param(_organization, "/api/organizations", "organization", id="organization"),
    pytest.param(_stamp_type, "/api/stamp-cards/types", "stamp_card_type", id="stamp-card-type"),
]


@pytest.mark.anyio
@pytest.mark.parametrize(("create", "base", "resource"), ENTITIES)
async def test_archive_and_restore_are_convergent(client, db_session, create, base, resource):
    row = await create(client)
    url = f"{base}/{row['id']}"
    assert row["archived_at"] is None
    assert "active" not in row

    archived = await client.post(f"{url}/archive", headers=ADMIN_HEADERS)
    assert archived.status_code == 200, archived.text
    first = archived.json()["archived_at"]
    assert first is not None

    # A repeat keeps the first archive time and writes no second audit entry.
    again = await client.post(f"{url}/archive", headers=ADMIN_HEADERS)
    assert again.status_code == 200
    assert again.json()["archived_at"] == first

    restored = await client.post(f"{url}/restore", headers=ADMIN_HEADERS)
    assert restored.status_code == 200
    assert restored.json()["archived_at"] is None
    assert (await client.post(f"{url}/restore", headers=ADMIN_HEADERS)).json()["archived_at"] is None

    actions = (
        await db_session.scalars(
            select(AuditEntry.action).where(
                AuditEntry.resource_type == resource, AuditEntry.resource_id == str(row["id"])
            )
        )
    ).all()
    assert actions.count(f"{resource}_archived") == 1
    assert actions.count(f"{resource}_restored") == 1


@pytest.mark.anyio
@pytest.mark.parametrize(("create", "base", "resource"), ENTITIES)
async def test_archiving_an_unknown_row_is_not_found(client, create, base, resource):
    missing = "999999" if resource == "organization" else "missing"
    assert (await client.post(f"{base}/{missing}/archive", headers=ADMIN_HEADERS)).status_code == 404
    assert (await client.post(f"{base}/{missing}/restore", headers=ADMIN_HEADERS)).status_code == 404


@pytest.mark.anyio
@pytest.mark.parametrize(("create", "base", "resource"), ENTITIES)
async def test_archiving_needs_the_admin_role(unauth_client, create, base, resource):
    missing = "999999" if resource == "organization" else "missing"
    assert (await unauth_client.post(f"{base}/{missing}/archive")).status_code in (401, 403)
    assert (await unauth_client.post(f"{base}/{missing}/restore")).status_code in (401, 403)


@pytest.mark.anyio
async def test_updating_an_archived_row_keeps_it_archived(client):
    venue = await _venue(client)
    await client.post(f"/api/venues/{venue['id']}/archive", headers=ADMIN_HEADERS)
    updated = await client.put(f"/api/venues/{venue['id']}", json={"city": "Gent"}, headers=ADMIN_HEADERS)
    assert updated.json()["city"] == "Gent"
    assert updated.json()["archived_at"] is not None


@pytest.mark.anyio
async def test_the_active_flag_is_no_longer_accepted(client):
    organization = await _organization(client)
    for body in ({"active": False}, {"archived_at": None}):
        r = await client.put(f"/api/organizations/{organization['id']}", json=body, headers=ADMIN_HEADERS)
        assert r.status_code == 422
    r = await client.post("/api/stamp-cards/types", json={**STAMP_TYPE, "active": False}, headers=ADMIN_HEADERS)
    assert r.status_code == 422


@pytest.mark.anyio
async def test_an_archived_stamp_card_type_cannot_be_selected_for_new_cards(client):
    card_type = await _stamp_type(client)
    await client.post(f"/api/stamp-cards/types/{card_type['id']}/archive", headers=ADMIN_HEADERS)
    r = await client.put("/api/settings", json={"stamp_card_type_id": card_type["id"]}, headers=ADMIN_HEADERS)
    assert (r.status_code, r.json()["code"]) == (409, "stamp_card_type_unavailable")
    await client.post(f"/api/stamp-cards/types/{card_type['id']}/restore", headers=ADMIN_HEADERS)
    r = await client.put("/api/settings", json={"stamp_card_type_id": card_type["id"]}, headers=ADMIN_HEADERS)
    assert r.status_code == 200, r.text
