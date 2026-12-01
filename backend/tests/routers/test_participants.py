"""The producers and participants overview (#1804): who is listed, with which role, and what leaves the API."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.core.config import settings
from app.models import OrganizationChange
from app.services.public_render_cache import public_render_cache
from tests.helpers import ADMIN_HEADERS
from tests.routers.test_past_editions import _edition, _venue
from tests.services.test_public_page_registry import _parse, assert_valid_sitemap

_FIXTURE_DIST = Path(__file__).parents[1] / "fixtures" / "frontend_dist"
BASE = settings.public_url.rstrip("/")


@pytest.fixture(autouse=True)
def _use_fixture_shell(monkeypatch):
    monkeypatch.setattr(settings, "frontend_dist_path", str(_FIXTURE_DIST))


async def _organization(client, name: str, org_type: str = "producer", **fields) -> int:
    response = await client.post(
        "/api/organizations", json={"name": name, "type": org_type, **fields}, headers=ADMIN_HEADERS
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _overview(client, locale: str | None = None) -> dict:
    response = await client.get("/api/editions/participants", params={"locale": locale} if locale else None)
    assert response.status_code == 200, response.text
    return response.json()


def _names(overview: dict) -> list[str]:
    return [participant["name"] for participant in overview["participants"]]


async def test_only_organisations_in_a_public_editions_lineup_are_listed(client):
    venue_id = await _venue(client)
    listed = await _organization(client, "Listed")
    unpublished = await _organization(client, "Only unpublished")
    current = await _organization(client, "Only current")
    future = await _organization(client, "Only future")
    await _organization(client, "Never in a lineup")
    await _edition(client, venue_id, "ed-public", lineup=[{"organization_id": listed, "role": "producer"}])
    await _edition(
        client,
        venue_id,
        "ed-unpublished",
        published=False,
        lineup=[{"organization_id": unpublished, "role": "producer"}, {"organization_id": listed, "role": "sponsor"}],
    )
    await _edition(
        client, venue_id, "ed-current", is_current=True, lineup=[{"organization_id": current, "role": "producer"}]
    )
    await _edition(
        client, venue_id, "ed-future", dates=("2099-03-15",), lineup=[{"organization_id": future, "role": "producer"}]
    )

    overview = await _overview(client)
    assert _names(overview) == ["Listed"]
    # An appearance in an edition that is not public is not reported either.
    assert [(a["edition_id"], a["role"]) for a in overview["participants"][0]["appearances"]] == [
        ("ed-public", "producer")
    ]
    assert [edition["id"] for edition in overview["editions"]] == ["ed-public"]


async def test_the_role_and_level_come_from_the_lineup_entry_not_the_organisation_type(client):
    venue_id = await _venue(client)
    # The organisation types are the opposite of the roles they play, and one organisation plays both.
    was_vendor = await _organization(client, "Typed vendor", "vendor")
    was_producer = await _organization(client, "Typed producer", "producer")
    both = await _organization(client, "Both roles", "sponsor")
    await _edition(
        client,
        venue_id,
        "ed-2023",
        year=2023,
        lineup=[
            {"organization_id": was_vendor, "role": "producer"},
            {"organization_id": was_producer, "role": "sponsor", "sponsor_tier": "partner"},
            {"organization_id": both, "role": "producer"},
        ],
        dates=("2023-03-15",),
    )
    await _edition(
        client,
        venue_id,
        "ed-2024",
        lineup=[{"organization_id": both, "role": "sponsor", "sponsor_tier": "main"}],
    )

    by_name = {p["name"]: p for p in (await _overview(client))["participants"]}
    assert by_name["Typed vendor"]["appearances"] == [
        {"edition_id": "ed-2023", "role": "producer", "sponsor_tier": None}
    ]
    assert by_name["Typed producer"]["appearances"] == [
        {"edition_id": "ed-2023", "role": "sponsor", "sponsor_tier": "partner"}
    ]
    # Newest edition first.
    assert by_name["Both roles"]["appearances"] == [
        {"edition_id": "ed-2024", "role": "sponsor", "sponsor_tier": "main"},
        {"edition_id": "ed-2023", "role": "producer", "sponsor_tier": None},
    ]
    assert [edition["id"] for edition in (await _overview(client))["editions"]] == ["ed-2024", "ed-2023"]


async def test_vendors_of_a_lineup_are_not_listed(client):
    venue_id = await _venue(client)
    vendor = await _organization(client, "Bakker", "vendor")
    producer = await _organization(client, "Ayala")
    await _edition(
        client,
        venue_id,
        "ed-public",
        lineup=[{"organization_id": vendor, "role": "vendor"}, {"organization_id": producer, "role": "producer"}],
    )
    assert _names(await _overview(client)) == ["Ayala"]


async def test_an_edition_without_producers_or_sponsors_is_not_a_filter_choice(client):
    venue_id = await _venue(client)
    vendor = await _organization(client, "Bakker", "vendor")
    await _edition(client, venue_id, "ed-vendors", lineup=[{"organization_id": vendor, "role": "vendor"}])
    assert await _overview(client) == {"editions": [], "participants": []}


async def test_an_organisation_archived_after_the_edition_keeps_its_place(client):
    venue_id = await _venue(client)
    producer = await _organization(client, "Ayala")
    await _edition(client, venue_id, "ed-public", lineup=[{"organization_id": producer, "role": "producer"}])
    assert (await client.post(f"/api/organizations/{producer}/archive", headers=ADMIN_HEADERS)).status_code == 200
    assert _names(await _overview(client)) == ["Ayala"]


async def test_the_list_is_alphabetical_and_carries_only_visitor_intended_fields(client):
    venue_id = await _venue(client)
    person = (
        await client.post(
            "/api/people", json={"name": "Alice Contact", "email": "alice@example.com"}, headers=ADMIN_HEADERS
        )
    ).json()
    zeta = await _organization(
        client,
        "Zeta",
        image="https://cdn.example/zeta.png",
        website="https://zeta.example",
        description_nl="Nederlands",
        description_en="English",
        contact_person_id=person["id"],
    )
    alpha = await _organization(client, "alpha", website="javascript:alert(1)", description_nl="Alleen Nederlands")
    await _edition(
        client,
        venue_id,
        "ed-public",
        lineup=[{"organization_id": zeta, "role": "producer"}, {"organization_id": alpha, "role": "sponsor"}],
    )

    overview = await _overview(client, "en")
    assert set(overview) == {"editions", "participants"}
    assert set(overview["editions"][0]) == {"id", "year", "month", "edition_type"}
    assert _names(overview) == ["alpha", "Zeta"]
    assert set(overview["participants"][0]) == {"id", "name", "image", "website", "description", "appearances"}
    assert set(overview["participants"][0]["appearances"][0]) == {"edition_id", "role", "sponsor_tier"}
    by_name = {p["name"]: p for p in overview["participants"]}
    assert by_name["Zeta"]["description"] == "English"
    assert by_name["Zeta"]["website"] == "https://zeta.example"
    assert by_name["Zeta"]["image"] == "https://cdn.example/zeta.png"
    assert (await _overview(client))["participants"][1]["description"] == "Nederlands"
    # No translation: Dutch. A website that is not a web address is dropped.
    assert by_name["alpha"]["description"] == "Alleen Nederlands"
    assert by_name["alpha"]["website"] == ""
    assert "alice" not in str(overview).lower() and person["id"] not in str(overview)


async def test_a_proposed_logo_is_not_public_until_it_is_accepted(client, db_session):
    venue_id = await _venue(client)
    producer = await _organization(client, "Ayala", image="https://cdn.example/accepted.png")
    await _edition(client, venue_id, "ed-public", lineup=[{"organization_id": producer, "role": "producer"}])
    db_session.add(
        OrganizationChange(
            id="11111111-1111-4111-8111-111111111111",
            organization_id=producer,
            submitted_by="manager@example.com",
            submitted_values={"image": "pending"},
            proposed={"image": "https://cdn.example/pending.png"},
            status="pending",
            created_at=datetime.now(UTC),
        )
    )
    await db_session.commit()
    assert (await _overview(client))["participants"][0]["image"] == "https://cdn.example/accepted.png"


async def test_the_endpoint_is_public_and_cacheable(unauth_client):
    response = await unauth_client.get("/api/editions/participants")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "public, max-age=60"
    assert response.json() == {"editions": [], "participants": []}


async def test_the_pages_answer_404_while_there_is_nothing_to_show(client):
    for path in ("/producenten", "/en/producers", "/fr/producteurs"):
        assert (await client.get(path)).status_code == 404, path
    assert BASE + "/producenten" not in _parse((await client.get("/sitemap.xml")).text)


async def test_the_page_is_rendered_per_locale_with_translated_slugs_and_links_to_the_editions(client):
    venue_id = await _venue(client)
    producer = await _organization(
        client, "Ayala", website="https://ayala.example", description_nl="Een huis", description_en="A house"
    )
    sponsor = await _organization(client, "Sponsor <b>", "sponsor")
    await _edition(
        client,
        venue_id,
        "ed-public",
        lineup=[
            {"organization_id": producer, "role": "producer"},
            {"organization_id": sponsor, "role": "sponsor", "sponsor_tier": "main"},
        ],
    )
    public_render_cache.invalidate()

    nl = await client.get("/producenten")
    assert nl.status_code == 200
    assert "<title>Producenten en sponsors — Champagnefestival</title>" in nl.text
    assert "Ayala" in nl.text and "Een huis" in nl.text and "Producent" in nl.text and "Hoofdsponsor" in nl.text
    assert 'href="/edities/ed-public"' in nl.text and "Champagnefestival maart 2024" in nl.text
    assert 'href="https://ayala.example"' in nl.text
    assert f'<link rel="canonical" href="{BASE}/producenten"' in nl.text
    for hreflang, href in (
        ("nl", f"{BASE}/producenten"),
        ("en", f"{BASE}/en/producers"),
        ("fr", f"{BASE}/fr/producteurs"),
        ("x-default", f"{BASE}/producenten"),
    ):
        assert f'<link rel="alternate" hreflang="{hreflang}" href="{href}">' in nl.text
    # Organisation names are escaped text.
    assert "Sponsor <b>" not in nl.text and "Sponsor &lt;b&gt;" in nl.text

    en = await client.get("/en/producers")
    assert "<title>Producers and sponsors — Champagnefestival</title>" in en.text
    assert "A house" in en.text and 'href="/en/editions/ed-public"' in en.text and "Main sponsor" in en.text
    fr = await client.get("/fr/producteurs")
    assert 'href="/fr/editions-precedentes/ed-public"' in fr.text and "Sponsor principal" in fr.text
    assert 'lang="fr"' in fr.text

    body = en.text.lower().split("</head>")[1]
    for forbidden in ("register", "book", "ticket", "reserv"):
        assert forbidden not in body, forbidden

    entries = _parse((await client.get("/sitemap.xml")).text)
    assert_valid_sitemap(entries)
    assert {f"{BASE}/producenten", f"{BASE}/en/producers", f"{BASE}/fr/producteurs"} <= set(entries)


async def test_a_wrong_locale_slug_redirects_to_the_locale_s_own(client):
    redirect = await client.get("/en/producenten", follow_redirects=False)
    assert redirect.status_code == 301 and redirect.headers["location"] == "/en/producers"
    other = await client.get("/fr/producers", follow_redirects=False)
    assert other.status_code == 301 and other.headers["location"] == "/fr/producteurs"


async def test_unpublishing_the_edition_removes_the_page_and_the_sitemap_entry(client):
    venue_id = await _venue(client)
    producer = await _organization(client, "Ayala")
    await _edition(client, venue_id, "ed-public", lineup=[{"organization_id": producer, "role": "producer"}])
    public_render_cache.invalidate()
    assert (await client.get("/en/producers")).status_code == 200

    await client.put("/api/editions/ed-public", json={"published": False}, headers=ADMIN_HEADERS)
    public_render_cache.invalidate()
    assert (await client.get("/en/producers")).status_code == 404
    assert not any("producers" in url for url in _parse((await client.get("/sitemap.xml")).text))


async def test_changing_an_organisation_refreshes_the_page_at_once(client):
    venue_id = await _venue(client)
    producer = await _organization(client, "Ayala")
    await _edition(client, venue_id, "ed-public", lineup=[{"organization_id": producer, "role": "producer"}])
    public_render_cache.invalidate()
    assert "Ayala" in (await client.get("/en/producers")).text

    renamed = await client.put(f"/api/organizations/{producer}", json={"name": "Ayala Maison"}, headers=ADMIN_HEADERS)
    assert renamed.status_code == 200, renamed.text
    assert "Ayala Maison" in (await client.get("/en/producers")).text

    assert (await client.delete(f"/api/organizations/{producer}", headers=ADMIN_HEADERS)).status_code == 204
    assert (await client.get("/en/producers")).status_code == 404
