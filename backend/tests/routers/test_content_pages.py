"""Managed text pages, History and Practical information (#1802): editing, publication and the public pages."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.models import AuditEntry, ContentPage
from app.services import content_pages_service
from app.services.content_page_defs import (
    CONTENT_PAGE_DEFINITIONS,
    DEFINITIONS_BY_KEY,
    HISTORY,
    PRACTICAL_INFORMATION,
    PRESS,
)
from app.services.public_render_cache import public_render_cache
from tests.helpers import ADMIN_HEADERS
from tests.services.test_public_page_registry import _parse, assert_valid_sitemap

_FIXTURE_DIST = Path(__file__).parents[1] / "fixtures" / "frontend_dist"
BASE = settings.public_url.rstrip("/")


@pytest.fixture(autouse=True)
def _use_fixture_shell(monkeypatch):
    monkeypatch.setattr(settings, "frontend_dist_path", str(_FIXTURE_DIST))


@pytest.fixture(autouse=True)
async def _seeded(db_session):
    """What migration 025 (and the startup of a development instance) leaves: both pages, as drafts."""
    await content_pages_service.ensure_pages(db_session)
    public_render_cache.invalidate()


async def _edit(client, key: str, **fields):
    return await client.put(f"/api/content-pages/{key}", json=fields, headers=ADMIN_HEADERS)


async def _publish(client, key: str = "history", **fields):
    response = await _edit(client, key, body_nl="Een lange geschiedenis.", published=True, **fields)
    assert response.status_code == 200, response.text
    public_render_cache.invalidate()
    return response.json()


# --- The seed ------------------------------------------------------------------------------------


async def test_every_page_starts_as_unpublished_drafts_with_a_title_in_every_language(client):
    pages = (await client.get("/api/content-pages", headers=ADMIN_HEADERS)).json()
    assert [page["key"] for page in pages] == ["history", "practical-information", "press"]
    for page, definition in zip(pages, CONTENT_PAGE_DEFINITIONS, strict=True):
        assert page["published"] is False and page["body_nl"] == ""
        assert (page["title_nl"], page["title_fr"], page["title_en"]) == (
            definition.titles["nl"],
            definition.titles["fr"],
            definition.titles["en"],
        )


async def test_ensure_pages_is_idempotent_and_never_overwrites_an_edit(client, db_session):
    await _edit(client, "history", title_nl="Onze geschiedenis")
    await content_pages_service.ensure_pages(db_session)
    pages = {page["key"]: page for page in (await client.get("/api/content-pages", headers=ADMIN_HEADERS)).json()}
    assert pages["history"]["title_nl"] == "Onze geschiedenis"
    assert len(pages) == len(CONTENT_PAGE_DEFINITIONS)


# --- Admin editing -------------------------------------------------------------------------------


async def test_the_admin_endpoints_require_a_session(unauth_client):
    assert (await unauth_client.get("/api/content-pages")).status_code == 401
    assert (await unauth_client.put("/api/content-pages/history", json={})).status_code == 401


async def test_the_admin_endpoints_require_the_admin_role(forbidden_client):
    assert (await forbidden_client.get("/api/content-pages")).status_code == 403
    assert (await forbidden_client.put("/api/content-pages/history", json={"published": True})).status_code == 403


async def test_an_admin_edits_every_language_and_clears_a_translation(client):
    response = await _edit(
        client,
        "history",
        title_nl="Geschiedenis",
        title_fr="Histoire",
        title_en="History",
        body_nl="Dutch text",
        body_fr="Texte français",
        body_en="English text",
    )
    assert response.status_code == 200
    page = response.json()
    assert (page["body_nl"], page["body_fr"], page["body_en"]) == ("Dutch text", "Texte français", "English text")

    cleared = (await _edit(client, "history", body_fr="  ", title_en="")).json()
    assert cleared["body_fr"] is None and cleared["title_en"] is None
    assert cleared["body_en"] == "English text" and cleared["body_nl"] == "Dutch text"


async def test_an_omitted_field_is_left_alone_and_the_dutch_title_cannot_be_cleared(client):
    await _edit(client, "history", body_nl="Tekst", published=True)
    untouched = (await _edit(client, "history", title_fr="Histoire du festival")).json()
    assert untouched["published"] is True and untouched["body_nl"] == "Tekst"

    refused = await _edit(client, "history", title_nl="   ")
    assert refused.status_code == 400 and refused.json()["code"] == "content_page_title_required"


async def test_a_page_cannot_be_published_without_dutch_text(client):
    refused = await _edit(client, "history", published=True)
    assert refused.status_code == 400 and refused.json()["code"] == "content_page_body_required"
    assert (await client.get("/api/content-pages", headers=ADMIN_HEADERS)).json()[0]["published"] is False

    await _publish(client)
    emptied = await _edit(client, "history", body_nl="")
    assert emptied.status_code == 400 and emptied.json()["code"] == "content_page_body_required"
    assert (await _edit(client, "history", body_nl="", published=False)).status_code == 200


async def test_an_unknown_page_and_unknown_fields_are_refused(client):
    unknown = await _edit(client, "press-kit", title_nl="Persmap")
    assert unknown.status_code == 404 and unknown.json()["code"] == "content_page_not_found"
    assert (await _edit(client, "history", slug="nieuw")).status_code == 422
    assert (await _edit(client, "history", active=True)).status_code == 422


async def test_publishing_twice_converges_and_each_edit_is_audited(client, db_session):
    first = await _publish(client)
    second = await _publish(client)
    assert first["published"] is True and second["published"] is True
    entries = (
        (await db_session.execute(select(AuditEntry).where(AuditEntry.resource_type == "content_page"))).scalars().all()
    )
    assert {entry.action for entry in entries} == {"content_page_updated"}
    assert all(entry.resource_id == "history" for entry in entries)
    assert entries[0].details["published"] is True


async def test_a_page_missing_from_an_unseeded_database_is_started_as_a_draft_when_edited(client, db_session):
    row = await db_session.get(ContentPage, "practical-information")
    await db_session.delete(row)
    await db_session.commit()
    assert [page["key"] for page in (await client.get("/api/content-pages", headers=ADMIN_HEADERS)).json()] == [
        "history",
        "press",
    ]
    response = await _edit(client, "practical-information", body_nl="Praktisch")
    assert response.status_code == 200
    assert response.json()["published"] is False
    assert response.json()["title_en"] == DEFINITIONS_BY_KEY["practical-information"].titles["en"]


# --- The public API ------------------------------------------------------------------------------


async def test_unpublished_pages_are_not_public(client):
    assert (await client.get("/api/content-pages/published")).json() == []
    response = await client.get("/api/content-pages/published/history")
    assert response.status_code == 404 and response.json()["code"] == "content_page_not_found"
    assert (await client.get("/api/content-pages/published/unknown")).status_code == 404


async def test_a_published_page_is_listed_and_read_in_the_requested_locale_with_a_dutch_fallback(client):
    await _edit(
        client,
        "history",
        title_fr="Histoire",
        title_en="History",
        body_fr="Texte français",
    )
    await _publish(client)

    listed = (await client.get("/api/content-pages/published?locale=en")).json()
    assert listed == [{"key": "history", "title": "Geschiedenis"}]  # no English body: the page reads in Dutch

    fr = (await client.get("/api/content-pages/published/history?locale=fr")).json()
    assert (fr["title"], fr["locale"], fr["html"]) == ("Histoire", "fr", "<p>Texte français</p>\n")
    en = (await client.get("/api/content-pages/published/history?locale=en")).json()
    assert (en["title"], en["locale"], en["html"]) == ("Geschiedenis", "nl", "<p>Een lange geschiedenis.</p>\n")
    nl = (await client.get("/api/content-pages/published/history")).json()
    assert nl["locale"] == "nl" and nl["updated_at"]


async def test_unpublishing_removes_the_page_but_keeps_its_text(client):
    await _publish(client)
    await _edit(client, "history", published=False)
    assert (await client.get("/api/content-pages/published")).json() == []
    assert (await client.get("/api/content-pages/published/history")).status_code == 404
    assert (await client.get("/api/content-pages", headers=ADMIN_HEADERS)).json()[0]["body_nl"] == (
        "Een lange geschiedenis."
    )


# --- Sanitised Markdown --------------------------------------------------------------------------


async def test_markdown_is_sanitised_scripts_are_escaped_and_images_become_links(client):
    await _edit(
        client,
        "history",
        body_nl=(
            "## Begin\n\n<script>alert(1)</script>\n\n"
            "[onveilig](javascript:alert(1)) en [data](data:text/html;base64,AAAA) "
            "en [veilig](https://example.com)\n\n"
            '<img src=x onerror=alert(1)> ![plaatje](https://example.com/a.png)\n\n<a href="https://evil" onclick="x()">raw</a>'
        ),
        published=True,
    )
    html = (await client.get("/api/content-pages/published/history")).json()["html"]
    assert "<script" not in html and "&lt;script&gt;" in html
    # An unsafe link is not a link: neither href survives, and an image is only a link.
    assert 'href="javascript' not in html and 'href="data' not in html
    assert "<img" not in html and 'src="' not in html
    assert '<a href="https://evil"' not in html and "<a onclick" not in html
    assert 'href="https://example.com"' in html and 'rel="noopener noreferrer nofollow"' in html
    assert 'href="https://example.com/a.png"' in html
    assert "<h2>Begin</h2>" in html


# --- The server-rendered pages and the sitemap ---------------------------------------------------


async def test_unpublished_pages_answer_404_and_are_not_in_the_sitemap(client):
    for path in ("/geschiedenis", "/en/history", "/fr/histoire", "/praktisch", "/en/practical-information"):
        assert (await client.get(path)).status_code == 404, path
    entries = _parse((await client.get("/sitemap.xml")).text)
    assert not any("geschiedenis" in url or "history" in url or "praktisch" in url for url in entries)


async def test_a_published_page_is_rendered_per_locale_with_its_translated_slug_and_metadata(client):
    await _edit(client, "history", title_en="History", body_en="The *story* of the festival", title_fr="Histoire")
    await _publish(client)

    nl = await client.get("/geschiedenis")
    assert nl.status_code == 200
    assert "<title>Geschiedenis — Champagnefestival</title>" in nl.text
    assert "<h1>Geschiedenis</h1>" in nl.text and "Een lange geschiedenis." in nl.text
    assert f'<link rel="canonical" href="{BASE}/geschiedenis"' in nl.text
    assert 'lang="nl"' in nl.text
    for hreflang, href in (
        ("nl", f"{BASE}/geschiedenis"),
        ("en", f"{BASE}/en/history"),
        ("fr", f"{BASE}/fr/histoire"),
        ("x-default", f"{BASE}/geschiedenis"),
    ):
        assert f'<link rel="alternate" hreflang="{hreflang}" href="{href}">' in nl.text

    en = await client.get("/en/history")
    assert "<title>History — Champagnefestival</title>" in en.text
    assert "<em>story</em>" in en.text and 'lang="en"' in en.text
    assert f'<link rel="canonical" href="{BASE}/en/history"' in en.text
    assert 'content="The story of the festival"' in en.text  # the description is the start of the plain text

    # The French title has no French body, so the page reads in Dutch and says so.
    fr = await client.get("/fr/histoire")
    assert fr.status_code == 200 and "Een lange geschiedenis." in fr.text and 'lang="nl"' in fr.text
    assert f'<link rel="canonical" href="{BASE}/fr/histoire"' in fr.text

    # A published page does not publish the other one.
    assert (await client.get("/praktisch")).status_code == 404


async def test_a_wrong_locale_slug_redirects_to_the_locale_s_own(client):
    redirect = await client.get("/en/geschiedenis", follow_redirects=False)
    assert redirect.status_code == 301 and redirect.headers["location"] == "/en/history"
    redirect = await client.get("/fr/practical-information", follow_redirects=False)
    assert redirect.status_code == 301 and redirect.headers["location"] == "/fr/pratique"


async def test_the_practical_information_page_uses_its_own_slugs(client):
    await _publish(client, "practical-information")
    assert (await client.get("/praktisch")).status_code == 200
    assert (await client.get("/en/practical-information")).status_code == 200
    assert (await client.get("/fr/pratique")).status_code == 200
    assert (await client.get("/geschiedenis")).status_code == 404


async def test_the_sitemap_lists_a_published_page_in_every_language_and_drops_it_when_unpublished(client):
    await _publish(client)
    entries = _parse((await client.get("/sitemap.xml")).text)
    assert_valid_sitemap(entries)
    assert {f"{BASE}/geschiedenis", f"{BASE}/en/history", f"{BASE}/fr/histoire"} <= set(entries)
    assert not any("praktisch" in url or "practical" in url for url in entries)

    await _edit(client, "history", published=False)
    public_render_cache.invalidate()
    assert not any("history" in url for url in _parse((await client.get("/sitemap.xml")).text))
    assert (await client.get("/en/history")).status_code == 404


async def test_markup_in_the_text_is_escaped_in_the_server_fragment(client):
    await _edit(client, "history", title_nl="<b>Titel</b>", body_nl="<script>x</script>", published=True)
    public_render_cache.invalidate()
    page = await client.get("/geschiedenis")
    assert "<script>x</script>" not in page.text and "&lt;script&gt;x&lt;/script&gt;" in page.text
    assert "<b>Titel</b>" not in page.text and "&lt;b&gt;Titel&lt;/b&gt;" in page.text


async def test_the_page_has_no_registration_call_to_action(client):
    await _publish(client)
    body = (await client.get("/geschiedenis")).text.lower().split("</head>")[1]
    for forbidden in ("registreer", "inschrijv", "reserv", "register", "ticket"):
        assert forbidden not in body, forbidden


def test_the_slugs_equal_the_navigation_items_and_the_router_paths_of_the_frontend():
    frontend = Path(__file__).parents[3] / "frontend" / "src"
    navigation = (frontend / "config" / "navigation.ts").read_text()
    router = (frontend / "app" / "router.tsx").read_text()
    for definition in CONTENT_PAGE_DEFINITIONS:
        slugs = definition.slugs
        assert f'id: "{definition.key}"' in navigation
        assert f'slugs: {{ nl: "{slugs["nl"]}", en: "{slugs["en"]}", fr: "{slugs["fr"]}" }}' in navigation
        for locale, prefix in (("nl", ""), ("en", "/en"), ("fr", "/fr")):
            assert f'"{prefix}/{slugs[locale]}"' in router


def test_the_migration_seed_titles_equal_the_definitions():
    versions = Path(__file__).parents[2] / "alembic" / "versions"
    migration = (versions / "025_content_pages.py").read_text()
    for definition in (HISTORY, PRACTICAL_INFORMATION):
        titles = definition.titles
        assert f'("{definition.key}", "{titles["nl"]}", "{titles["fr"]}", "{titles["en"]}")' in migration
    # The press kit's introduction (#1806) is seeded by revision 028.
    press = (versions / "028_press_kit_items.py").read_text()
    assert (
        f'"title_nl": "{PRESS.titles["nl"]}", "title_fr": "{PRESS.titles["fr"]}", "title_en": "{PRESS.titles["en"]}"'
        in press
    )


async def test_the_text_keeps_the_indentation_of_its_first_line_and_drops_blank_lines_around_it(client):
    page = (await _edit(client, "history", body_nl="\n  \n    code\n\nmore\n\n \n")).json()
    assert page["body_nl"] == "    code\n\nmore"
    assert (await _edit(client, "history", body_fr="  \n ")).json()["body_fr"] is None


async def test_the_public_endpoints_are_cacheable_for_a_minute(client):
    await _publish(client)
    for path in ("/api/content-pages/published", "/api/content-pages/published/history"):
        assert (await client.get(path)).headers["cache-control"] == "public, max-age=60"
