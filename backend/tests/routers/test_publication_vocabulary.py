"""Publication and the current edition have one name each across the API (#1798, #1661)."""

import pytest

from tests.helpers import ADMIN_HEADERS, VENUE_PAYLOAD

FAQ = {"question_nl": "Waar gaat het over?", "answer_nl": "Een viering van champagne."}


@pytest.mark.anyio
async def test_the_old_active_flag_is_refused_on_published_content_and_editions(client):
    assert (await client.post("/api/faq", json={**FAQ, "active": False}, headers=ADMIN_HEADERS)).status_code == 422
    assert (
        await client.post("/api/announcements", json={"text_nl": "Nieuws", "active": True}, headers=ADMIN_HEADERS)
    ).status_code == 422
    venue = (await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)).json()
    edition = {"id": "ed-vocab", "year": 2099, "month": "march", "venue_id": venue["id"]}
    assert (
        await client.post("/api/editions", json={**edition, "active": True}, headers=ADMIN_HEADERS)
    ).status_code == 422


@pytest.mark.anyio
async def test_a_faq_item_is_published_by_default_and_unpublishing_hides_it_from_visitors(client):
    item = (await client.post("/api/faq", json=FAQ, headers=ADMIN_HEADERS)).json()
    assert item["published"] is True and "active" not in item
    assert [row["id"] for row in (await client.get("/api/faq/active")).json()] == [item["id"]]

    await client.put(f"/api/faq/{item['id']}", json={"published": False}, headers=ADMIN_HEADERS)
    assert (await client.get("/api/faq/active")).json() == []
    assert [row["id"] for row in (await client.get("/api/faq", headers=ADMIN_HEADERS)).json()] == [item["id"]]

    await client.put(f"/api/faq/{item['id']}", json={"published": True}, headers=ADMIN_HEADERS)
    assert [row["id"] for row in (await client.get("/api/faq/active")).json()] == [item["id"]]


@pytest.mark.anyio
async def test_an_announcement_records_its_last_publication_and_the_flag_decides_visibility(client):
    created = (await client.post("/api/announcements", json={"text_nl": "Nieuws"}, headers=ADMIN_HEADERS)).json()
    assert created["published"] is False and created["published_at"] is None

    first = (
        await client.put(f"/api/announcements/{created['id']}", json={"published": True}, headers=ADMIN_HEADERS)
    ).json()
    assert first["published"] is True and first["published_at"] is not None
    assert [row["id"] for row in (await client.get("/api/announcements/active")).json()] == [created["id"]]

    # Unpublishing hides it and keeps the record of the last publication; it is not a second flag.
    off = (
        await client.put(f"/api/announcements/{created['id']}", json={"published": False}, headers=ADMIN_HEADERS)
    ).json()
    assert off["published"] is False and off["published_at"] == first["published_at"]
    assert (await client.get("/api/announcements/active")).json() == []

    again = (
        await client.put(f"/api/announcements/{created['id']}", json={"published": True}, headers=ADMIN_HEADERS)
    ).json()
    assert again["published_at"] >= first["published_at"]


@pytest.mark.anyio
async def test_making_an_edition_current_supersedes_the_previous_one_of_its_type(client):
    venue = (await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)).json()
    for edition_id in ("ed-vocab-a", "ed-vocab-b"):
        response = await client.post(
            "/api/editions",
            json={"id": edition_id, "year": 2099, "month": "march", "venue_id": venue["id"], "edition_type": "bourse"},
            headers=ADMIN_HEADERS,
        )
        assert response.status_code == 201, response.text
        assert response.json()["is_current"] is True and "active" not in response.json()
    first = (await client.get("/api/editions/ed-vocab-a", headers=ADMIN_HEADERS)).json()
    assert first["is_current"] is False
