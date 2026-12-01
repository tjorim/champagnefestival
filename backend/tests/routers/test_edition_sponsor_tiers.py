"""Roles, sponsor order and tiers on an edition's lineup entries (#1226, #1654)."""

from __future__ import annotations

import pytest

from tests.helpers import ADMIN_HEADERS, VENUE_PAYLOAD


async def _organization(client, name: str, org_type: str) -> int:
    response = await client.post("/api/organizations", json={"name": name, "type": org_type}, headers=ADMIN_HEADERS)
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _venue(client) -> str:
    response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    return response.json()["id"]


async def _lineup(client) -> dict[str, int]:
    return {
        "zeta": await _organization(client, "Zeta", "sponsor"),
        "alpha": await _organization(client, "Alpha", "sponsor"),
        "mid": await _organization(client, "Mid", "sponsor"),
        "late": await _organization(client, "Late", "sponsor"),
        "producer_b": await _organization(client, "Bollinger", "producer"),
        "producer_a": await _organization(client, "Ayala", "producer"),
    }


def _names(items: list[dict]) -> list[str]:
    return [item["name"] for item in items]


def _entry(organization_id: int, role: str, tier: str | None = None) -> dict:
    return {"organization_id": organization_id, "role": role, "sponsor_tier": tier}


def _positions(edition: dict) -> list[tuple[int, int]]:
    return [(entry["organization_id"], entry["position"]) for entry in edition["lineup"]]


@pytest.mark.anyio
async def test_sponsors_follow_the_lineup_order_without_tiers(client):
    venue_id = await _venue(client)
    ids = await _lineup(client)
    lineup = [
        _entry(ids["zeta"], "sponsor"),
        _entry(ids["producer_b"], "producer"),
        _entry(ids["alpha"], "sponsor"),
        _entry(ids["mid"], "sponsor"),
        _entry(ids["producer_a"], "producer"),
    ]
    created = await client.post(
        "/api/editions",
        json={"id": "tiers-order", "year": 2099, "month": "march", "venue_id": venue_id, "lineup": lineup},
        headers=ADMIN_HEADERS,
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["lineup"] == [{**entry, "position": index} for index, entry in enumerate(lineup)]
    assert _names(body["sponsors"]) == ["Zeta", "Alpha", "Mid"]
    assert _names(body["producers"]) == ["Bollinger", "Ayala"]
    assert all(sponsor["sponsor_tier"] is None for sponsor in body["sponsors"])


@pytest.mark.anyio
async def test_tiered_sponsors_are_grouped_by_tier_then_lineup_order(client):
    venue_id = await _venue(client)
    ids = await _lineup(client)
    response = await client.post(
        "/api/editions",
        json={
            "id": "tiers-grouped",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "lineup": [
                _entry(ids["zeta"], "sponsor", "supporter"),
                _entry(ids["alpha"], "sponsor", "main"),
                _entry(ids["mid"], "sponsor", "supporter"),
                # "Late" stays untiered and goes last.
                _entry(ids["late"], "sponsor"),
            ],
        },
        headers=ADMIN_HEADERS,
    )
    assert response.status_code == 201, response.text
    sponsors = response.json()["sponsors"]
    assert [(s["name"], s["sponsor_tier"]) for s in sponsors] == [
        ("Alpha", "main"),
        ("Zeta", "supporter"),
        ("Mid", "supporter"),
        ("Late", None),
    ]


@pytest.mark.anyio
async def test_public_endpoint_returns_the_tiered_order(client):
    venue_id = await _venue(client)
    ids = await _lineup(client)
    await client.post(
        "/api/editions",
        json={
            "id": "tiers-public",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "lineup": [
                _entry(ids["zeta"], "sponsor", "partner"),
                _entry(ids["alpha"], "sponsor", "main"),
                _entry(ids["producer_b"], "producer"),
                _entry(ids["producer_a"], "producer"),
            ],
        },
        headers=ADMIN_HEADERS,
    )
    await client.post(
        "/api/events",
        json={
            "edition_id": "tiers-public",
            "title_nl": "Sunday",
            "date": "2099-03-22",
            "start_time": "14:00",
            "end_time": "18:00",
            "category": "general",
            "registration_required": False,
            "active": True,
        },
        headers=ADMIN_HEADERS,
    )
    data = (await client.get("/api/editions/active")).json()
    assert [(s["name"], s["sponsor_tier"]) for s in data["sponsors"]] == [("Alpha", "main"), ("Zeta", "partner")]
    # Producers keep the lineup order; the public site sorts them itself.
    assert _names(data["producers"]) == ["Bollinger", "Ayala"]
    assert "lineup" not in data


@pytest.mark.anyio
async def test_the_entry_decides_the_display_not_the_organization_type(client):
    """A producer that sponsors this edition is a sponsor here; a sponsor can also be a producer (#1654)."""
    venue_id = await _venue(client)
    ids = await _lineup(client)
    response = await client.post(
        "/api/editions",
        json={
            "id": "roles-per-edition",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "lineup": [
                _entry(ids["producer_b"], "sponsor", "main"),
                _entry(ids["alpha"], "producer"),
            ],
        },
        headers=ADMIN_HEADERS,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert [(s["name"], s["sponsor_tier"]) for s in body["sponsors"]] == [("Bollinger", "main")]
    assert _names(body["producers"]) == ["Alpha"]


@pytest.mark.anyio
async def test_lineup_entries_are_validated(client):
    venue_id = await _venue(client)
    ids = await _lineup(client)
    base = {"id": "tiers-invalid", "year": 2099, "month": "march", "venue_id": venue_id}

    producer_tier = await client.post(
        "/api/editions",
        json={**base, "lineup": [_entry(ids["producer_a"], "producer", "main")]},
        headers=ADMIN_HEADERS,
    )
    assert producer_tier.status_code == 422
    assert "only be set on the sponsor role" in producer_tier.text

    duplicate = await client.post(
        "/api/editions",
        json={**base, "lineup": [_entry(ids["alpha"], "sponsor"), _entry(ids["alpha"], "producer")]},
        headers=ADMIN_HEADERS,
    )
    assert duplicate.status_code == 422

    unknown_tier = await client.post(
        "/api/editions",
        json={**base, "lineup": [_entry(ids["alpha"], "sponsor", "platinum")]},
        headers=ADMIN_HEADERS,
    )
    assert unknown_tier.status_code == 422

    legacy = await client.post(
        "/api/editions",
        json={**base, "organizations": [ids["alpha"]], "sponsor_tiers": {ids["alpha"]: "main"}},
        headers=ADMIN_HEADERS,
    )
    assert legacy.status_code == 422

    listed = await client.get("/api/editions", headers=ADMIN_HEADERS)
    assert all(edition["id"] != "tiers-invalid" for edition in listed.json())


@pytest.mark.anyio
async def test_reordering_and_retiering_through_update(client):
    venue_id = await _venue(client)
    ids = await _lineup(client)
    await client.post(
        "/api/editions",
        json={
            "id": "tiers-update",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "lineup": [
                _entry(ids["alpha"], "sponsor", "main"),
                _entry(ids["zeta"], "sponsor", "partner"),
                _entry(ids["mid"], "sponsor"),
            ],
        },
        headers=ADMIN_HEADERS,
    )

    # Omitting the lineup keeps the entries.
    untouched = await client.put("/api/editions/tiers-update", json={"active": False}, headers=ADMIN_HEADERS)
    assert _positions(untouched.json()) == [(ids["alpha"], 0), (ids["zeta"], 1), (ids["mid"], 2)]

    # The entries carry the levels, so a reordering states them again.
    reordered = await client.put(
        "/api/editions/tiers-update",
        json={
            "lineup": [
                _entry(ids["mid"], "sponsor"),
                _entry(ids["zeta"], "sponsor", "partner"),
                _entry(ids["alpha"], "sponsor", "main"),
            ]
        },
        headers=ADMIN_HEADERS,
    )
    assert reordered.status_code == 200, reordered.text
    assert _positions(reordered.json()) == [(ids["mid"], 0), (ids["zeta"], 1), (ids["alpha"], 2)]
    assert [(s["name"], s["sponsor_tier"]) for s in reordered.json()["sponsors"]] == [
        ("Alpha", "main"),
        ("Zeta", "partner"),
        ("Mid", None),
    ]

    # Changing a role in place keeps the entry's position and drops a tier that no longer applies.
    reroled = await client.put(
        "/api/editions/tiers-update",
        json={
            "lineup": [
                _entry(ids["mid"], "producer"),
                _entry(ids["zeta"], "sponsor", "supporter"),
                _entry(ids["alpha"], "sponsor"),
            ]
        },
        headers=ADMIN_HEADERS,
    )
    assert reroled.status_code == 200, reroled.text
    assert _names(reroled.json()["producers"]) == ["Mid"]
    assert [(s["name"], s["sponsor_tier"]) for s in reroled.json()["sponsors"]] == [
        ("Zeta", "supporter"),
        ("Alpha", None),
    ]

    # Dropping an entry drops its level; it does not come back when re-added.
    await client.put(
        "/api/editions/tiers-update", json={"lineup": [_entry(ids["zeta"], "sponsor")]}, headers=ADMIN_HEADERS
    )
    readded = await client.put(
        "/api/editions/tiers-update",
        json={"lineup": [_entry(ids["zeta"], "sponsor"), _entry(ids["alpha"], "sponsor")]},
        headers=ADMIN_HEADERS,
    )
    assert [(s["name"], s["sponsor_tier"]) for s in readded.json()["sponsors"]] == [("Zeta", None), ("Alpha", None)]

    cleared = await client.put("/api/editions/tiers-update", json={"lineup": []}, headers=ADMIN_HEADERS)
    assert cleared.json()["lineup"] == [] and cleared.json()["sponsors"] == []


@pytest.mark.anyio
async def test_moving_off_festival_clears_the_levels(client):
    venue_id = await _venue(client)
    ids = await _lineup(client)
    await client.post(
        "/api/editions",
        json={
            "id": "tiers-bourse",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "lineup": [_entry(ids["alpha"], "sponsor", "main")],
        },
        headers=ADMIN_HEADERS,
    )
    converted = await client.put("/api/editions/tiers-bourse", json={"edition_type": "bourse"}, headers=ADMIN_HEADERS)
    assert converted.status_code == 200
    assert converted.json()["lineup"] == []
    back = await client.put(
        "/api/editions/tiers-bourse",
        json={"edition_type": "festival", "lineup": [_entry(ids["alpha"], "sponsor")]},
        headers=ADMIN_HEADERS,
    )
    assert back.json()["sponsors"][0]["sponsor_tier"] is None


@pytest.mark.anyio
async def test_deleting_a_sponsor_drops_its_entry(client):
    venue_id = await _venue(client)
    ids = await _lineup(client)
    await client.post(
        "/api/editions",
        json={
            "id": "tiers-delete",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "lineup": [_entry(ids["alpha"], "sponsor", "main"), _entry(ids["zeta"], "sponsor", "partner")],
        },
        headers=ADMIN_HEADERS,
    )
    deleted = await client.delete(f"/api/organizations/{ids['alpha']}", headers=ADMIN_HEADERS)
    assert deleted.status_code == 204, deleted.text
    edition = (await client.get("/api/editions/tiers-delete", headers=ADMIN_HEADERS)).json()
    assert [entry["organization_id"] for entry in edition["lineup"]] == [ids["zeta"]]
    assert [(s["name"], s["sponsor_tier"]) for s in edition["sponsors"]] == [("Zeta", "partner")]


@pytest.mark.anyio
async def test_an_entry_without_sponsor_tier_keeps_the_stored_level_and_null_clears_it(client):
    venue_id = await _venue(client)
    ids = await _lineup(client)
    await client.post(
        "/api/editions",
        json={
            "id": "tiers-omit",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "lineup": [_entry(ids["alpha"], "sponsor", "main"), _entry(ids["zeta"], "sponsor", "partner")],
        },
        headers=ADMIN_HEADERS,
    )
    reordered = await client.put(
        "/api/editions/tiers-omit",
        json={
            "lineup": [
                {"organization_id": ids["zeta"], "role": "sponsor"},
                {"organization_id": ids["alpha"], "role": "sponsor", "sponsor_tier": None},
            ]
        },
        headers=ADMIN_HEADERS,
    )
    assert reordered.status_code == 200, reordered.text
    assert [(entry["organization_id"], entry["sponsor_tier"]) for entry in reordered.json()["lineup"]] == [
        (ids["zeta"], "partner"),
        (ids["alpha"], None),
    ]


@pytest.mark.anyio
async def test_the_lineup_can_be_sent_back_after_an_organization_is_archived(client):
    venue_id = await _venue(client)
    ids = await _lineup(client)
    await client.post(
        "/api/editions",
        json={
            "id": "tiers-archived",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "lineup": [_entry(ids["alpha"], "sponsor", "main"), _entry(ids["producer_a"], "producer")],
        },
        headers=ADMIN_HEADERS,
    )
    archived = await client.put(f"/api/organizations/{ids['alpha']}", json={"active": False}, headers=ADMIN_HEADERS)
    assert archived.status_code == 200, archived.text
    edition = (await client.get("/api/editions/tiers-archived", headers=ADMIN_HEADERS)).json()
    assert [entry["organization_id"] for entry in edition["lineup"]] == [ids["alpha"], ids["producer_a"]]

    resent = await client.put("/api/editions/tiers-archived", json={"lineup": edition["lineup"]}, headers=ADMIN_HEADERS)
    assert resent.status_code == 422  # the response adds `position`, which is not a request field
    resent = await client.put(
        "/api/editions/tiers-archived",
        json={"lineup": [{k: v for k, v in entry.items() if k != "position"} for entry in edition["lineup"]]},
        headers=ADMIN_HEADERS,
    )
    assert resent.status_code == 200, resent.text

    # A new archived organization still cannot join.
    other = await client.put(f"/api/organizations/{ids['zeta']}", json={"active": False}, headers=ADMIN_HEADERS)
    assert other.status_code == 200
    rejected = await client.put(
        "/api/editions/tiers-archived",
        json={"lineup": [*edition["lineup"][:0], _entry(ids["zeta"], "sponsor")]},
        headers=ADMIN_HEADERS,
    )
    assert rejected.status_code == 400


@pytest.mark.anyio
async def test_a_sponsor_changing_role_without_a_tier_key_loses_its_stored_level(client, db_session):
    from sqlalchemy import select

    from app.models import EditionOrganization

    venue_id = await _venue(client)
    ids = await _lineup(client)
    await client.post(
        "/api/editions",
        json={
            "id": "tiers-role-change",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "lineup": [_entry(ids["alpha"], "sponsor", "main")],
        },
        headers=ADMIN_HEADERS,
    )
    changed = await client.put(
        "/api/editions/tiers-role-change",
        json={"lineup": [{"organization_id": ids["alpha"], "role": "producer"}]},
        headers=ADMIN_HEADERS,
    )
    assert changed.status_code == 200, changed.text
    back = await client.put(
        "/api/editions/tiers-role-change",
        json={"lineup": [{"organization_id": ids["alpha"], "role": "sponsor"}]},
        headers=ADMIN_HEADERS,
    )
    assert back.json()["lineup"][0]["sponsor_tier"] is None
    # The stored row, not only the response, must have lost the level in between.
    stored = await db_session.scalar(select(EditionOrganization.sponsor_tier))
    assert stored is None
