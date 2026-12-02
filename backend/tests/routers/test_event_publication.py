"""An event is published or unpublished like other visitor content, under one name (#1816, #1661)."""

import pytest

from tests.helpers import ADMIN_HEADERS, VENUE_PAYLOAD, _create_event, _registration_body

EVENT = {
    "title_nl": "Proeverij",
    "date": "2099-03-21",
    "start_time": "18:00",
    "category": "general",
    "registration_required": True,
}


async def _edition(client) -> str:
    venue = (await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)).json()
    response = await client.post(
        "/api/editions",
        json={"id": "ed-publication", "year": 2099, "month": "march", "venue_id": venue["id"], "is_current": True},
        headers=ADMIN_HEADERS,
    )
    assert response.status_code == 201
    return "ed-publication"


async def _add_event(client, edition_id: str, title: str, **fields) -> dict:
    response = await client.post(
        "/api/events", json={**EVENT, "edition_id": edition_id, "title_nl": title, **fields}, headers=ADMIN_HEADERS
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.anyio
async def test_the_old_active_name_is_refused_and_events_say_published(client):
    edition_id = await _edition(client)

    refused = await client.post(
        "/api/events", json={**EVENT, "edition_id": edition_id, "active": False}, headers=ADMIN_HEADERS
    )
    assert refused.status_code == 422

    event = await _add_event(client, edition_id, "Nieuw")
    assert event["published"] is True and "active" not in event
    refused = await client.put(f"/api/events/{event['id']}", json={"active": False}, headers=ADMIN_HEADERS)
    assert refused.status_code == 422

    listed = (await client.get("/api/events", headers=ADMIN_HEADERS)).json()
    assert all("published" in row and "active" not in row for row in listed)


@pytest.mark.anyio
async def test_visitors_see_and_book_exactly_the_published_events(client):
    """The visible and bookable events are the published ones, as they were when the flag was named ``active``."""
    edition_id = await _edition(client)
    shown = await _add_event(client, edition_id, "Zichtbaar")
    hidden = await _add_event(client, edition_id, "Verborgen", published=False)
    staff = await _add_event(client, edition_id, "Personeel", volunteers_only=True)

    edition = (await client.get("/api/editions/active")).json()
    assert {event["id"] for event in edition["events"]} == {shown["id"], staff["id"]}
    assert all(event["published"] is True and "active" not in event for event in edition["events"])

    booked = await client.post("/api/registrations", json=_registration_body(shown))
    assert booked.status_code == 201, booked.text
    refused = await client.post("/api/registrations", json=_registration_body(hidden))
    assert refused.status_code == 400
    assert refused.json()["detail"] == "Registrations are not available for this event."

    # An admin still lists every event, and can filter on the flag.
    everything = {row["id"] for row in (await client.get("/api/events", headers=ADMIN_HEADERS)).json()}
    assert everything == {shown["id"], hidden["id"], staff["id"]}
    for flag, expected in (("true", {shown["id"], staff["id"]}), ("false", {hidden["id"]})):
        rows = (await client.get("/api/events", params={"published": flag}, headers=ADMIN_HEADERS)).json()
        assert {row["id"] for row in rows} == expected


@pytest.mark.anyio
async def test_unpublishing_and_republishing_an_event_changes_what_visitors_see_and_book(client):
    event = await _create_event(client, title="Aan en uit")
    path = f"/api/events/{event['id']}"

    unpublished = await client.put(path, json={"published": False}, headers=ADMIN_HEADERS)
    assert unpublished.status_code == 200 and unpublished.json()["published"] is False
    assert (await client.put(path, json={"published": False}, headers=ADMIN_HEADERS)).json()["published"] is False
    # The edition has no published event left, so it is not offered to visitors at all.
    assert (await client.get("/api/editions/active")).status_code == 404
    assert (await client.post("/api/registrations", json=_registration_body(event))).status_code == 400

    published = await client.put(path, json={"published": True}, headers=ADMIN_HEADERS)
    assert published.json()["published"] is True
    assert [e["id"] for e in (await client.get("/api/editions/active")).json()["events"]] == [event["id"]]
    assert (await client.post("/api/registrations", json=_registration_body(event))).status_code == 201
