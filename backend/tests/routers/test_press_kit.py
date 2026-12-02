"""Press kit downloads (#1806): admin management, publication, the public list, the guarded download, the page."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.models import AuditEntry, ContentPage, PressKitItem
from app.services import content_pages_service
from app.services.public_render_cache import public_render_cache
from tests.helpers import ADMIN_HEADERS
from tests.press_kit_helpers import (
    add_item,
    add_published_item,
    pdf_bytes,
    png_bytes,
    upload_file,
    zip_bytes,
)
from tests.services.test_public_page_registry import _parse, assert_valid_sitemap

_FIXTURE_DIST = Path(__file__).parents[1] / "fixtures" / "frontend_dist"
BASE = settings.public_url.rstrip("/")
PAGES = ("/pers", "/en/press", "/fr/presse")


@pytest.fixture(autouse=True)
def _use_fixture_shell(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "frontend_dist_path", str(_FIXTURE_DIST))
    monkeypatch.setattr(settings, "press_kit_root", str(tmp_path / "press-kit"))


@pytest.fixture(autouse=True)
async def _seeded(db_session):
    """What migration 028 (and the startup of a development instance) leaves: the introduction, as a draft."""
    await content_pages_service.ensure_pages(db_session)
    public_render_cache.invalidate()


async def edit(client, item_id, **fields):
    return await client.put(f"/api/press-kit/{item_id}", json=fields, headers=ADMIN_HEADERS)


async def published(client, locale="nl"):
    response = await client.get("/api/press-kit/published", params={"locale": locale})
    assert response.status_code == 200, response.text
    return response.json()


async def publish_intro(client, **fields):
    body = {"body_nl": "Welkom bij de **persmap**.", "published": True, **fields}
    response = await client.put("/api/content-pages/press", json=body, headers=ADMIN_HEADERS)
    assert response.status_code == 200, response.text


# --- Access -----------------------------------------------------------------------------------------------------


async def test_the_admin_endpoints_require_a_session(unauth_client):
    assert (await unauth_client.get("/api/press-kit")).status_code == 401
    assert (await unauth_client.post("/api/press-kit", json={"title_nl": "x"})).status_code == 401
    assert (await unauth_client.put("/api/press-kit/x", json={"published": True})).status_code == 401
    assert (await unauth_client.delete("/api/press-kit/x")).status_code == 401
    assert (await unauth_client.post("/api/press-kit/x/file")).status_code == 401
    assert (await unauth_client.post("/api/press-kit/reorder", json={"ordered_ids": ["x"]})).status_code == 401
    assert (await unauth_client.get("/api/press-kit/x/file")).status_code == 401


async def test_the_admin_endpoints_require_the_admin_role(forbidden_client):
    assert (await forbidden_client.get("/api/press-kit")).status_code == 403
    assert (await forbidden_client.post("/api/press-kit", json={"title_nl": "x"})).status_code == 403
    assert (await forbidden_client.put("/api/press-kit/x", json={"published": True})).status_code == 403
    assert (await forbidden_client.delete("/api/press-kit/x")).status_code == 403
    assert (await forbidden_client.post("/api/press-kit/x/file")).status_code == 403
    assert (await forbidden_client.post("/api/press-kit/reorder", json={"ordered_ids": ["x"]})).status_code == 403
    assert (await forbidden_client.get("/api/press-kit/x/file")).status_code == 403


async def test_the_public_read_needs_no_session_and_is_cacheable(unauth_client):
    response = await unauth_client.get("/api/press-kit/published")
    assert response.status_code == 200 and response.json() == []
    assert response.headers["cache-control"] == "public, max-age=60"


# --- Drafts, publishing and the file ----------------------------------------------------------------------------


async def test_a_new_item_is_an_unpublished_draft_without_a_file_that_the_public_never_sees(client):
    item = await add_item(client)
    assert item["published"] is False and item["file_type"] is None and item["file_size"] is None
    assert "file" not in item  # the storage name is never exposed
    assert await published(client) == []
    assert (await client.get(f"/api/press-kit/{item['id']}/download")).status_code == 404


async def test_an_item_cannot_be_published_without_a_file_and_can_once_it_has_one(client):
    item = await add_item(client)
    refused = await edit(client, item["id"], published=True)
    assert refused.status_code == 400 and refused.json()["code"] == "press_kit_file_required"
    assert (await upload_file(client, item["id"])).status_code == 200
    assert (await edit(client, item["id"], published=True)).json()["published"] is True


async def test_publish_and_unpublish_toggle_every_public_surface_and_keep_the_item(client):
    item = await add_published_item(client, title_nl="Logo")
    assert [entry["id"] for entry in await published(client)] == [item["id"]]
    assert (await client.get("/pers")).status_code == 200

    assert (await edit(client, item["id"], published=False)).json()["published"] is False
    assert await published(client) == []
    assert (await client.get("/pers")).status_code == 404
    assert [entry["id"] for entry in (await client.get("/api/press-kit", headers=ADMIN_HEADERS)).json()] == [item["id"]]
    assert (await edit(client, item["id"], published=True)).json()["published"] is True
    assert (await edit(client, item["id"], published=True)).status_code == 200  # twice converges


async def test_a_partial_update_leaves_omitted_fields_alone_and_empty_text_clears_a_translation(client):
    item = await add_item(client, title_en="Logo", description_nl="Beschrijving", description_fr="Description")
    updated = (await edit(client, item["id"], description_nl="Nieuw", title_en="", description_fr="  ")).json()
    assert updated["description_nl"] == "Nieuw"
    assert updated["title_en"] is None and updated["description_fr"] is None
    assert updated["title_nl"] == "Logo Champagnefestival"
    assert (await edit(client, item["id"], published=None)).json()["published"] is False


async def test_the_dutch_title_is_required_and_cannot_be_cleared(client):
    for body in ({"title_nl": ""}, {"title_nl": "   "}, {}):
        assert (await client.post("/api/press-kit", json=body, headers=ADMIN_HEADERS)).status_code == 422
    item = await add_item(client)
    for value in ("", "  ", None):
        assert (await edit(client, item["id"], title_nl=value)).status_code == 422


async def test_unknown_fields_and_an_unknown_item_are_refused(client):
    item = await add_item(client)
    assert (await edit(client, item["id"], file="x.png")).status_code == 422
    assert (await edit(client, item["id"], position=5)).status_code == 422
    assert (
        await client.post("/api/press-kit", json={"title_nl": "x", "published": True}, headers=ADMIN_HEADERS)
    ).status_code == 422
    for response in (
        await edit(client, "missing", published=False),
        await client.delete("/api/press-kit/missing", headers=ADMIN_HEADERS),
    ):
        assert response.status_code == 404 and response.json()["code"] == "press_kit_item_not_found"


async def test_text_is_bounded(client):
    assert (await client.post("/api/press-kit", json={"title_nl": "x" * 201}, headers=ADMIN_HEADERS)).status_code == 422
    body = {"title_nl": "x", "description_nl": "y" * 2001}
    assert (await client.post("/api/press-kit", json=body, headers=ADMIN_HEADERS)).status_code == 422


async def test_deleting_removes_the_item_everywhere(client):
    item = await add_published_item(client)
    assert (await client.delete(f"/api/press-kit/{item['id']}", headers=ADMIN_HEADERS)).status_code == 204
    assert await published(client) == []
    assert (await client.get("/api/press-kit", headers=ADMIN_HEADERS)).json() == []
    assert (await client.get(f"/api/press-kit/{item['id']}/download")).status_code == 404
    assert (await client.get("/pers")).status_code == 404


async def test_every_change_is_audited_and_the_audit_trail_names_the_item(client, db_session):
    item = await add_item(client)
    await upload_file(client, item["id"])
    await edit(client, item["id"], published=True)
    await client.delete(f"/api/press-kit/{item['id']}", headers=ADMIN_HEADERS)
    entries = (await db_session.scalars(select(AuditEntry).where(AuditEntry.resource_type == "press_kit_item"))).all()
    assert {entry.action for entry in entries} == {
        "press_kit_item_created",
        "press_kit_item_file_updated",
        "press_kit_item_updated",
        "press_kit_item_deleted",
    }
    assert all(entry.resource_id == item["id"] for entry in entries)
    upload = next(entry for entry in entries if entry.action == "press_kit_item_file_updated")
    assert upload.details == {"operation": "upload", "file_type": "image/png", "size": len(png_bytes())}
    assert "file" not in {key for entry in entries for key in entry.details}


async def test_the_table_refuses_a_published_item_without_a_file_and_a_half_described_file(db_session):
    db_session.add(PressKitItem(id="press-bad", title_nl="Slecht", position=0, published=True))
    with pytest.raises(IntegrityError, match="ck_press_kit_items_published_file"):
        await db_session.commit()
    await db_session.rollback()
    db_session.add(PressKitItem(id="press-bad", title_nl="Slecht", position=0, file="x.png"))
    with pytest.raises(IntegrityError, match="ck_press_kit_items_file_details"):
        await db_session.commit()
    await db_session.rollback()


# --- Order ------------------------------------------------------------------------------------------------------


async def test_items_are_appended_and_reordered_all_at_once(client):
    a, b, c = [(await add_published_item(client, title_nl=name))["id"] for name in ("A", "B", "C")]
    assert [item["position"] for item in (await client.get("/api/press-kit", headers=ADMIN_HEADERS)).json()] == [
        0,
        1,
        2,
    ]
    reordered = await client.post("/api/press-kit/reorder", json={"ordered_ids": [c, a, b]}, headers=ADMIN_HEADERS)
    assert reordered.status_code == 200
    assert [item["id"] for item in reordered.json()] == [c, a, b]
    assert [item["title"] for item in await published(client)] == ["C", "A", "B"]


async def test_a_stale_partial_or_duplicated_order_is_refused_and_changes_nothing(client):
    a, b = [(await add_item(client, title_nl=name))["id"] for name in ("A", "B")]
    stale = await client.post("/api/press-kit/reorder", json={"ordered_ids": [a]}, headers=ADMIN_HEADERS)
    assert stale.status_code == 409 and stale.json()["code"] == "press_kit_order_stale"
    unknown = await client.post("/api/press-kit/reorder", json={"ordered_ids": [a, "missing"]}, headers=ADMIN_HEADERS)
    assert unknown.status_code == 409
    duplicate = await client.post("/api/press-kit/reorder", json={"ordered_ids": [a, a, b]}, headers=ADMIN_HEADERS)
    assert duplicate.status_code == 400
    empty = await client.post("/api/press-kit/reorder", json={"ordered_ids": []}, headers=ADMIN_HEADERS)
    assert empty.status_code == 422
    assert [item["id"] for item in (await client.get("/api/press-kit", headers=ADMIN_HEADERS)).json()] == [a, b]


# --- The public read --------------------------------------------------------------------------------------------


async def test_the_public_read_resolves_each_text_for_the_locale_and_describes_the_file(client):
    data = pdf_bytes()
    item = await add_published_item(
        client,
        data,
        title_nl="Persbericht",
        title_en="Press release",
        description_nl="Het persbericht",
        description_fr="Le communiqué",
    )
    await add_item(client, title_nl="Verborgen")  # a draft

    (nl,) = await published(client, "nl")
    assert nl == {
        "id": item["id"],
        "title": "Persbericht",
        "description": "Het persbericht",
        "file_type": "application/pdf",
        "file_size": len(data),
        "download_url": f"/api/press-kit/{item['id']}/download",
    }
    (en,) = await published(client, "en")
    assert en["title"] == "Press release" and en["description"] == "Het persbericht"  # each text falls back alone
    (fr,) = await published(client, "fr")
    assert fr["title"] == "Persbericht" and fr["description"] == "Le communiqué"


# --- Downloads: unpublished files are not served ------------------------------------------------------------------


async def test_a_published_file_downloads_as_a_safe_attachment_with_the_sniffed_type(client):
    data = png_bytes()
    item = await add_published_item(client, data, title_nl="Ĺógo <Champagne>/../festival")
    response = await client.get(f"/api/press-kit/{item['id']}/download")
    assert response.status_code == 200 and response.content == data
    assert response.headers["content-type"] == "image/png"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["content-disposition"] == 'attachment; filename="logo-champagne-festival.png"'
    assert response.headers["cache-control"] == "no-cache" and "sandbox" in response.headers["content-security-policy"]
    # Nobody needs a session for it.


async def test_the_download_name_is_ascii_whatever_the_title_is(client):
    for title, expected in (("../../etc/passwd", "etc-passwd"), ("日本語", "download"), ("a" * 150, "a" * 80)):
        item = await add_published_item(client, title_nl=title)
        header = (await client.get(f"/api/press-kit/{item['id']}/download")).headers["content-disposition"]
        assert header == f'attachment; filename="{expected}.png"', header


async def test_each_kind_is_served_with_its_own_type_and_extension(client):
    for data, media_type, extension in (
        (pdf_bytes(), "application/pdf", "pdf"),
        (zip_bytes(), "application/zip", "zip"),
    ):
        item = await add_published_item(client, data, title_nl="Bestand")
        response = await client.get(f"/api/press-kit/{item['id']}/download")
        assert response.headers["content-type"] == media_type
        assert response.headers["content-disposition"] == f'attachment; filename="bestand.{extension}"'


async def test_an_unpublished_file_cannot_be_downloaded_by_url_and_is_served_again_once_republished(client):
    item = await add_published_item(client)
    url = f"/api/press-kit/{item['id']}/download"
    assert (await client.get(url)).status_code == 200
    await edit(client, item["id"], published=False)
    response = await client.get(url)
    assert response.status_code == 404 and response.json()["code"] == "press_kit_item_not_found"
    assert "content-disposition" not in response.headers
    # The same answer as an unknown item, so a probe learns nothing.
    unknown = await client.get("/api/press-kit/press_nope/download")
    assert unknown.status_code == 404 and unknown.json()["code"] == response.json()["code"]
    await edit(client, item["id"], published=True)
    assert (await client.get(url)).status_code == 200


async def test_a_draft_without_a_file_has_no_download(client):
    item = await add_item(client)
    assert (await client.get(f"/api/press-kit/{item['id']}/download")).status_code == 404
    assert (await client.get(f"/api/press-kit/{item['id']}/file", headers=ADMIN_HEADERS)).status_code == 404


async def test_the_private_directory_is_not_reachable_through_any_public_path(client, tmp_path):
    item = await add_published_item(client)
    stored = (await client.get("/api/press-kit", headers=ADMIN_HEADERS)).json()[0]
    assert "file" not in stored
    name = next((tmp_path / "press-kit").iterdir()).name
    for path in (
        f"/uploads/press-kit/{name}",
        f"/uploads/private/press-kit/{name}",
        f"/uploads/{name}",
        f"/api/press-kit/{name}/download",
        f"/api/press-kit/{item['id']}/{name}",
    ):
        assert (await client.get(path)).status_code == 404, path


async def test_a_missing_file_is_a_404_not_a_crash(client, tmp_path):
    item = await add_published_item(client)
    next((tmp_path / "press-kit").iterdir()).unlink()
    assert (await client.get(f"/api/press-kit/{item['id']}/download")).status_code == 404


async def test_a_symlink_in_the_directory_is_never_served(client, tmp_path):
    item = await add_published_item(client)
    stored = next((tmp_path / "press-kit").iterdir())
    secret = tmp_path / "secret.png"
    secret.write_bytes(png_bytes())
    stored.unlink()
    stored.symlink_to(secret)
    assert (await client.get(f"/api/press-kit/{item['id']}/download")).status_code == 404


async def test_the_etag_lets_a_cache_revalidate_and_a_replacement_changes_it(client):
    item = await add_published_item(client)
    url = f"/api/press-kit/{item['id']}/download"
    first = await client.get(url)
    etag = first.headers["etag"]
    assert (await client.get(url, headers={"If-None-Match": etag})).status_code == 304
    await upload_file(client, item["id"], pdf_bytes())
    assert (await client.get(url, headers={"If-None-Match": etag})).status_code == 200
    # A cache that revalidates learns about an unpublish at once.
    revalidated = await client.get(url)
    await edit(client, item["id"], published=False)
    assert (await client.get(url, headers={"If-None-Match": revalidated.headers["etag"]})).status_code == 404


async def test_an_admin_can_download_an_unpublished_file_to_check_it(client):
    item = await add_published_item(client)
    await edit(client, item["id"], published=False)
    response = await client.get(f"/api/press-kit/{item['id']}/file", headers=ADMIN_HEADERS)
    assert response.status_code == 200 and response.headers["content-disposition"].startswith("attachment;")
    assert (await client.get(f"/api/press-kit/{item['id']}/file", headers=ADMIN_HEADERS)).content == png_bytes()


# --- The page ----------------------------------------------------------------------------------------------------


async def test_the_pages_answer_404_while_there_is_no_published_download_and_no_published_intro(client):
    await add_item(client)  # a draft
    for path in PAGES:
        assert (await client.get(path)).status_code == 404, path
    assert not any("pers" in url or "press" in url for url in _parse((await client.get("/sitemap.xml")).text))


async def test_the_page_lists_the_downloads_in_order_with_type_size_and_a_contact_link(client):
    await add_published_item(client, pdf_bytes(), title_nl="Persbericht", title_en="Press release")
    second = await add_published_item(
        client, zip_bytes(), title_nl="<script>alert(1)</script> Logo's", description_nl='Alles "in" <b>één</b> ZIP'
    )
    await add_item(client, title_nl="Verborgen")

    nl = await client.get("/pers")
    assert nl.status_code == 200
    assert "<title>Persmap — Champagnefestival</title>" in nl.text
    assert "Verborgen" not in nl.text
    assert nl.text.index("Persbericht") < nl.text.index("alert(1)")
    assert f'href="/api/press-kit/{second["id"]}/download"' in nl.text
    assert "(ZIP-bestand," in nl.text and "(PDF," in nl.text
    # Free text is escaped, never markup.
    assert "<script>alert(1)" not in nl.text.split("</head>")[1]
    assert "&lt;b&gt;één&lt;/b&gt;" in nl.text
    assert 'href="/#contact"' in nl.text

    en = await client.get("/en/press")
    assert "<title>Press kit — Champagnefestival</title>" in en.text
    assert "Press release" in en.text and "(ZIP file," in en.text and 'href="/en#contact"' in en.text
    fr = await client.get("/fr/presse")
    assert "<title>Dossier de presse — Champagnefestival</title>" in fr.text and "Fichier ZIP" in fr.text

    body = en.text.lower().split("</head>")[1]
    for forbidden in ("register", "book", "ticket", "reserv"):
        assert forbidden not in body, forbidden


async def test_the_intro_comes_from_the_managed_content_page_and_alone_it_is_enough(client):
    await publish_intro(client, body_en="Welcome to the **press kit**.", title_en="Press kit")
    nl = await client.get("/pers")
    assert nl.status_code == 200 and "<strong>persmap</strong>" in nl.text
    en = await client.get("/en/press")
    assert "<strong>press kit</strong>" in en.text
    fr = await client.get("/fr/presse")
    assert 'lang="nl"' in fr.text and "<strong>persmap</strong>" in fr.text  # no French text: Dutch, marked as such
    assert 'content="Welkom bij de persmap.' in nl.text  # the meta description is the start of the intro
    assert "<ul>" not in nl.text.split("</h1>")[1].split("<p><a")[0].split("</div>", 1)[-1]


async def test_downloads_alone_are_enough_and_an_unpublished_intro_is_not_shown(client):
    await publish_intro(client)
    await client.put("/api/content-pages/press", json={"published": False}, headers=ADMIN_HEADERS)
    await add_published_item(client)
    page = await client.get("/pers")
    assert page.status_code == 200 and "persmap</strong>" not in page.text


async def test_the_page_has_canonical_and_hreflang_links_and_is_in_the_sitemap_only_while_it_has_content(client):
    item = await add_published_item(client)
    page = (await client.get("/pers")).text
    assert f'<link rel="canonical" href="{BASE}/pers"' in page
    for hreflang, href in (
        ("nl", f"{BASE}/pers"),
        ("en", f"{BASE}/en/press"),
        ("fr", f"{BASE}/fr/presse"),
        ("x-default", f"{BASE}/pers"),
    ):
        assert f'<link rel="alternate" hreflang="{hreflang}" href="{href}">' in page
    entries = _parse((await client.get("/sitemap.xml")).text)
    assert_valid_sitemap(entries)
    assert {f"{BASE}/pers", f"{BASE}/en/press", f"{BASE}/fr/presse"} <= set(entries)

    await edit(client, item["id"], published=False)
    assert not any(
        url.endswith(("/pers", "/press", "/presse")) for url in _parse((await client.get("/sitemap.xml")).text)
    )


async def test_the_introduction_is_not_a_page_of_its_own(client):
    await publish_intro(client)
    # `press` is served by the press kit page, not by a second standalone page for the same text.
    for path in ("/api/content-pages/published/press",):
        assert (await client.get(path)).status_code == 200
    assert [entry["key"] for entry in (await client.get("/api/content-pages/published")).json()] == ["press"]
    assert (await client.get("/pers")).status_code == 200
    assert sum(1 for url in _parse((await client.get("/sitemap.xml")).text) if url.endswith("/pers")) == 1


async def test_a_wrong_locale_slug_redirects_to_the_locale_s_own(client):
    redirect = await client.get("/en/pers", follow_redirects=False)
    assert redirect.status_code == 301 and redirect.headers["location"] == "/en/press"
    other = await client.get("/fr/press", follow_redirects=False)
    assert other.status_code == 301 and other.headers["location"] == "/fr/presse"


async def test_the_press_content_page_is_seeded_as_an_unpublished_draft(client, db_session):
    page = await db_session.get(ContentPage, "press")
    assert page is not None and page.published is False
    assert (page.title_nl, page.title_fr, page.title_en) == ("Persmap", "Dossier de presse", "Press kit")


def test_the_slugs_equal_the_navigation_item_and_the_router_paths_of_the_frontend():
    frontend = Path(__file__).parents[3] / "frontend" / "src"
    navigation = (frontend / "config" / "navigation.ts").read_text(encoding="utf-8")
    router = (frontend / "app" / "router.tsx").read_text(encoding="utf-8")
    assert 'id: "press"' in navigation
    assert 'slugs: { nl: "pers", en: "press", fr: "presse" }' in navigation
    for path in PAGES:
        assert f'"{path}"' in router


def test_the_server_text_equals_the_translation_files():
    from app.services.frontend_i18n_snippets import (
        PRESS_CONTACT,
        PRESS_FILE_TYPE_LABEL,
        PRESS_LEAD,
        PRESS_TITLE,
    )

    messages_dir = Path(__file__).parents[3] / "frontend" / "messages"
    for locale in ("nl", "en", "fr"):
        messages = json.loads((messages_dir / f"{locale}.json").read_text(encoding="utf-8"))
        assert messages["press_title"] == PRESS_TITLE[locale] == messages["nav_press"]
        assert messages["press_lead"] == PRESS_LEAD[locale]
        assert messages["press_contact"] == PRESS_CONTACT[locale]
        for group, labels in PRESS_FILE_TYPE_LABEL.items():
            assert messages[f"press_file_type_{group}"] == labels[locale]


def test_file_sizes_read_like_the_browser_prints_them():
    from app.services.frontend_i18n_snippets import format_file_size

    assert format_file_size(0, "nl") == "0 B" and format_file_size(1023, "en") == "1023 B"
    assert format_file_size(1536, "en") == "1.5 KB" and format_file_size(1536, "fr") == "1,5 KB"
    assert format_file_size(1024 * 1024, "nl") == "1 MB" and format_file_size(25 * 1024 * 1024, "en") == "25 MB"
    assert format_file_size(3 * 1024**3, "en") == "3 GB"
