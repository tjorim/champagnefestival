"""Tests for the editions API (public active endpoint and admin edition management)."""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models import AuditEntry, Edition
from app.services.editions_service import commit_or_conflict
from tests.helpers import ADMIN_HEADERS, VENUE_PAYLOAD, _create_event, _post_registration


@pytest.mark.anyio
async def test_active_edition_not_found(client):
    r = await client.get("/api/editions/active")
    assert r.status_code == 404


@pytest.mark.anyio
async def test_active_edition_returns_404_when_only_past_editions_exist(client):
    venue_response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    assert venue_response.status_code == 201
    venue_id = venue_response.json()["id"]

    edition_response = await client.post(
        "/api/editions",
        json={
            "id": "edition-past-only",
            "year": 2020,
            "month": "march",
            "venue_id": venue_id,
            "is_current": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert edition_response.status_code == 201

    event_response = await client.post(
        "/api/events",
        json={
            "edition_id": "edition-past-only",
            "title_nl": "Past Event",
            "date": "2020-03-20",
            "start_time": "18:00",
            "end_time": "22:00",
            "category": "general",
            "registration_required": False,
            "published": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert event_response.status_code == 201

    response = await client.get("/api/editions/active")

    assert response.status_code == 404
    assert response.json()["detail"] == "No active or upcoming editions found."


@pytest.mark.anyio
async def test_active_edition_returns_embedded_venue_and_organizations(client):
    # Create venue
    r = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    venue_id = r.json()["id"]

    # Create a producer and a sponsor
    r = await client.post(
        "/api/organizations",
        json={
            "name": "Bollinger",
            "type": "producer",
            "description_nl": "Champagnehuis",
            "description_fr": "Maison de champagne",
            "description_en": "Champagne house",
        },
        headers=ADMIN_HEADERS,
    )
    producer_id = r.json()["id"]
    r = await client.post(
        "/api/organizations",
        json={"name": "Acme", "type": "sponsor"},
        headers=ADMIN_HEADERS,
    )
    sponsor_id = r.json()["id"]

    # Create active edition
    r = await client.post(
        "/api/editions",
        json={
            "id": "2026",
            "year": 2026,
            "month": "march",
            "venue_id": venue_id,
            "lineup": [
                {"organization_id": producer_id, "role": "producer"},
                {"organization_id": sponsor_id, "role": "sponsor"},
            ],
            "is_current": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201

    # Add a far-future event so the edition is considered "upcoming" by the active endpoint
    r = await client.post(
        "/api/events",
        json={
            "edition_id": "2026",
            "title_nl": "Sunday",
            "date": "2099-03-22",
            "start_time": "14:00",
            "end_time": "18:00",
            "category": "general",
            "registration_required": False,
            "published": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201

    # Public endpoint — no auth required
    r = await client.get("/api/editions/active")
    assert r.status_code == 200
    data = r.json()
    assert data["id"] == "2026"
    assert data["dates"] == ["2099-03-22"]
    assert data["venue"]["name"] == "Test Venue"
    assert len(data["producers"]) == 1
    assert data["producers"][0]["name"] == "Bollinger"
    assert data["producers"][0]["description_nl"] == "Champagnehuis"
    assert data["producers"][0]["description_fr"] == "Maison de champagne"
    assert data["producers"][0]["description_en"] == "Champagne house"
    assert len(data["sponsors"]) == 1
    assert data["sponsors"][0]["name"] == "Acme"


@pytest.mark.anyio
async def test_active_edition_includes_dates_derived_from_events(client):
    event = await _create_event(client, edition_id="edition-with-dates")

    r = await client.get("/api/editions/active")
    assert r.status_code == 200
    data = r.json()
    assert data["id"] == "edition-with-dates"
    assert data["dates"] == [event["date"]]


@pytest.mark.anyio
async def test_active_edition_dates_are_unique_when_multiple_events_share_a_day(client):
    venue_response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    assert venue_response.status_code == 201
    venue_id = venue_response.json()["id"]

    edition_response = await client.post(
        "/api/editions",
        json={
            "id": "edition-multi-day",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "is_current": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert edition_response.status_code == 201

    for payload in [
        {
            "edition_id": "edition-multi-day",
            "title_nl": "Friday Tasting",
            "date": "2099-03-21",
            "start_time": "17:00",
            "end_time": "18:00",
            "category": "general",
            "registration_required": False,
            "published": True,
        },
        {
            "edition_id": "edition-multi-day",
            "title_nl": "Friday VIP",
            "date": "2099-03-21",
            "start_time": "19:00",
            "end_time": "20:00",
            "category": "general",
            "registration_required": True,
            "published": True,
        },
        {
            "edition_id": "edition-multi-day",
            "title_nl": "Saturday Party",
            "date": "2099-03-22",
            "start_time": "20:00",
            "end_time": "22:00",
            "category": "general",
            "registration_required": False,
            "published": True,
        },
    ]:
        event_response = await client.post("/api/events", json=payload, headers=ADMIN_HEADERS)
        assert event_response.status_code == 201

    r = await client.get("/api/editions/active")
    assert r.status_code == 200
    data = r.json()
    assert data["id"] == "edition-multi-day"
    assert data["dates"] == ["2099-03-21", "2099-03-22"]
    assert [event["title"] for event in data["events"]] == [
        "Friday Tasting",
        "Friday VIP",
        "Saturday Party",
    ]


@pytest.mark.anyio
async def test_active_edition_type_filter_excludes_nearer_community_editions(client):
    """A nearer-ending Bourse or capsule-exchange edition must never stand in for the
    active festival when a festival-specific caller filters by `edition_type=festival`.
    """
    venue_response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    assert venue_response.status_code == 201
    venue_id = venue_response.json()["id"]

    editions = [
        ("edition-bourse-nearest", "bourse", "2099-01-10"),
        ("edition-capsule-exchange-mid", "capsule_exchange", "2099-02-15"),
        ("edition-festival-farthest", "festival", "2099-03-21"),
    ]
    for edition_id, edition_type, event_date in editions:
        edition_response = await client.post(
            "/api/editions",
            json={
                "id": edition_id,
                "year": 2099,
                "month": "march",
                "venue_id": venue_id,
                "edition_type": edition_type,
                "is_current": True,
            },
            headers=ADMIN_HEADERS,
        )
        assert edition_response.status_code == 201

        event_response = await client.post(
            "/api/events",
            json={
                "edition_id": edition_id,
                "title_nl": f"{edition_type} event",
                "date": event_date,
                "start_time": "18:00",
                "end_time": "22:00",
                "category": "general",
                "registration_required": False,
                "published": True,
            },
            headers=ADMIN_HEADERS,
        )
        assert event_response.status_code == 201

    # Filtered: the festival edition wins even though it ends latest.
    festival_response = await client.get("/api/editions/active", params={"edition_type": "festival"})
    assert festival_response.status_code == 200
    assert festival_response.json()["id"] == "edition-festival-farthest"

    # Unfiltered: the nearest-ending edition (regardless of type) wins — this is the
    # ambiguous default that festival-specific callers must avoid by filtering explicitly.
    unfiltered_response = await client.get("/api/editions/active")
    assert unfiltered_response.status_code == 200
    assert unfiltered_response.json()["id"] == "edition-bourse-nearest"

    # Other types remain independently selectable.
    bourse_response = await client.get("/api/editions/active", params={"edition_type": "bourse"})
    assert bourse_response.status_code == 200
    assert bourse_response.json()["id"] == "edition-bourse-nearest"

    capsule_response = await client.get("/api/editions/active", params={"edition_type": "capsule_exchange"})
    assert capsule_response.status_code == 200
    assert capsule_response.json()["id"] == "edition-capsule-exchange-mid"


@pytest.mark.anyio
async def test_standalone_event_can_move_within_same_single_day(client):
    venue_response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    assert venue_response.status_code == 201
    venue_id = venue_response.json()["id"]

    edition_response = await client.post(
        "/api/editions",
        json={
            "id": "edition-bourse-single-day",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "edition_type": "bourse",
            "is_current": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert edition_response.status_code == 201

    event_response = await client.post(
        "/api/events",
        json={
            "edition_id": "edition-bourse-single-day",
            "title_nl": "Bourse Opening",
            "date": "2099-03-21",
            "start_time": "10:00",
            "end_time": "11:00",
            "category": "exchange",
            "registration_required": False,
            "published": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert event_response.status_code == 201
    event_id = event_response.json()["id"]

    update_response = await client.put(
        f"/api/events/{event_id}",
        json={"date": "2099-03-21", "title_en": "Bourse Opening Updated"},
        headers=ADMIN_HEADERS,
    )

    assert update_response.status_code == 200
    assert update_response.json()["date"] == "2099-03-21"


@pytest.mark.anyio
async def test_community_edition_upcoming_lists_every_active_event_in_time_order(client):
    """Off-festival editions may hold multiple same-day events; the public payload lists every

    published one in date/time order, and excludes unpublished (draft/cancelled) events entirely.
    """
    venue_response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    assert venue_response.status_code == 201
    venue_id = venue_response.json()["id"]

    edition_response = await client.post(
        "/api/editions",
        json={
            "id": "edition-bourse-multi-event",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "edition_type": "bourse",
            "is_current": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert edition_response.status_code == 201

    # Created out of chronological order to prove ordering is by time, not insertion order.
    for payload in [
        {
            "edition_id": "edition-bourse-multi-event",
            "title_nl": "Bourse Auction",
            "date": "2099-03-21",
            "start_time": "15:00",
            "category": "exchange",
            "registration_required": False,
            "published": True,
        },
        {
            "edition_id": "edition-bourse-multi-event",
            "title_nl": "Bourse Opening",
            "date": "2099-03-21",
            "start_time": "10:00",
            "category": "exchange",
            "registration_required": False,
            "published": True,
        },
        {
            "edition_id": "edition-bourse-multi-event",
            "title_nl": "Draft Tasting",
            "date": "2099-03-21",
            "start_time": "12:00",
            "category": "exchange",
            "registration_required": False,
            "published": False,
        },
    ]:
        event_response = await client.post("/api/events", json=payload, headers=ADMIN_HEADERS)
        assert event_response.status_code == 201

    r = await client.get("/api/editions/upcoming", params={"edition_type": "bourse"})
    assert r.status_code == 200
    edition = next(e for e in r.json() if e["id"] == "edition-bourse-multi-event")
    assert [event["title"] for event in edition["events"]] == [
        "Bourse Opening",
        "Bourse Auction",
    ]


@pytest.mark.anyio
async def test_inactive_event_does_not_keep_finished_edition_upcoming(client):
    """An edition whose only future event is unpublished must not be reported as active/upcoming."""
    venue_response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    assert venue_response.status_code == 201
    venue_id = venue_response.json()["id"]

    edition_response = await client.post(
        "/api/editions",
        json={
            "id": "edition-only-inactive-future",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "is_current": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert edition_response.status_code == 201

    event_response = await client.post(
        "/api/events",
        json={
            "edition_id": "edition-only-inactive-future",
            "title_nl": "Draft Sunday",
            "date": "2099-03-22",
            "start_time": "14:00",
            "category": "general",
            "registration_required": False,
            "published": False,
        },
        headers=ADMIN_HEADERS,
    )
    assert event_response.status_code == 201

    active_response = await client.get("/api/editions/active")
    assert active_response.status_code == 404

    upcoming_response = await client.get("/api/editions/upcoming")
    assert upcoming_response.status_code == 200
    assert all(edition["id"] != "edition-only-inactive-future" for edition in upcoming_response.json())


@pytest.mark.anyio
async def test_inactive_events_excluded_from_active_edition_response(client):
    """A mix of published and unpublished events on the same edition: only the published one is returned."""
    venue_response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    assert venue_response.status_code == 201
    venue_id = venue_response.json()["id"]

    edition_response = await client.post(
        "/api/editions",
        json={
            "id": "edition-mixed-active",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "is_current": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert edition_response.status_code == 201

    for payload in [
        {
            "edition_id": "edition-mixed-active",
            "title_nl": "Draft Preview",
            "date": "2099-03-20",
            "start_time": "10:00",
            "category": "general",
            "registration_required": False,
            "published": False,
        },
        {
            "edition_id": "edition-mixed-active",
            "title_nl": "Published Gala",
            "date": "2099-03-21",
            "start_time": "18:00",
            "category": "general",
            "registration_required": False,
            "published": True,
        },
    ]:
        event_response = await client.post("/api/events", json=payload, headers=ADMIN_HEADERS)
        assert event_response.status_code == 201

    active_response = await client.get("/api/editions/active")
    assert active_response.status_code == 200
    data = active_response.json()
    assert data["id"] == "edition-mixed-active"
    assert [event["title"] for event in data["events"]] == ["Published Gala"]
    assert data["dates"] == ["2099-03-21"]

    admin_response = await client.get(f"/api/editions/{data['id']}", headers=ADMIN_HEADERS)
    assert admin_response.status_code == 200
    admin_data = admin_response.json()
    assert [event["title"] for event in admin_data["events"]] == ["Draft Preview", "Published Gala"]
    assert admin_data["dates"] == ["2099-03-20", "2099-03-21"]


@pytest.mark.anyio
async def test_active_edition_product_disclosure_by_purchasable(client):
    """The unauthenticated /api/editions/active response (#1020): a
    purchasable product is selectable and exposes no admin-only stock data;
    a hidden (purchasable=False) product never appears at all, and its id
    is stripped from a purchasable sibling's public `inclusions` array too —
    a hidden product's id never reaches an unauthenticated caller even as a
    bare bundle-target reference."""
    event = await _create_event(client)

    r = await client.post(
        "/api/products",
        json={
            "event_id": event["id"],
            "name_nl": "Hidden Supply",
            "price": "10.00",
            "category": "champagne",
            "purchasable": False,
            "description_nl": "Hidden Supply description",
        },
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201, r.text
    hidden = r.json()

    r = await client.post(
        "/api/products",
        json={
            "event_id": event["id"],
            "name_nl": "Purchasable Bottle",
            "price": "10.00",
            "category": "champagne",
            "purchasable": True,
            "description_nl": "Purchasable Bottle description",
            "inclusions": [{"product_id": hidden["id"], "quantity": 1, "per_quantity": 1, "rounding": "down"}],
        },
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201, r.text
    purchasable = r.json()

    r = await client.get("/api/editions/active")
    assert r.status_code == 200
    public_products = {p["id"]: p for p in r.json()["events"][0]["products"]}

    assert purchasable["id"] in public_products
    assert hidden["id"] not in public_products

    purchasable_public = public_products[purchasable["id"]]
    assert purchasable_public["purchasable"] is True
    assert purchasable_public["name"] == "Purchasable Bottle"
    assert "stock" not in purchasable_public
    assert purchasable_public["inclusions"] == []


# ---------------------------------------------------------------------------
# GET /api/editions/upcoming — public contract
# ---------------------------------------------------------------------------


async def _create_upcoming_edition(
    client,
    *,
    edition_id: str,
    venue_id: str,
    edition_type: str = "bourse",
    is_current: bool = True,
    year: int = 2099,
):
    payload: dict[str, object] = {
        "id": edition_id,
        "year": year,
        "month": "march",
        "venue_id": venue_id,
        "edition_type": edition_type,
        "is_current": is_current,
    }
    r = await client.post("/api/editions", json=payload, headers=ADMIN_HEADERS)
    assert r.status_code == 201, r.text
    return r.json()


async def _create_upcoming_event(
    client,
    *,
    edition_id: str,
    date: str,
    title: str = "Event",
    start_time: str = "10:00",
    published: bool = True,
):
    r = await client.post(
        "/api/events",
        json={
            "edition_id": edition_id,
            "title_nl": title,
            "date": date,
            "start_time": start_time,
            "category": "exchange",
            "registration_required": False,
            "published": published,
        },
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201, r.text
    return r.json()


@pytest.mark.anyio
async def test_upcoming_filters_by_exact_single_edition_type(client):
    """`edition_type` must be an exact match: a bourse/festival edition must never
    leak into a `capsule_exchange`-filtered response, even though all three exist.
    """
    venue_response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    venue_id = venue_response.json()["id"]

    for edition_id, edition_type in [
        ("edition-upcoming-festival", "festival"),
        ("edition-upcoming-bourse", "bourse"),
        ("edition-upcoming-capsule", "capsule_exchange"),
    ]:
        await _create_upcoming_edition(client, edition_id=edition_id, venue_id=venue_id, edition_type=edition_type)
        await _create_upcoming_event(client, edition_id=edition_id, date="2099-05-01")

    r = await client.get("/api/editions/upcoming", params={"edition_type": "capsule_exchange"})
    assert r.status_code == 200
    ids = {edition["id"] for edition in r.json()}
    assert ids == {"edition-upcoming-capsule"}


@pytest.mark.anyio
async def test_upcoming_returns_mixed_community_edition_types_when_unfiltered(client):
    """Without a filter, editions of multiple types are returned together."""
    venue_response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    venue_id = venue_response.json()["id"]

    await _create_upcoming_edition(client, edition_id="edition-mixed-bourse", venue_id=venue_id, edition_type="bourse")
    await _create_upcoming_event(client, edition_id="edition-mixed-bourse", date="2099-05-01")
    await _create_upcoming_edition(
        client, edition_id="edition-mixed-capsule", venue_id=venue_id, edition_type="capsule_exchange"
    )
    await _create_upcoming_event(client, edition_id="edition-mixed-capsule", date="2099-06-01")

    r = await client.get("/api/editions/upcoming")
    assert r.status_code == 200
    ids = {edition["id"] for edition in r.json()}
    assert {"edition-mixed-bourse", "edition-mixed-capsule"}.issubset(ids)


@pytest.mark.anyio
async def test_upcoming_excludes_inactive_editions(client):
    """An inactive edition must not appear even with a future event."""
    venue_response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    venue_id = venue_response.json()["id"]

    await _create_upcoming_edition(client, edition_id="edition-upcoming-active", venue_id=venue_id, is_current=True)
    await _create_upcoming_event(client, edition_id="edition-upcoming-active", date="2099-05-01")
    await _create_upcoming_edition(client, edition_id="edition-upcoming-inactive", venue_id=venue_id, is_current=False)
    await _create_upcoming_event(client, edition_id="edition-upcoming-inactive", date="2099-05-01")

    r = await client.get("/api/editions/upcoming", params={"edition_type": "bourse"})
    assert r.status_code == 200
    ids = {edition["id"] for edition in r.json()}
    assert "edition-upcoming-active" in ids
    assert "edition-upcoming-inactive" not in ids


@pytest.mark.anyio
async def test_upcoming_excludes_editions_whose_latest_event_is_in_the_past(client):
    """An edition whose only (published) event already happened must not be reported upcoming."""
    venue_response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    venue_id = venue_response.json()["id"]

    await _create_upcoming_edition(client, edition_id="edition-upcoming-past", venue_id=venue_id, year=2020)
    await _create_upcoming_event(client, edition_id="edition-upcoming-past", date="2020-01-10")

    r = await client.get("/api/editions/upcoming", params={"edition_type": "bourse"})
    assert r.status_code == 200
    ids = {edition["id"] for edition in r.json()}
    assert "edition-upcoming-past" not in ids


@pytest.mark.anyio
async def test_upcoming_excludes_editions_without_events(client):
    """An edition with no events at all has no upcoming date and must be excluded."""
    venue_response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    venue_id = venue_response.json()["id"]

    await _create_upcoming_edition(client, edition_id="edition-upcoming-no-events", venue_id=venue_id)

    r = await client.get("/api/editions/upcoming", params={"edition_type": "bourse"})
    assert r.status_code == 200
    ids = {edition["id"] for edition in r.json()}
    assert "edition-upcoming-no-events" not in ids


@pytest.mark.anyio
async def test_upcoming_includes_embedded_venue(client):
    """The public payload embeds the full venue the frontend's `OtherEvents` relies on."""
    venue_response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    venue_id = venue_response.json()["id"]

    await _create_upcoming_edition(
        client,
        edition_id="edition-upcoming-contact",
        venue_id=venue_id,
    )
    await _create_upcoming_event(client, edition_id="edition-upcoming-contact", date="2099-05-01")

    r = await client.get("/api/editions/upcoming", params={"edition_type": "bourse"})
    assert r.status_code == 200
    edition = next(e for e in r.json() if e["id"] == "edition-upcoming-contact")
    assert edition["venue"]["name"] == "Test Venue"
    assert edition["venue"]["city"] == VENUE_PAYLOAD.get("city", "")


@pytest.mark.anyio
async def test_upcoming_editions_are_ordered_by_start_date(client):
    """Editions in the response must be ordered chronologically by their earliest
    published event, regardless of creation order.

    Uses two different edition types (a same-type pair would now have its earlier
    edition auto-deactivated by the #832 invariant, dropping it from `/upcoming`
    entirely) and an unfiltered request so both remain eligible.
    """
    venue_response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    venue_id = venue_response.json()["id"]

    # Created out of chronological order to prove ordering isn't insertion order.
    await _create_upcoming_edition(client, edition_id="edition-order-latest", venue_id=venue_id, edition_type="bourse")
    await _create_upcoming_event(client, edition_id="edition-order-latest", date="2099-07-01")
    await _create_upcoming_edition(
        client, edition_id="edition-order-earliest", venue_id=venue_id, edition_type="capsule_exchange"
    )
    await _create_upcoming_event(client, edition_id="edition-order-earliest", date="2099-05-01")

    r = await client.get("/api/editions/upcoming")
    assert r.status_code == 200
    ordered_ids = [edition["id"] for edition in r.json() if edition["id"].startswith("edition-order-")]
    assert ordered_ids == ["edition-order-earliest", "edition-order-latest"]


@pytest.mark.anyio
async def test_upcoming_rejects_unsupported_edition_type(client):
    """A malformed/unsupported `edition_type` query parameter is rejected outright,
    rather than silently ignored or matching every edition.
    """
    r = await client.get("/api/editions/upcoming", params={"edition_type": "not-a-real-type"})
    assert r.status_code == 422


@pytest.mark.anyio
async def test_standalone_event_rejects_a_second_date(client):
    """Off-festival editions may only span a single calendar date."""
    venue_response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    assert venue_response.status_code == 201
    venue_id = venue_response.json()["id"]

    edition_response = await client.post(
        "/api/editions",
        json={
            "id": "edition-bourse-two-dates",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "edition_type": "bourse",
            "is_current": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert edition_response.status_code == 201

    first_event = await client.post(
        "/api/events",
        json={
            "edition_id": "edition-bourse-two-dates",
            "title_nl": "Bourse Opening",
            "date": "2099-03-21",
            "start_time": "10:00",
            "category": "exchange",
            "registration_required": False,
            "published": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert first_event.status_code == 201

    second_event = await client.post(
        "/api/events",
        json={
            "edition_id": "edition-bourse-two-dates",
            "title_nl": "Bourse Auction",
            "date": "2099-03-22",
            "start_time": "10:00",
            "category": "exchange",
            "registration_required": False,
            "published": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert second_event.status_code == 400
    assert "single date" in second_event.json()["detail"].lower()


@pytest.mark.anyio
async def test_lineup_role_is_the_entrys_own_not_the_organization_type(client):
    """A vendor-type organization can be programmed under another role; the entry states it."""
    r = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    venue_id = r.json()["id"]
    r = await client.post("/api/organizations", json={"name": "Food Vendor", "type": "vendor"}, headers=ADMIN_HEADERS)
    vendor_id = r.json()["id"]

    r = await client.post(
        "/api/editions",
        json={
            "id": "2026v",
            "year": 2026,
            "month": "march",
            "venue_id": venue_id,
            "lineup": [{"organization_id": vendor_id, "role": "sponsor", "sponsor_tier": "partner"}],
        },
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert [item["id"] for item in body["sponsors"]] == [vendor_id]
    assert body["sponsors"][0]["sponsor_tier"] == "partner"
    assert body["producers"] == [] and body["vendors"] == []


@pytest.mark.anyio
@pytest.mark.parametrize(
    "entries",
    [
        [{"organization_id": 1, "role": "producer", "sponsor_tier": "main"}],
        [{"organization_id": 1, "role": "producer"}, {"organization_id": 1, "role": "sponsor"}],
        [{"organization_id": 1, "role": "co_organizer"}],
        [{"organization_id": 1}],
    ],
)
async def test_invalid_lineup_entries_are_rejected(client, entries):
    r = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    r = await client.post(
        "/api/editions",
        json={"id": "bad", "year": 2026, "month": "march", "venue_id": r.json()["id"], "lineup": entries},
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 422, r.text


@pytest.mark.anyio
async def test_unknown_lineup_organization_is_rejected(client):
    r = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    r = await client.post(
        "/api/editions",
        json={
            "id": "bad",
            "year": 2026,
            "month": "march",
            "venue_id": r.json()["id"],
            "lineup": [{"organization_id": 999999, "role": "producer"}],
        },
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 400, r.text


@pytest.mark.anyio
@pytest.mark.parametrize("target_type", ["bourse", "capsule_exchange"])
async def test_converting_festival_to_community_edition_clears_organizations(client, target_type):
    """Converting a festival with producers/sponsors to a community type must succeed
    and atomically drop the now-invalid organization associations, even if the caller
    doesn't send an explicit `organizations` field alongside the type change.
    """
    r = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    venue_id = r.json()["id"]
    r = await client.post(
        "/api/organizations",
        json={"name": "Bollinger", "type": "producer"},
        headers=ADMIN_HEADERS,
    )
    producer_id = r.json()["id"]
    r = await client.post(
        "/api/organizations",
        json={"name": "Acme", "type": "sponsor"},
        headers=ADMIN_HEADERS,
    )
    sponsor_id = r.json()["id"]

    r = await client.post(
        "/api/editions",
        json={
            "id": "edition-convert-to-community",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "edition_type": "festival",
            "lineup": [
                {"organization_id": producer_id, "role": "producer"},
                {"organization_id": sponsor_id, "role": "sponsor"},
            ],
        },
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201
    assert len(r.json()["producers"]) == 1
    assert len(r.json()["sponsors"]) == 1

    r = await client.put(
        "/api/editions/edition-convert-to-community",
        json={"edition_type": target_type},
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["edition_type"] == target_type
    assert data["producers"] == []
    assert data["sponsors"] == []

    r = await client.get("/api/editions/edition-convert-to-community", headers=ADMIN_HEADERS)
    assert r.status_code == 200
    assert r.json()["producers"] == []
    assert r.json()["sponsors"] == []


@pytest.mark.anyio
async def test_implicit_organization_clearing_is_recorded_in_audit_details(client, db_session):
    """An implicit (not explicitly requested) destructive change — dropping the
    organization lineup because the edition type moved off festival — must be visible
    in the audit trail, not just folded silently into `fields_changed`.
    """
    r = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    venue_id = r.json()["id"]
    r = await client.post(
        "/api/organizations",
        json={"name": "Bollinger", "type": "producer"},
        headers=ADMIN_HEADERS,
    )
    producer_id = r.json()["id"]
    r = await client.post(
        "/api/editions",
        json={
            "id": "edition-audit-implicit-clear",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "edition_type": "festival",
            "lineup": [{"organization_id": producer_id, "role": "producer"}],
        },
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201

    r = await client.put(
        "/api/editions/edition-audit-implicit-clear",
        json={"edition_type": "bourse"},
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 200, r.text

    entries = (
        (
            await db_session.execute(
                select(AuditEntry)
                .where(
                    AuditEntry.resource_type == "edition",
                    AuditEntry.resource_id == "edition-audit-implicit-clear",
                    AuditEntry.action == "edition_updated",
                )
                .order_by(AuditEntry.timestamp, AuditEntry.id)
            )
        )
        .scalars()
        .all()
    )
    assert len(entries) == 1
    assert entries[0].details.get("lineup_cleared") is True

    # A second update to an already-non-festival edition, changing an unrelated
    # field, must NOT claim organizations were cleared again (there's nothing left).
    r = await client.put(
        "/api/editions/edition-audit-implicit-clear",
        json={"is_current": False},
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 200, r.text
    entries = (
        (
            await db_session.execute(
                select(AuditEntry)
                .where(
                    AuditEntry.resource_type == "edition",
                    AuditEntry.resource_id == "edition-audit-implicit-clear",
                    AuditEntry.action == "edition_updated",
                )
                .order_by(AuditEntry.timestamp, AuditEntry.id)
            )
        )
        .scalars()
        .all()
    )
    assert len(entries) == 2
    assert "lineup_cleared" not in entries[1].details


@pytest.mark.anyio
async def test_converting_festival_to_community_edition_with_explicit_empty_organizations(client):
    """The frontend contract sends an explicit `organizations: []` alongside the type
    change; this must also succeed and clear associations (not just the implicit path).
    """
    r = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    venue_id = r.json()["id"]
    r = await client.post(
        "/api/organizations",
        json={"name": "Bollinger", "type": "producer"},
        headers=ADMIN_HEADERS,
    )
    producer_id = r.json()["id"]

    r = await client.post(
        "/api/editions",
        json={
            "id": "edition-convert-explicit-empty",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "edition_type": "festival",
            "lineup": [{"organization_id": producer_id, "role": "producer"}],
        },
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201

    r = await client.put(
        "/api/editions/edition-convert-explicit-empty",
        json={"edition_type": "bourse", "lineup": []},
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 200, r.text
    assert r.json()["producers"] == []


@pytest.mark.anyio
async def test_festival_to_festival_edit_preserves_organizations(client):
    """Editing a festival edition without touching its type must not disturb organizations."""
    r = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    venue_id = r.json()["id"]
    r = await client.post(
        "/api/organizations",
        json={"name": "Bollinger", "type": "producer"},
        headers=ADMIN_HEADERS,
    )
    producer_id = r.json()["id"]

    r = await client.post(
        "/api/editions",
        json={
            "id": "edition-festival-preserve",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "edition_type": "festival",
            "lineup": [{"organization_id": producer_id, "role": "producer"}],
        },
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201

    r = await client.put(
        "/api/editions/edition-festival-preserve",
        json={"month": "april"},
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 200, r.text
    assert r.json()["month"] == "april"
    assert len(r.json()["producers"]) == 1
    assert r.json()["producers"][0]["id"] == producer_id


@pytest.mark.anyio
async def test_community_edition_update_still_rejects_explicit_organizations(client):
    """Backend validation must still reject an explicit attempt to assign organizations
    to a off-festival edition, whether or not the type is changing in the same request.
    """
    r = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    venue_id = r.json()["id"]
    r = await client.post(
        "/api/organizations",
        json={"name": "Bollinger", "type": "producer"},
        headers=ADMIN_HEADERS,
    )
    producer_id = r.json()["id"]

    r = await client.post(
        "/api/editions",
        json={
            "id": "edition-community-reject",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "edition_type": "bourse",
        },
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201

    r = await client.put(
        "/api/editions/edition-community-reject",
        json={"lineup": [{"organization_id": producer_id, "role": "producer"}]},
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 400
    assert "festival" in r.json()["detail"].lower()


# ---------------------------------------------------------------------------
# Edition attendance stats
# ---------------------------------------------------------------------------


@pytest.mark.anyio
async def test_edition_stats_requires_admin(unauth_client):
    r = await unauth_client.get("/api/editions/stats")
    assert r.status_code == 401


@pytest.mark.anyio
async def test_edition_stats_aggregates_registrations(client):
    event = await _create_event(client, edition_id="edition-stats", title="Stats Night", date="2099-04-10")

    r1 = await _post_registration(client, event=event, name="Guest One", email="one@example.com", guest_count=2)
    assert r1.status_code == 201
    r2 = await _post_registration(client, event=event, name="Guest Two", email="two@example.com", guest_count=3)
    assert r2.status_code == 201

    # Check one of them in.
    reg_id = r1.json()["id"]
    r = await client.get(f"/api/registrations/{reg_id}", headers=ADMIN_HEADERS)
    assert r.status_code == 200
    token = r.json()["check_in_token"]
    r = await client.post(f"/api/check-in/{reg_id}/lookup", json={"token": token})
    assert r.status_code == 200
    r = await client.post(f"/api/check-in/{reg_id}", json={"token": token})
    assert r.status_code == 200

    # A cancelled registration must not count.
    r3 = await _post_registration(client, event=event, name="Guest Three", email="three@example.com", guest_count=1)
    cancelled_id = r3.json()["id"]
    r = await client.put(
        f"/api/registrations/{cancelled_id}",
        json={"status": "cancelled"},
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 200

    r = await client.get("/api/editions/stats", headers=ADMIN_HEADERS)
    assert r.status_code == 200
    entry = next(e for e in r.json() if e["edition_id"] == "edition-stats")
    assert entry["events_count"] == 1
    assert entry["total_registrations"] == 2
    assert entry["total_guests"] == 5
    assert entry["total_checked_in"] == 2
    assert entry["start_date"] == "2099-04-10"


@pytest.mark.anyio
async def test_edition_stats_aggregates_payments(client):
    event = await _create_event(client, edition_id="edition-payments", title="Payments Night", date="2099-04-11")

    r1 = await _post_registration(client, event=event, name="Guest One", email="paid-one@example.com")
    assert r1.status_code == 201
    reg1_id = r1.json()["id"]
    r = await client.put(f"/api/registrations/{reg1_id}", json={"amount_due": "100.00"}, headers=ADMIN_HEADERS)
    assert r.status_code == 200
    r = await client.post(
        f"/api/registrations/{reg1_id}/transactions",
        json={"amount": "60.00", "effective_date": "2099-04-01"},
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201

    r2 = await _post_registration(client, event=event, name="Guest Two", email="paid-two@example.com")
    assert r2.status_code == 201
    reg2_id = r2.json()["id"]
    r = await client.put(f"/api/registrations/{reg2_id}", json={"amount_due": "40.00"}, headers=ADMIN_HEADERS)
    assert r.status_code == 200
    r = await client.post(
        f"/api/registrations/{reg2_id}/transactions",
        json={"amount": "40.00", "effective_date": "2099-04-01"},
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201

    # A cancelled registration's amounts must not count.
    r3 = await _post_registration(client, event=event, name="Guest Three", email="paid-three@example.com")
    reg3_id = r3.json()["id"]
    r = await client.put(f"/api/registrations/{reg3_id}", json={"amount_due": "500.00"}, headers=ADMIN_HEADERS)
    assert r.status_code == 200
    r = await client.post(
        f"/api/registrations/{reg3_id}/transactions",
        json={"amount": "500.00", "effective_date": "2099-04-01"},
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201
    r = await client.put(f"/api/registrations/{reg3_id}", json={"status": "cancelled"}, headers=ADMIN_HEADERS)
    assert r.status_code == 200

    r = await client.get("/api/editions/stats", headers=ADMIN_HEADERS)
    assert r.status_code == 200
    entry = next(e for e in r.json() if e["edition_id"] == "edition-payments")
    assert entry["total_paid"] == "100.00"
    assert entry["total_due"] == "140.00"
    assert entry["total_received"] == "100.00"
    assert entry["total_outstanding"] == "40.00"


@pytest.mark.anyio
async def test_edition_stats_includes_editions_with_no_registrations(client):
    venue_response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    venue_id = venue_response.json()["id"]
    r = await client.post(
        "/api/editions",
        json={"id": "edition-stats-empty", "year": 2100, "month": "march", "venue_id": venue_id},
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201

    r = await client.get("/api/editions/stats", headers=ADMIN_HEADERS)
    assert r.status_code == 200
    entry = next(e for e in r.json() if e["edition_id"] == "edition-stats-empty")
    assert entry["total_registrations"] == 0
    assert entry["total_guests"] == 0
    assert entry["total_checked_in"] == 0
    assert entry["events_count"] == 0


# ---------------------------------------------------------------------------
# At most one active edition per edition_type (#832)
# ---------------------------------------------------------------------------


@pytest.mark.anyio
async def test_creating_an_active_edition_deactivates_the_previous_active_edition_of_same_type(client):
    """Activation transparently supersedes the previous active edition of that
    type rather than rejecting the request or allowing both to be active."""
    venue_response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    venue_id = venue_response.json()["id"]

    r = await client.post(
        "/api/editions",
        json={
            "id": "edition-supersede-old",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "edition_type": "bourse",
            "is_current": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201

    r = await client.post(
        "/api/editions",
        json={
            "id": "edition-supersede-new",
            "year": 2099,
            "month": "april",
            "venue_id": venue_id,
            "edition_type": "bourse",
            "is_current": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201
    assert r.json()["is_current"] is True

    old_response = await client.get("/api/editions/edition-supersede-old", headers=ADMIN_HEADERS)
    assert old_response.status_code == 200
    assert old_response.json()["is_current"] is False

    new_response = await client.get("/api/editions/edition-supersede-new", headers=ADMIN_HEADERS)
    assert new_response.json()["is_current"] is True


@pytest.mark.anyio
async def test_creating_an_inactive_edition_does_not_disturb_the_active_one(client):
    """Only activating a conflicting edition supersedes the existing active one — creating
    an inactive edition of the same type must leave the currently active one untouched."""
    venue_response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    venue_id = venue_response.json()["id"]

    r = await client.post(
        "/api/editions",
        json={
            "id": "edition-untouched-active",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "edition_type": "bourse",
            "is_current": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201

    r = await client.post(
        "/api/editions",
        json={
            "id": "edition-untouched-draft",
            "year": 2099,
            "month": "april",
            "venue_id": venue_id,
            "edition_type": "bourse",
            "is_current": False,
        },
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201

    r = await client.get("/api/editions/edition-untouched-active", headers=ADMIN_HEADERS)
    assert r.json()["is_current"] is True


@pytest.mark.anyio
async def test_updating_an_edition_to_active_deactivates_the_conflicting_active_edition(client):
    """The same supersede behaviour applies to `PUT` activation, not just creation."""
    venue_response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    venue_id = venue_response.json()["id"]

    for edition_id, active in [("edition-update-supersede-old", True), ("edition-update-supersede-new", False)]:
        r = await client.post(
            "/api/editions",
            json={
                "id": edition_id,
                "year": 2099,
                "month": "march",
                "venue_id": venue_id,
                "edition_type": "capsule_exchange",
                "is_current": active,
            },
            headers=ADMIN_HEADERS,
        )
        assert r.status_code == 201

    r = await client.put(
        "/api/editions/edition-update-supersede-new",
        json={"is_current": True},
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 200
    assert r.json()["is_current"] is True

    old_response = await client.get("/api/editions/edition-update-supersede-old", headers=ADMIN_HEADERS)
    assert old_response.json()["is_current"] is False


@pytest.mark.anyio
async def test_changing_edition_type_to_an_already_active_type_deactivates_the_conflict(client):
    """Retyping an already-active edition into a type that already has an active
    edition must also trigger the supersede behaviour, even without an explicit
    `active` field in the same request."""
    venue_response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    venue_id = venue_response.json()["id"]

    r = await client.post(
        "/api/editions",
        json={
            "id": "edition-retype-conflict-bourse",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "edition_type": "bourse",
            "is_current": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201

    r = await client.post(
        "/api/editions",
        json={
            "id": "edition-retype-conflict-capsule",
            "year": 2099,
            "month": "april",
            "venue_id": venue_id,
            "edition_type": "capsule_exchange",
            "is_current": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201

    r = await client.put(
        "/api/editions/edition-retype-conflict-capsule",
        json={"edition_type": "bourse"},
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 200
    assert r.json()["edition_type"] == "bourse"
    assert r.json()["is_current"] is True

    old_response = await client.get("/api/editions/edition-retype-conflict-bourse", headers=ADMIN_HEADERS)
    assert old_response.json()["is_current"] is False


@pytest.mark.anyio
async def test_supersede_is_recorded_in_audit_trail(client, db_session):
    """Auto-deactivating the previous active edition is a side effect the caller
    didn't explicitly ask for — it must be visible in the audit trail."""
    venue_response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    venue_id = venue_response.json()["id"]

    r = await client.post(
        "/api/editions",
        json={
            "id": "edition-audit-supersede-old",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "edition_type": "bourse",
            "is_current": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201

    r = await client.post(
        "/api/editions",
        json={
            "id": "edition-audit-supersede-new",
            "year": 2099,
            "month": "april",
            "venue_id": venue_id,
            "edition_type": "bourse",
            "is_current": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201

    deactivation_entries = (
        (
            await db_session.execute(
                select(AuditEntry).where(
                    AuditEntry.resource_type == "edition",
                    AuditEntry.resource_id == "edition-audit-supersede-old",
                    AuditEntry.action == "edition_deactivated",
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(deactivation_entries) == 1
    assert deactivation_entries[0].details == {"reason": "superseded_by_activation", "edition_type": "bourse"}

    creation_entries = (
        (
            await db_session.execute(
                select(AuditEntry).where(
                    AuditEntry.resource_type == "edition",
                    AuditEntry.resource_id == "edition-audit-supersede-new",
                    AuditEntry.action == "edition_created",
                )
            )
        )
        .scalars()
        .all()
    )
    assert creation_entries[0].details["deactivated_conflicting_editions"] == ["edition-audit-supersede-old"]


@pytest.mark.anyio
async def test_activation_conflict_that_slips_past_the_dedup_check_returns_409(client, monkeypatch):
    """If a concurrent request races past `supersede_current_editions` (it finds
    nothing to lock when neither of two brand-new editions is active yet — see that
    function's docstring), the database's partial unique index is the real backstop.
    Simulated here by neutralising the dedup check so the conflict only surfaces at
    commit time, exactly as it would for a genuine second concurrent request."""
    venue_response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    venue_id = venue_response.json()["id"]

    r = await client.post(
        "/api/editions",
        json={
            "id": "edition-conflict-existing",
            "year": 2099,
            "month": "march",
            "venue_id": venue_id,
            "edition_type": "bourse",
            "is_current": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 201

    from app.services import editions_service

    async def _noop_deactivate(*args, **kwargs):
        return []

    monkeypatch.setattr(editions_service, "supersede_current_editions", _noop_deactivate)

    r = await client.post(
        "/api/editions",
        json={
            "id": "edition-conflict-new",
            "year": 2099,
            "month": "april",
            "venue_id": venue_id,
            "edition_type": "bourse",
            "is_current": True,
        },
        headers=ADMIN_HEADERS,
    )
    assert r.status_code == 409
    assert "concurrently" in r.json()["detail"].lower()

    # The pre-existing edition must remain active — the conflicting write never committed.
    existing_response = await client.get("/api/editions/edition-conflict-existing", headers=ADMIN_HEADERS)
    assert existing_response.json()["is_current"] is True


@pytest.mark.anyio
async def test_commit_or_conflict_does_not_mislabel_unrelated_integrity_errors(db_session):
    """`commit_or_conflict` must only translate the `uq_editions_current_type`
    violation into the activation-conflict 409 — an unrelated IntegrityError (e.g. a
    foreign key violation from a concurrently deleted venue) must propagate as-is for
    `app.main.integrity_error_handler` to report accurately, not get mislabeled as an
    edition-activation conflict."""
    db_session.add(
        Edition(
            id="edition-fk-race",
            year=2099,
            month="march",
            venue_id="venue-does-not-exist",
            edition_type="bourse",
            is_current=False,
        )
    )
    with pytest.raises(IntegrityError):
        await commit_or_conflict(db_session)


@pytest.mark.anyio
async def test_two_brand_new_active_editions_of_the_same_type_cannot_both_commit(client, db_session, engine):
    """The database constraint itself — not just the request-scoped dedup helper —
    is what makes 'two active editions of the same type' impossible to commit, even
    when two independent transactions race with nothing in common to lock."""
    venue_response = await client.post("/api/venues", json=VENUE_PAYLOAD, headers=ADMIN_HEADERS)
    venue_id = venue_response.json()["id"]

    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as first, factory() as second:
        first.add(
            Edition(
                id="edition-race-a",
                year=2099,
                month="march",
                venue_id=venue_id,
                edition_type="capsule_exchange",
                is_current=True,
            )
        )
        second.add(
            Edition(
                id="edition-race-b",
                year=2099,
                month="april",
                venue_id=venue_id,
                edition_type="capsule_exchange",
                is_current=True,
            )
        )
        await first.commit()
        with pytest.raises(IntegrityError):
            await second.commit()
        await second.rollback()

    still_active = (
        (
            await db_session.execute(
                select(Edition).where(Edition.edition_type == "capsule_exchange", Edition.is_current.is_(True))
            )
        )
        .scalars()
        .all()
    )
    assert [edition.id for edition in still_active] == ["edition-race-a"]
