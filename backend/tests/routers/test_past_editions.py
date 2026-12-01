"""The public archive of previous editions (#1803): who may see which edition, and what leaves the API."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.core.config import settings
from app.services.public_render_cache import public_render_cache
from tests.helpers import ADMIN_HEADERS, VENUE_PAYLOAD
from tests.services.test_public_page_registry import _parse, assert_valid_sitemap

_FIXTURE_DIST = Path(__file__).parents[1] / "fixtures" / "frontend_dist"
BASE = settings.public_url.rstrip("/")


@pytest.fixture(autouse=True)
def _use_fixture_shell(monkeypatch):
    monkeypatch.setattr(settings, "frontend_dist_path", str(_FIXTURE_DIST))


async def _venue(client) -> str:
    response = await client.post(
        "/api/venues",
        json={**VENUE_PAYLOAD, "address": "Zeedijk 1", "city": "Bredene", "country": "Belgium"},
        headers=ADMIN_HEADERS,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _organization(client, name: str, org_type: str) -> int:
    response = await client.post("/api/organizations", json={"name": name, "type": org_type}, headers=ADMIN_HEADERS)
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _edition(
    client,
    venue_id: str,
    edition_id: str,
    *,
    published: bool = True,
    is_current: bool = False,
    dates: tuple[str, ...] = ("2024-03-15", "2024-03-16"),
    lineup: list[dict] | None = None,
    month: str = "march",
    year: int = 2024,
) -> dict:
    created = await client.post(
        "/api/editions",
        json={
            "id": edition_id,
            "year": year,
            "month": month,
            "venue_id": venue_id,
            "is_current": is_current,
            "published": published,
            "lineup": lineup or [],
        },
        headers=ADMIN_HEADERS,
    )
    assert created.status_code == 201, created.text
    for index, date in enumerate(dates):
        event = await client.post(
            "/api/events",
            json={
                "edition_id": edition_id,
                "title_nl": f"Proeverij {index + 1}",
                "title_en": f"Tasting {index + 1}",
                "description_nl": "Een avond vol champagne.",
                "date": date,
                "start_time": "18:00",
                "end_time": "22:00",
                "category": "general",
                "registration_required": True,
            },
            headers=ADMIN_HEADERS,
        )
        assert event.status_code == 201, event.text
    return created.json()


async def _ids(client) -> list[str]:
    response = await client.get("/api/editions/past")
    assert response.status_code == 200, response.text
    return [row["id"] for row in response.json()]


async def test_only_published_ended_non_current_editions_are_public(client):
    venue_id = await _venue(client)
    await _edition(client, venue_id, "ed-public")
    await _edition(client, venue_id, "ed-unpublished", published=False)
    await _edition(client, venue_id, "ed-current", is_current=True)
    await _edition(client, venue_id, "ed-future", dates=("2099-03-15",))
    await client.post(
        "/api/editions",
        json={
            "id": "ed-empty",
            "year": 2024,
            "month": "march",
            "venue_id": venue_id,
            "published": True,
            "is_current": False,
        },
        headers=ADMIN_HEADERS,
    )

    assert await _ids(client) == ["ed-public"]
    assert (await client.get("/api/editions/past/ed-public")).status_code == 200
    for hidden in ("ed-unpublished", "ed-current", "ed-future", "ed-empty", "ed-unknown"):
        response = await client.get(f"/api/editions/past/{hidden}")
        assert response.status_code == 404, hidden
        # Unknown, unpublished, current and unfinished editions answer alike.
        assert response.json() == (await client.get("/api/editions/past/ed-unknown")).json()


async def test_an_edition_made_current_or_unpublished_leaves_the_archive_at_once(client):
    venue_id = await _venue(client)
    await _edition(client, venue_id, "ed-public")
    assert await _ids(client) == ["ed-public"]

    await client.put("/api/editions/ed-public", json={"published": False}, headers=ADMIN_HEADERS)
    assert await _ids(client) == []
    await client.put("/api/editions/ed-public", json={"published": True}, headers=ADMIN_HEADERS)
    assert await _ids(client) == ["ed-public"]
    await client.put("/api/editions/ed-public", json={"is_current": True}, headers=ADMIN_HEADERS)
    assert await _ids(client) == []


async def test_an_edition_ends_the_day_after_its_last_programme_date(client, monkeypatch):
    from datetime import UTC, datetime, timedelta

    venue_id = await _venue(client)
    today = datetime.now(UTC).date()
    await _edition(client, venue_id, "ed-today", dates=(today.isoformat(),))
    await _edition(client, venue_id, "ed-yesterday", dates=((today - timedelta(days=1)).isoformat(),))
    assert await _ids(client) == ["ed-yesterday"]


async def test_the_list_is_newest_first_and_carries_only_summary_fields(client):
    venue_id = await _venue(client)
    await _edition(client, venue_id, "ed-2022", dates=("2022-03-12",), year=2022)
    await _edition(client, venue_id, "ed-2024", dates=("2024-03-15", "2024-03-16"), year=2024)
    response = await client.get("/api/editions/past")
    assert response.headers["cache-control"] == "public, max-age=60"
    rows = response.json()
    assert [row["id"] for row in rows] == ["ed-2024", "ed-2022"]
    assert rows[0] == {
        "id": "ed-2024",
        "year": 2024,
        "month": "march",
        "edition_type": "festival",
        "start_date": "2024-03-15",
        "end_date": "2024-03-16",
        "venue": {"name": "Test Venue", "address": "Zeedijk 1", "city": "Bredene", "country": "Belgium"},
        "flyer_image": None,
        "hero_image": None,
    }


async def test_the_detail_shows_the_programme_and_the_lineup_by_tier_without_booking_or_personal_data(client):
    venue_id = await _venue(client)
    main = await _organization(client, "Main Sponsor", "sponsor")
    supporter = await _organization(client, "Supporter", "sponsor")
    untiered = await _organization(client, "Untiered", "sponsor")
    producer = await _organization(client, "Ayala", "producer")
    vendor = await _organization(client, "Bakker", "vendor")
    await _edition(
        client,
        venue_id,
        "ed-public",
        lineup=[
            {"organization_id": supporter, "role": "sponsor", "sponsor_tier": "supporter"},
            {"organization_id": untiered, "role": "sponsor"},
            {"organization_id": producer, "role": "producer"},
            {"organization_id": main, "role": "sponsor", "sponsor_tier": "main"},
            {"organization_id": vendor, "role": "vendor"},
        ],
    )
    # A volunteers-only shift and an inactive event are not part of the public programme.
    for payload in (
        {"title_nl": "Opbouw", "volunteers_only": True},
        {"title_nl": "Geannuleerd", "published": False},
    ):
        response = await client.post(
            "/api/events",
            json={
                "edition_id": "ed-public",
                "date": "2024-03-14",
                "start_time": "08:00",
                "category": "general",
                **payload,
            },
            headers=ADMIN_HEADERS,
        )
        assert response.status_code == 201, response.text

    response = await client.get("/api/editions/past/ed-public", params={"locale": "en"})
    assert response.status_code == 200
    body = response.json()
    assert body["dates"] == ["2024-03-15", "2024-03-16"]
    assert body["start_date"] == "2024-03-15" and body["end_date"] == "2024-03-16"
    assert [event["title"] for event in body["events"]] == ["Tasting 1", "Tasting 2"]
    assert body["events"][0]["description"] == "Een avond vol champagne."  # no English text: Dutch fallback
    assert body["events"][0]["start_time"] == "18:00" and body["events"][0]["end_time"] == "22:00"
    assert [item["name"] for item in body["producers"]] == ["Ayala"]
    assert [(item["name"], item["sponsor_tier"]) for item in body["sponsors"]] == [
        ("Main Sponsor", "main"),
        ("Supporter", "supporter"),
        ("Untiered", None),
    ]
    dutch = (await client.get("/api/editions/past/ed-public")).json()
    assert [event["title"] for event in dutch["events"]] == ["Proeverij 1", "Proeverij 2"]

    # Only visitor-intended fields: no booking, capacity, product, plan, scratchpad or contact data.
    assert set(body) == {
        "id",
        "year",
        "month",
        "edition_type",
        "start_date",
        "end_date",
        "venue",
        "flyer_image",
        "hero_image",
        "share_image",
        "dates",
        "events",
        "producers",
        "sponsors",
        "co_organizer",
    }
    assert set(body["events"][0]) == {"id", "date", "start_time", "end_time", "title", "description"}
    assert set(body["producers"][0]) == {
        "id",
        "name",
        "image",
        "website",
        "type",
        "sponsor_tier",
        "description_nl",
        "description_fr",
        "description_en",
    }
    assert "vendors" not in body and "scratchpad" not in body and "is_current" not in body


async def test_an_organization_archived_after_the_edition_keeps_its_place(client):
    venue_id = await _venue(client)
    producer = await _organization(client, "Ayala", "producer")
    await _edition(client, venue_id, "ed-public", lineup=[{"organization_id": producer, "role": "producer"}])
    assert (await client.post(f"/api/organizations/{producer}/archive", headers=ADMIN_HEADERS)).status_code == 200
    body = (await client.get("/api/editions/past/ed-public")).json()
    assert [item["name"] for item in body["producers"]] == ["Ayala"]


async def test_the_public_edition_endpoints_never_expose_the_published_flag_or_unpublished_editions(client):
    venue_id = await _venue(client)
    await _edition(client, venue_id, "ed-hidden", published=False, is_current=True, dates=("2099-03-15",))
    assert "published" not in (await client.get("/api/editions/active")).json()
    admin = (await client.get("/api/editions/ed-hidden", headers=ADMIN_HEADERS)).json()
    assert admin["published"] is False


async def test_editions_default_to_unpublished_and_the_flag_round_trips(client):
    venue_id = await _venue(client)
    created = await client.post(
        "/api/editions",
        json={"id": "ed-new", "year": 2030, "month": "march", "venue_id": venue_id},
        headers=ADMIN_HEADERS,
    )
    assert created.json()["published"] is False
    updated = await client.put("/api/editions/ed-new", json={"published": True}, headers=ADMIN_HEADERS)
    assert updated.json()["published"] is True
    assert (
        await client.put("/api/editions/ed-new", json={"published": None}, headers=ADMIN_HEADERS)
    ).status_code == 422
    again = await client.put("/api/editions/ed-new", json={"published": True}, headers=ADMIN_HEADERS)
    assert again.json()["published"] is True


async def test_publishing_needs_an_admin(unauth_client):
    response = await unauth_client.put("/api/editions/ed-any", json={"published": True})
    assert response.status_code == 401


# --- Server-rendered pages and the sitemap -------------------------------------------------------


async def test_the_pages_answer_404_while_nothing_is_public(client):
    assert (await client.get("/edities")).status_code == 404
    assert (await client.get("/edities/ed-public")).status_code == 404


async def test_the_list_and_detail_pages_are_rendered_per_locale_with_translated_slugs(client):
    venue_id = await _venue(client)
    producer = await _organization(client, "Ayala", "producer")
    await _edition(client, venue_id, "ed-public", lineup=[{"organization_id": producer, "role": "producer"}])
    public_render_cache.invalidate()

    nl = await client.get("/edities")
    assert nl.status_code == 200
    assert "<title>Eerdere edities — Champagnefestival</title>" in nl.text
    assert 'href="/edities/ed-public"' in nl.text and "15 – 16 maart 2024" in nl.text
    assert "Champagnefestival maart 2024" in nl.text
    assert f'<link rel="canonical" href="{BASE}/edities"' in nl.text
    for hreflang, href in (
        ("nl", f"{BASE}/edities"),
        ("en", f"{BASE}/en/editions"),
        ("fr", f"{BASE}/fr/editions-precedentes"),
        ("x-default", f"{BASE}/edities"),
    ):
        assert f'<link rel="alternate" hreflang="{hreflang}" href="{href}">' in nl.text

    en = await client.get("/en/editions")
    assert "<title>Previous editions — Champagnefestival</title>" in en.text
    assert 'href="/en/editions/ed-public"' in en.text and "Champagnefestival March 2024" in en.text
    fr = await client.get("/fr/editions-precedentes")
    assert 'href="/fr/editions-precedentes/ed-public"' in fr.text

    detail = await client.get("/en/editions/ed-public")
    assert detail.status_code == 200
    assert "<title>Champagnefestival March 2024 — Champagnefestival</title>" in detail.text
    assert "Tasting 1" in detail.text and "Ayala" in detail.text and "15 – 16 March 2024" in detail.text
    assert "Zeedijk" not in detail.text and "Test Venue, Bredene" in detail.text
    assert f'<link rel="canonical" href="{BASE}/en/editions/ed-public"' in detail.text
    assert f'hreflang="fr" href="{BASE}/fr/editions-precedentes/ed-public"' in detail.text
    assert 'lang="en"' in detail.text
    for forbidden in ("register", "book", "ticket", "reserv"):
        assert forbidden not in detail.text.lower().split("</head>")[1], forbidden


async def test_a_wrong_locale_slug_redirects_to_the_locale_s_own(client):
    redirect = await client.get("/en/edities", follow_redirects=False)
    assert redirect.status_code == 301 and redirect.headers["location"] == "/en/editions"
    detail = await client.get("/fr/editions/ed-public", follow_redirects=False)
    assert detail.status_code == 301 and detail.headers["location"] == "/fr/editions-precedentes/ed-public"


async def test_unpublishing_removes_the_pages_and_the_sitemap_entries(client):
    venue_id = await _venue(client)
    await _edition(client, venue_id, "ed-public")
    public_render_cache.invalidate()
    entries = _parse((await client.get("/sitemap.xml")).text)
    assert_valid_sitemap(entries)
    assert {
        f"{BASE}/edities",
        f"{BASE}/en/editions",
        f"{BASE}/fr/editions-precedentes",
        f"{BASE}/edities/ed-public",
        f"{BASE}/en/editions/ed-public",
        f"{BASE}/fr/editions-precedentes/ed-public",
    } <= set(entries)

    await client.put("/api/editions/ed-public", json={"published": False}, headers=ADMIN_HEADERS)
    public_render_cache.invalidate()
    after = _parse((await client.get("/sitemap.xml")).text)
    assert not any("edities" in url or "editions" in url for url in after)
    assert (await client.get("/en/editions/ed-public")).status_code == 404
    assert (await client.get("/en/editions")).status_code == 404


async def test_markup_in_programme_text_is_escaped_in_the_fallback_content(client):
    venue_id = await _venue(client)
    await _edition(client, venue_id, "ed-public")
    event = (await client.get("/api/editions/past/ed-public")).json()["events"][0]
    await client.put(f"/api/events/{event['id']}", json={"title_nl": "<script>x</script>"}, headers=ADMIN_HEADERS)
    public_render_cache.invalidate()
    page = await client.get("/edities/ed-public")
    assert "<script>x</script>" not in page.text and "&lt;script&gt;x&lt;/script&gt;" in page.text
