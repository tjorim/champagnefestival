"""An organization's type is only a default: the lineup entry owns its role in an edition (#1654)."""

from __future__ import annotations

import pytest

from tests.helpers import ADMIN_HEADERS, VENUE_PAYLOAD


async def _linked_producer(client) -> int:
    r = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    venue_id = r.json()["id"]
    r = await client.post("/api/organizations", json={"name": "Bollinger", "type": "producer"}, headers=ADMIN_HEADERS)
    producer_id = r.json()["id"]
    r = await client.post(
        "/api/editions",
        json={
            "id": "2026",
            "year": 2026,
            "month": "march",
            "venue_id": venue_id,
            "lineup": [{"organization_id": producer_id, "role": "producer"}],
            "is_current": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201, r.text
    return producer_id


@pytest.mark.anyio
@pytest.mark.parametrize("new_type", ["vendor", "sponsor"])
async def test_retyping_a_lineup_member_does_not_change_its_role(client, new_type):
    producer_id = await _linked_producer(client)

    r = await client.put(f"/api/organizations/{producer_id}", json={"type": new_type}, headers=ADMIN_HEADERS)
    assert r.status_code == 200, r.text
    assert r.json()["type"] == new_type

    edition = (await client.get("/api/editions/2026", headers=ADMIN_HEADERS)).json()
    assert [item["id"] for item in edition["producers"]] == [producer_id]
    assert edition["sponsors"] == [] and edition["vendors"] == []
    assert edition["lineup"] == [
        {"organization_id": producer_id, "role": "producer", "sponsor_tier": None, "position": 0}
    ]
