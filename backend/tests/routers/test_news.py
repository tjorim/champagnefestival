"""Press mentions for the "In the news" page (#1805): admin management, publication, the public page."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.models import AuditEntry, NewsItem
from app.services.public_render_cache import public_render_cache
from tests.helpers import ADMIN_HEADERS
from tests.services.test_public_page_registry import _parse, assert_valid_sitemap

_FIXTURE_DIST = Path(__file__).parents[1] / "fixtures" / "frontend_dist"
BASE = settings.public_url.rstrip("/")


@pytest.fixture(autouse=True)
def _use_fixture_shell(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "frontend_dist_path", str(_FIXTURE_DIST))
    monkeypatch.setattr(settings, "news_image_public_root", str(tmp_path / "news"))


@pytest.fixture(autouse=True)
def _fresh_render_cache():
    public_render_cache.invalidate()


def payload(**overrides):
    body = {
        "title_nl": "Champagnefestival lokt duizenden bezoekers",
        "outlet": "Het Nieuwsblad",
        "published_on": "2025-03-10",
        "url": "https://www.nieuwsblad.example/artikel/1",
    }
    body.update(overrides)
    return body


async def add(client, **overrides):
    response = await client.post("/api/news", json=payload(**overrides), headers=ADMIN_HEADERS)
    assert response.status_code == 201, response.text
    return response.json()


async def edit(client, item_id, **fields):
    return await client.put(f"/api/news/{item_id}", json=fields, headers=ADMIN_HEADERS)


async def published(client, locale="nl"):
    response = await client.get("/api/news/published", params={"locale": locale})
    assert response.status_code == 200, response.text
    return response.json()


# --- Access -----------------------------------------------------------------------------------------------------


async def test_the_admin_endpoints_require_a_session(unauth_client):
    assert (await unauth_client.get("/api/news")).status_code == 401
    assert (await unauth_client.post("/api/news", json=payload())).status_code == 401
    assert (await unauth_client.put("/api/news/x", json={"published": True})).status_code == 401
    assert (await unauth_client.delete("/api/news/x")).status_code == 401
    assert (await unauth_client.post("/api/news/x/image")).status_code == 401
    assert (await unauth_client.delete("/api/news/x/image")).status_code == 401


async def test_the_admin_endpoints_require_the_admin_role(forbidden_client):
    assert (await forbidden_client.get("/api/news")).status_code == 403
    assert (await forbidden_client.post("/api/news", json=payload())).status_code == 403
    assert (await forbidden_client.put("/api/news/x", json={"published": True})).status_code == 403
    assert (await forbidden_client.delete("/api/news/x")).status_code == 403
    assert (await forbidden_client.post("/api/news/x/image")).status_code == 403
    assert (await forbidden_client.delete("/api/news/x/image")).status_code == 403


async def test_the_public_read_needs_no_session_and_is_cacheable(unauth_client):
    response = await unauth_client.get("/api/news/published")
    assert response.status_code == 200 and response.json() == []
    assert response.headers["cache-control"] == "public, max-age=60"


# --- Creating, editing, publishing -------------------------------------------------------------------------------


async def test_a_new_item_is_an_unpublished_draft_that_the_public_never_sees(client):
    item = await add(client, excerpt_nl="Een mooi stuk.")
    assert item["published"] is False and item["image"] is None
    assert item["title_fr"] is None and item["excerpt_nl"] == "Een mooi stuk."
    assert [i["id"] for i in (await client.get("/api/news", headers=ADMIN_HEADERS)).json()] == [item["id"]]

    assert await published(client) == []
    assert (await client.get("/in-de-pers")).status_code == 404
    assert not any("in-de-pers" in url for url in _parse((await client.get("/sitemap.xml")).text))


async def test_publish_and_unpublish_toggle_every_public_surface_and_keep_the_item(client):
    item = await add(client)
    assert (await edit(client, item["id"], published=True)).json()["published"] is True
    assert [i["id"] for i in await published(client)] == [item["id"]]
    assert (await client.get("/in-de-pers")).status_code == 200  # no manual cache invalidation: the write did it

    assert (await edit(client, item["id"], published=False)).json()["published"] is False
    assert await published(client) == []
    assert (await client.get("/in-de-pers")).status_code == 404
    assert not any("in-de-pers" in url for url in _parse((await client.get("/sitemap.xml")).text))
    # Unpublishing keeps the item (and its text) for the admin.
    kept = (await client.get("/api/news", headers=ADMIN_HEADERS)).json()
    assert [i["id"] for i in kept] == [item["id"]] and kept[0]["title_nl"] == item["title_nl"]


async def test_publishing_twice_converges(client):
    item = await add(client)
    first = await edit(client, item["id"], published=True)
    second = await edit(client, item["id"], published=True)
    assert first.json()["published"] is second.json()["published"] is True
    assert len(await published(client)) == 1


async def test_an_item_can_be_created_published(client):
    item = await add(client, published=True)
    assert item["published"] is True and len(await published(client)) == 1


async def test_the_lists_are_newest_article_first_and_editing_the_date_reorders_them(client):
    old = await add(client, title_nl="Oud", published_on="2023-05-01", published=True)
    new = await add(client, title_nl="Nieuw", published_on="2025-03-10", published=True)
    mid = await add(client, title_nl="Midden", published_on="2024-01-15", published=True)

    def order(items):
        return [i["id"] for i in items]

    assert order(await published(client)) == [new["id"], mid["id"], old["id"]]
    assert order((await client.get("/api/news", headers=ADMIN_HEADERS)).json()) == [new["id"], mid["id"], old["id"]]

    await edit(client, old["id"], published_on="2026-01-01")
    assert order(await published(client)) == [old["id"], new["id"], mid["id"]]


async def test_a_partial_update_leaves_omitted_fields_alone_and_empty_text_clears_a_translation(client):
    item = await add(
        client,
        title_fr="Titre",
        title_en="Title",
        excerpt_nl="Uittreksel",
        excerpt_fr="Extrait",
        excerpt_en="Excerpt",
        published=True,
    )
    untouched = (await edit(client, item["id"], outlet="De Standaard")).json()
    assert untouched["outlet"] == "De Standaard" and untouched["title_fr"] == "Titre" and untouched["published"] is True

    cleared = (await edit(client, item["id"], title_fr="  ", excerpt_en="", excerpt_fr="")).json()
    assert cleared["title_fr"] is None and cleared["excerpt_en"] is None and cleared["excerpt_fr"] is None
    assert cleared["title_en"] == "Title" and cleared["excerpt_nl"] == "Uittreksel"

    nothing = (await edit(client, item["id"], published=None)).json()  # an explicit null leaves the flag alone
    assert nothing["published"] is True


@pytest.mark.parametrize("field", ["title_nl", "outlet", "published_on", "url"])
async def test_the_required_fields_cannot_be_cleared(client, field):
    item = await add(client)
    for value in (None, "", "   "):
        refused = await edit(client, item["id"], **{field: value})
        assert refused.status_code == 422, (field, value, refused.text)
    assert (await client.get("/api/news", headers=ADMIN_HEADERS)).json()[0][field] == item[field]


@pytest.mark.parametrize("field", ["title_nl", "outlet", "published_on", "url"])
async def test_the_required_fields_are_required_to_create(client, field):
    body = payload()
    del body[field]
    assert (await client.post("/api/news", json=body, headers=ADMIN_HEADERS)).status_code == 422
    assert (await client.get("/api/news", headers=ADMIN_HEADERS)).json() == []


async def test_unknown_fields_and_an_unknown_item_are_refused(client):
    item = await add(client)
    assert (await edit(client, item["id"], image="/uploads/news/x.jpg")).status_code == 422
    assert (await edit(client, item["id"], published_at="2025-01-01T00:00:00Z")).status_code == 422
    assert (await client.post("/api/news", json=payload(slug="x"), headers=ADMIN_HEADERS)).status_code == 422
    missing = await edit(client, "missing", published=True)
    assert missing.status_code == 404 and missing.json()["code"] == "news_item_not_found"
    assert (await client.delete("/api/news/missing", headers=ADMIN_HEADERS)).status_code == 404


async def test_text_is_bounded(client):
    for field, length in (("title_nl", 301), ("outlet", 201), ("excerpt_nl", 2001)):
        refused = await client.post("/api/news", json=payload(**{field: "x" * length}), headers=ADMIN_HEADERS)
        assert refused.status_code == 422, field


async def test_deleting_removes_the_item_everywhere(client):
    item = await add(client, published=True)
    assert (await client.delete(f"/api/news/{item['id']}", headers=ADMIN_HEADERS)).status_code == 204
    assert (await client.get("/api/news", headers=ADMIN_HEADERS)).json() == []
    assert await published(client) == []
    assert (await client.get("/in-de-pers")).status_code == 404


async def test_every_change_is_audited_and_the_audit_trail_names_the_item(client, db_session):
    item = await add(client)
    await edit(client, item["id"], published=True)
    named = await client.get("/api/audit", params={"resource_type": "news_item"}, headers=ADMIN_HEADERS)
    assert {entry["resource_name"] for entry in named.json()} == {item["title_nl"]}
    await client.delete(f"/api/news/{item['id']}", headers=ADMIN_HEADERS)
    entries = (
        (await db_session.execute(select(AuditEntry).where(AuditEntry.resource_type == "news_item"))).scalars().all()
    )
    assert sorted(entry.action for entry in entries) == ["news_item_created", "news_item_deleted", "news_item_updated"]
    assert all(entry.resource_id == item["id"] for entry in entries)
    updated = next(entry for entry in entries if entry.action == "news_item_updated")
    assert updated.details == {"fields_changed": ["published"], "published": True}


# --- Addresses ---------------------------------------------------------------------------------------------------

REFUSED_ADDRESSES = [
    "javascript:alert(1)",
    "JaVaScRiPt:alert(1)",
    "java\tscript:alert(1)",
    " javascript:alert(1)//https://example.com",
    "data:text/html,<script>alert(1)</script>",
    "vbscript:msgbox(1)",
    "file:///etc/passwd",
    "ftp://example.com/file",
    "mailto:redactie@example.com",
    "tel:+3212345678",
    "//example.com/artikel",
    "/artikel/1",
    "example.com/artikel",
    "www.example.com",
    "https://",
    "http:///artikel",
    "https://user:secret@example.com/",
    "https://user@example.com/",
    "https://exa mple.com/",
    "https://example.com/a b",
    "https://example.com/a\nb",
    "https://example.com/\u0000",
    "https://[::1/",
    "https://example.com/" + "a" * 2048,
    "",
    "   ",
]


@pytest.mark.parametrize("address", REFUSED_ADDRESSES)
async def test_an_address_that_is_not_a_web_address_is_refused_on_create_and_update(client, address):
    refused = await client.post("/api/news", json=payload(url=address), headers=ADMIN_HEADERS)
    assert refused.status_code == 422, address
    item = await add(client)
    refused = await edit(client, item["id"], url=address)
    assert refused.status_code == 422, address
    stored = (await client.get("/api/news", headers=ADMIN_HEADERS)).json()
    assert [i["url"] for i in stored] == [item["url"]]


@pytest.mark.parametrize(
    "address",
    [
        "http://example.com",
        "https://example.com/artikel?id=1&x=y#deel",
        "HTTPS://Example.COM/Artikel",
        "https://nieuws.example.be:8443/a/b.html",
        "https://example.com/" + "a" * 2000,
        "  https://example.com/trimmed  ",
    ],
)
async def test_an_http_or_https_address_is_accepted_and_trimmed(client, address):
    item = await add(client, url=address)
    assert item["url"] == address.strip()


async def test_the_table_refuses_any_other_scheme_too(db_session):
    db_session.add(
        NewsItem(
            id="news-bad",
            title_nl="Slecht",
            outlet="Krant",
            published_on=date(2025, 1, 1),
            url="javascript:alert(1)",
        )
    )
    with pytest.raises(IntegrityError, match="ck_news_items_url_scheme"):
        await db_session.commit()
    await db_session.rollback()


# --- The public read and the page --------------------------------------------------------------------------------


async def test_the_public_read_resolves_each_text_for_the_locale_and_falls_back_to_dutch(client):
    await add(
        client,
        title_fr="Titre",
        title_en="Title",
        excerpt_nl="Uittreksel",
        excerpt_en="Excerpt",
        published=True,
        published_on="2025-03-10",
    )
    await add(client, title_nl="Alleen Nederlands", published=True, published_on="2024-01-01")

    nl = await published(client, "nl")
    assert nl[0]["title"] == "Champagnefestival lokt duizenden bezoekers" and nl[0]["excerpt"] == "Uittreksel"
    en = await published(client, "en")
    assert (en[0]["title"], en[0]["excerpt"]) == ("Title", "Excerpt")
    fr = await published(client, "fr")
    assert (fr[0]["title"], fr[0]["excerpt"]) == ("Titre", "Uittreksel")  # no French excerpt: Dutch
    assert (fr[1]["title"], fr[1]["excerpt"]) == ("Alleen Nederlands", "")
    # Nothing the public should not see: no translations, no flags, no timestamps.
    assert set(nl[0]) == {"id", "title", "outlet", "published_on", "url", "excerpt", "image"}


async def test_the_page_is_rendered_per_locale_grouped_by_year_with_safe_links(client):
    await add(client, title_en="English title", excerpt_en="A quote", published=True, published_on="2025-03-10")
    await add(
        client,
        title_nl="<script>alert(1)</script> Titel",
        outlet='Krant "De <b>Tijd</b>"',
        url='https://example.com/a?b=1&c="x"',
        published=True,
        published_on="2024-11-02",
    )
    await add(client, title_nl="Verborgen", published=False, published_on="2025-06-01")
    await add(client, title_nl="Ouder", published=True, published_on="2024-02-01")

    nl = await client.get("/in-de-pers")
    assert nl.status_code == 200
    assert "<title>In de pers — Champagnefestival</title>" in nl.text
    assert "Verborgen" not in nl.text
    assert nl.text.index("<h2>2025</h2>") < nl.text.index("<h2>2024</h2>")  # newest year first
    assert nl.text.index("Champagnefestival lokt") < nl.text.index("&lt;script&gt;alert(1)&lt;/script&gt; Titel")
    assert nl.text.index("&lt;script&gt;alert(1)&lt;/script&gt; Titel") < nl.text.index("Ouder")
    # Free text is escaped, never markup; links leave the site with a safe rel.
    assert "<script>alert(1)" not in nl.text.split("</head>")[1]
    assert "&lt;b&gt;Tijd&lt;/b&gt;" in nl.text
    assert 'href="https://example.com/a?b=1&amp;c=&quot;x&quot;" rel="noopener noreferrer"' in nl.text
    assert "2 november 2024" in nl.text and "10 maart 2025" in nl.text

    en = await client.get("/en/in-the-news")
    assert "<title>In the news — Champagnefestival</title>" in en.text
    assert "English title" in en.text and "A quote" in en.text and "10 March 2025" in en.text
    fr = await client.get("/fr/dans-la-presse")
    assert "<title>Dans la presse — Champagnefestival</title>" in fr.text and 'lang="fr"' in fr.text

    body = en.text.lower().split("</head>")[1]
    for forbidden in ("register", "book", "ticket", "reserv"):
        assert forbidden not in body, forbidden


async def test_the_page_has_canonical_and_hreflang_links_and_is_in_the_sitemap(client):
    await add(client, published=True)
    page = (await client.get("/in-de-pers")).text
    assert f'<link rel="canonical" href="{BASE}/in-de-pers"' in page
    for hreflang, href in (
        ("nl", f"{BASE}/in-de-pers"),
        ("en", f"{BASE}/en/in-the-news"),
        ("fr", f"{BASE}/fr/dans-la-presse"),
        ("x-default", f"{BASE}/in-de-pers"),
    ):
        assert f'<link rel="alternate" hreflang="{hreflang}" href="{href}">' in page
    entries = _parse((await client.get("/sitemap.xml")).text)
    assert_valid_sitemap(entries)
    assert {f"{BASE}/in-de-pers", f"{BASE}/en/in-the-news", f"{BASE}/fr/dans-la-presse"} <= set(entries)


async def test_the_pages_answer_404_while_nothing_is_published(client):
    for path in ("/in-de-pers", "/en/in-the-news", "/fr/dans-la-presse"):
        assert (await client.get(path)).status_code == 404, path


async def test_a_wrong_locale_slug_redirects_to_the_locale_s_own(client):
    redirect = await client.get("/en/in-de-pers", follow_redirects=False)
    assert redirect.status_code == 301 and redirect.headers["location"] == "/en/in-the-news"
    other = await client.get("/fr/in-the-news", follow_redirects=False)
    assert other.status_code == 301 and other.headers["location"] == "/fr/dans-la-presse"
