"""Photo albums (#1807): admin management, who can see what, the public API, the photo route and the pages."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.models import AuditEntry
from app.services import album_photo_files, photo_albums_service
from app.services.public_render_cache import public_render_cache
from tests.helpers import ADMIN_HEADERS
from tests.photo_album_helpers import (
    add_album,
    add_photo,
    make_edition,
    make_venue,
    publish_album,
    published_album,
)
from tests.services.test_public_page_registry import _parse, assert_valid_sitemap

_FIXTURE_DIST = Path(__file__).parents[1] / "fixtures" / "frontend_dist"
BASE = settings.public_url.rstrip("/")
PAGES = ("/fotos", "/en/photos", "/fr/photos")


@pytest.fixture(autouse=True)
def _use_fixture_shell(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "frontend_dist_path", str(_FIXTURE_DIST))
    monkeypatch.setattr(settings, "photo_album_root", str(tmp_path / "photo-albums"))
    public_render_cache.invalidate()


@pytest.fixture
async def edition(client) -> str:
    await make_edition(client, await make_venue(client), "ed-2024")
    return "ed-2024"


async def public_list(client, locale="nl", **params):
    response = await client.get("/api/photo-albums/published", params={"locale": locale, **params})
    assert response.status_code == 200, response.text
    return response.json()


async def edit(client, album_id, **fields):
    return await client.put(f"/api/photo-albums/{album_id}", json=fields, headers=ADMIN_HEADERS)


# --- Admin: create, edit, delete ---------------------------------------------------------------------------------


async def test_an_album_is_created_as_an_unpublished_draft_without_photos(client, edition):
    album = await add_album(client, edition, title_fr="Soirée d'ouverture", description_nl="  Een sfeerbeeld  ")
    assert album["published"] is False and album["photos"] == [] and album["photo_count"] == 0
    assert album["edition_id"] == edition and album["edition_published"] is True
    assert album["title_fr"] == "Soirée d'ouverture" and album["title_en"] is None
    assert album["description_nl"] == "Een sfeerbeeld"  # trimmed
    assert await public_list(client) == []


async def test_the_dutch_title_and_an_existing_edition_are_required(client, edition):
    blank = await client.post(
        "/api/photo-albums", json={"edition_id": edition, "title_nl": "  "}, headers=ADMIN_HEADERS
    )
    assert blank.status_code == 422
    missing = await client.post("/api/photo-albums", json={"edition_id": edition}, headers=ADMIN_HEADERS)
    assert missing.status_code == 422
    unknown = await client.post(
        "/api/photo-albums", json={"edition_id": "nope", "title_nl": "Album"}, headers=ADMIN_HEADERS
    )
    assert unknown.status_code == 404 and unknown.json()["code"] == "edition_not_found"
    extra = await client.post(
        "/api/photo-albums",
        json={"edition_id": edition, "title_nl": "Album", "published": True},
        headers=ADMIN_HEADERS,
    )
    assert extra.status_code == 422  # an album always starts as a draft


async def test_an_album_is_edited_partially_and_a_blank_translation_clears_it(client, edition):
    album = await add_album(client, edition, title_en="Opening", description_nl="Oud")
    updated = await edit(client, album["id"], title_en="  ", description_nl="Nieuw")
    assert updated.status_code == 200
    assert updated.json()["title_en"] is None and updated.json()["description_nl"] == "Nieuw"
    assert updated.json()["title_nl"] == "Openingsavond"  # omitted: untouched
    assert (await edit(client, album["id"], title_nl="")).status_code == 422
    assert (await edit(client, album["id"], title_nl=None)).status_code == 422
    assert (await edit(client, album["id"], edition_id="other")).status_code == 422  # an album stays in its edition
    assert (await edit(client, "missing", title_nl="X")).json()["code"] == "photo_album_not_found"


async def test_the_list_is_newest_edition_first_and_can_be_narrowed(client, edition):
    await make_edition(client, await make_venue(client), "ed-2022", year=2022, dates=("2022-03-12",))
    old = await add_album(client, "ed-2022", title_nl="Oud")
    first = await add_album(client, edition, title_nl="Eerste")
    second = await add_album(client, edition, title_nl="Tweede")
    rows = (await client.get("/api/photo-albums", headers=ADMIN_HEADERS)).json()
    assert [row["id"] for row in rows] == [first["id"], second["id"], old["id"]]
    assert "photos" not in rows[0]
    narrowed = (await client.get("/api/photo-albums", params={"edition_id": "ed-2022"}, headers=ADMIN_HEADERS)).json()
    assert [row["id"] for row in narrowed] == [old["id"]]


ADMIN_ROUTES = [
    ("get", "/api/photo-albums"),
    ("get", "/api/photo-albums/storage"),
    ("get", "/api/photo-albums/album-1"),
    ("post", "/api/photo-albums"),
    ("put", "/api/photo-albums/album-1"),
    ("delete", "/api/photo-albums/album-1"),
    ("post", "/api/photo-albums/album-1/photos"),
    ("post", "/api/photo-albums/album-1/photos/reorder"),
    ("put", "/api/photo-albums/album-1/photos/photo-1"),
    ("delete", "/api/photo-albums/album-1/photos/photo-1"),
    ("get", "/api/photo-albums/photos/photo-1/480.webp"),
]


@pytest.mark.parametrize(("method", "url"), ADMIN_ROUTES)
async def test_everything_needs_a_session(unauth_client, method, url):
    assert (await getattr(unauth_client, method)(url)).status_code == 401


@pytest.mark.parametrize(("method", "url"), ADMIN_ROUTES)
async def test_everything_needs_the_admin_role(forbidden_client, method, url):
    assert (await getattr(forbidden_client, method)(url)).status_code == 403


# --- Publishing and who can see what -----------------------------------------------------------------------------


async def test_an_album_needs_a_photo_before_it_can_be_published(client, edition):
    album = await add_album(client, edition)
    refused = await edit(client, album["id"], published=True)
    assert refused.status_code == 400 and refused.json()["code"] == "photo_album_empty"
    assert (await edit(client, album["id"], published=False)).status_code == 200  # unpublishing is always fine
    await add_photo(client, album["id"])
    assert (await edit(client, album["id"], published=True)).json()["published"] is True
    assert (await edit(client, album["id"], published=None)).json()["published"] is True  # null leaves it alone


async def test_only_a_published_album_of_a_published_edition_with_a_photo_is_public(client, edition):
    draft = await add_album(client, edition, title_nl="Concept")
    await add_photo(client, draft["id"])
    visible = await published_album(client, edition, title_nl="Zichtbaar")
    empty = await add_album(client, edition, title_nl="Leeg")
    assert [album["id"] for album in await public_list(client)] == [visible["id"]]
    for hidden in (draft["id"], empty["id"], "album_unknown"):
        response = await client.get(f"/api/photo-albums/published/{hidden}")
        assert response.status_code == 404, hidden
        # An unpublished, empty and unknown album answer alike.
        assert response.json()["code"] == "photo_album_not_found"


async def test_unpublishing_the_album_or_its_edition_hides_it_at_once(client, edition):
    album = await published_album(client, edition)
    assert len(await public_list(client)) == 1
    await publish_album(client, album["id"], False)
    assert await public_list(client) == []
    assert (await client.get(f"/api/photo-albums/published/{album['id']}")).status_code == 404
    await publish_album(client, album["id"], True)
    assert len(await public_list(client)) == 1

    await client.put(f"/api/editions/{edition}", json={"published": False}, headers=ADMIN_HEADERS)
    assert await public_list(client) == []
    assert (await client.get(f"/api/photo-albums/published/{album['id']}")).status_code == 404
    rows = (await client.get("/api/photo-albums", headers=ADMIN_HEADERS)).json()
    assert rows[0]["published"] is True and rows[0]["edition_published"] is False  # the admin sees why
    await client.put(f"/api/editions/{edition}", json={"published": True}, headers=ADMIN_HEADERS)
    assert len(await public_list(client)) == 1


async def test_deleting_the_last_photo_of_a_published_album_takes_it_off_the_site(client, edition):
    album = await published_album(client, edition, photos=1)
    photo = (await client.get(f"/api/photo-albums/{album['id']}", headers=ADMIN_HEADERS)).json()["photos"][0]
    assert len(await public_list(client)) == 1
    await client.delete(f"/api/photo-albums/{album['id']}/photos/{photo['id']}", headers=ADMIN_HEADERS)
    assert await public_list(client) == []
    assert (await client.get(f"/api/photo-albums/published/{album['id']}")).status_code == 404
    assert (await client.get("/fotos")).status_code == 404


async def test_the_album_of_the_current_edition_may_be_published_and_is_not_linked_from_an_edition_page(client):
    venue = await make_venue(client)
    await make_edition(client, venue, "ed-now", is_current=True, dates=("2099-03-15",), year=2099)
    album = await published_album(client, "ed-now")
    (row,) = await public_list(client)
    assert row["id"] == album["id"] and row["edition_archived"] is False
    # The edition itself has no page of its own yet, so the album page does not link to one.
    page = await client.get(f"/fotos/{album['id']}")
    assert page.status_code == 200 and "/edities/ed-now" not in page.text and "Bekijk de editie" not in page.text


async def test_the_list_is_newest_edition_first_and_carries_the_cover_and_count(client, edition):
    await make_edition(client, await make_venue(client), "ed-2022", year=2022, dates=("2022-03-12",))
    old = await published_album(client, "ed-2022", photos=1, title_nl="Oud")
    first = await published_album(client, edition, photos=3, title_nl="Eerste")
    second = await published_album(client, edition, photos=1, title_nl="Tweede")
    response = await client.get("/api/photo-albums/published")
    assert response.headers["cache-control"] == "public, max-age=60"
    rows = response.json()
    assert [row["id"] for row in rows] == [first["id"], second["id"], old["id"]]
    assert rows[0]["photo_count"] == 3 and rows[0]["edition_archived"] is True
    assert (rows[0]["edition_year"], rows[0]["edition_month"], rows[0]["edition_type"]) == (2024, "march", "festival")
    detail = (await client.get(f"/api/photo-albums/{first['id']}", headers=ADMIN_HEADERS)).json()
    assert rows[0]["cover"]["id"] == detail["photos"][0]["id"]


async def test_the_cover_is_the_first_photo_and_reordering_changes_it(client, edition):
    album = await published_album(client, edition, photos=3)
    photos = (await client.get(f"/api/photo-albums/{album['id']}", headers=ADMIN_HEADERS)).json()["photos"]
    ids = [photo["id"] for photo in photos]
    assert (await public_list(client))[0]["cover"]["id"] == ids[0]
    reordered = await client.post(
        f"/api/photo-albums/{album['id']}/photos/reorder",
        json={"ordered_ids": [ids[2], ids[0], ids[1]]},
        headers=ADMIN_HEADERS,
    )
    assert reordered.status_code == 200
    assert [photo["id"] for photo in reordered.json()["photos"]] == [ids[2], ids[0], ids[1]]
    assert [photo["position"] for photo in reordered.json()["photos"]] == [0, 1, 2]
    assert (await public_list(client))[0]["cover"]["id"] == ids[2]
    public = (await client.get(f"/api/photo-albums/published/{album['id']}")).json()
    assert [photo["id"] for photo in public["photos"]] == [ids[2], ids[0], ids[1]]


async def test_a_stale_partial_or_duplicated_photo_order_is_refused_and_changes_nothing(client, edition):
    album = await published_album(client, edition, photos=2)
    ids = [
        p["id"] for p in (await client.get(f"/api/photo-albums/{album['id']}", headers=ADMIN_HEADERS)).json()["photos"]
    ]
    url = f"/api/photo-albums/{album['id']}/photos/reorder"
    stale = await client.post(url, json={"ordered_ids": [ids[0]]}, headers=ADMIN_HEADERS)
    assert stale.status_code == 409 and stale.json()["code"] == "photo_order_stale"
    foreign = await client.post(url, json={"ordered_ids": [ids[0], "other"]}, headers=ADMIN_HEADERS)
    assert foreign.status_code == 409
    duplicate = await client.post(url, json={"ordered_ids": [ids[0], ids[0]]}, headers=ADMIN_HEADERS)
    assert duplicate.status_code == 400
    empty = await client.post(url, json={"ordered_ids": []}, headers=ADMIN_HEADERS)
    assert empty.status_code == 422
    after = (await client.get(f"/api/photo-albums/{album['id']}", headers=ADMIN_HEADERS)).json()["photos"]
    assert [p["id"] for p in after] == ids


# --- Texts and translations ----------------------------------------------------------------------------------------


async def test_alt_texts_and_captions_are_per_language_and_fall_back_to_dutch_on_their_own(client, edition):
    album = await add_album(client, edition, title_nl="Opening", title_en="Opening night", description_nl="Een avond")
    photo = await add_photo(
        client,
        album["id"],
        alt_nl="Een glas champagne",
        alt_en="A glass of champagne",
        caption_nl="Proost",
        caption_fr="Santé",
    )
    assert photo["alt_en"] == "A glass of champagne" and photo["alt_fr"] is None
    await publish_album(client, album["id"])
    nl = (await client.get(f"/api/photo-albums/published/{album['id']}", params={"locale": "nl"})).json()
    en = (await client.get(f"/api/photo-albums/published/{album['id']}", params={"locale": "en"})).json()
    fr = (await client.get(f"/api/photo-albums/published/{album['id']}", params={"locale": "fr"})).json()
    assert (nl["title"], en["title"], fr["title"]) == ("Opening", "Opening night", "Opening")
    assert (en["description"], fr["description"]) == ("Een avond", "Een avond")
    assert (nl["photos"][0]["alt"], en["photos"][0]["alt"], fr["photos"][0]["alt"]) == (
        "Een glas champagne",
        "A glass of champagne",
        "Een glas champagne",
    )
    assert (nl["photos"][0]["caption"], en["photos"][0]["caption"], fr["photos"][0]["caption"]) == (
        "Proost",
        "Proost",
        "Santé",
    )
    cleared = await client.put(
        f"/api/photo-albums/{album['id']}/photos/{photo['id']}", json={"caption_fr": ""}, headers=ADMIN_HEADERS
    )
    assert cleared.json()["caption_fr"] is None and cleared.json()["alt_nl"] == "Een glas champagne"


async def test_photo_texts_are_length_limited_and_an_unknown_photo_is_a_404(client, edition):
    album = await add_album(client, edition)
    photo = await add_photo(client, album["id"])
    url = f"/api/photo-albums/{album['id']}/photos/{photo['id']}"
    assert (await client.put(url, json={"alt_nl": "x" * 301}, headers=ADMIN_HEADERS)).status_code == 422
    assert (await client.put(url, json={"caption_nl": "x" * 501}, headers=ADMIN_HEADERS)).status_code == 422
    assert (await client.put(url, json={"alt_nl": "x" * 300}, headers=ADMIN_HEADERS)).status_code == 200
    missing = await client.put(f"/api/photo-albums/{album['id']}/photos/photo_x", json={}, headers=ADMIN_HEADERS)
    assert missing.status_code == 404 and missing.json()["code"] == "album_photo_not_found"
    other = await add_album(client, edition, title_nl="Ander")
    wrong_album = await client.put(
        f"/api/photo-albums/{other['id']}/photos/{photo['id']}", json={}, headers=ADMIN_HEADERS
    )
    assert wrong_album.status_code == 404  # a photo is only reachable through its own album
    gone = await client.delete(f"/api/photo-albums/{album['id']}/photos/photo_x", headers=ADMIN_HEADERS)
    assert gone.status_code == 404 and gone.json()["code"] == "album_photo_not_found"


async def test_the_public_shape_never_carries_admin_data(client, edition):
    album = await published_album(client, edition)
    public = (await client.get(f"/api/photo-albums/published/{album['id']}")).json()
    assert set(public) == {
        "id",
        "title",
        "description",
        "edition_id",
        "edition_year",
        "edition_month",
        "edition_type",
        "edition_archived",
        "photo_count",
        "cover",
        "updated_at",
        "photos",
    }
    assert set(public["photos"][0]) == {"id", "alt", "caption", "width", "height", "renditions"}
    assert set(public["photos"][0]["renditions"][0]) == {"width", "height", "url"}
    text = json.dumps(public)
    for forbidden in ("source_sha256", "size_bytes", "published", "title_nl", "uploads", "private"):
        assert forbidden not in text.replace('"url": "/api', ""), forbidden
    assert all(
        rendition["url"].startswith("/api/album-photos/")
        for photo in public["photos"]
        for rendition in photo["renditions"]
    )


# --- Photo files: who can fetch what -------------------------------------------------------------------------------


async def rendition_urls(client, album_id):
    detail = (await client.get(f"/api/photo-albums/{album_id}", headers=ADMIN_HEADERS)).json()
    return [
        f"/api/album-photos/{photo['id']}/{width}.webp" for photo in detail["photos"] for width in (480, photo["width"])
    ]


async def test_a_published_photo_is_served_with_the_stated_cache_lifetime_and_validators(client, edition):
    album = await published_album(client, edition, photos=1)
    url = (await rendition_urls(client, album["id"]))[0]
    response = await client.get(url)
    assert response.status_code == 200 and response.headers["content-type"] == "image/webp"
    assert response.headers["cache-control"] == f"public, max-age={photo_albums_service.PHOTO_CACHE_SECONDS}"
    assert photo_albums_service.PHOTO_CACHE_SECONDS == 3600  # the privacy text promises an hour
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.content[:4] == b"RIFF"
    etag = response.headers["etag"]
    assert (await client.get(url, headers={"If-None-Match": etag})).status_code == 304


async def test_an_unpublished_photo_is_not_reachable_by_url_and_every_refusal_looks_alike(client, edition):
    album = await published_album(client, edition, photos=1)
    urls = await rendition_urls(client, album["id"])
    assert [(await client.get(url)).status_code for url in urls] == [200, 200]
    await publish_album(client, album["id"], False)
    refusals = [await client.get(url) for url in urls]
    assert {response.status_code for response in refusals} == {404}
    unknown = await client.get("/api/album-photos/photo_unknown/480.webp")
    assert [response.json()["code"] for response in refusals] == [unknown.json()["code"]] * len(refusals)
    assert unknown.json()["code"] == "album_photo_not_found"
    # A cached validator does not get a 304 for something that is no longer public.
    await publish_album(client, album["id"], True)
    etag = (await client.get(urls[0])).headers["etag"]
    await publish_album(client, album["id"], False)
    assert (await client.get(urls[0], headers={"If-None-Match": etag})).status_code == 404
    # Nor does hiding the edition leave a way in.
    await publish_album(client, album["id"], True)
    await client.put(f"/api/editions/{edition}", json={"published": False}, headers=ADMIN_HEADERS)
    assert (await client.get(urls[0])).status_code == 404


async def test_an_album_without_a_published_flag_serves_nothing_even_with_a_photo_in_the_draft(client, edition):
    album = await add_album(client, edition)
    photo = await add_photo(client, album["id"])
    assert (await client.get(f"/api/album-photos/{photo['id']}/480.webp")).status_code == 404


async def test_a_deleted_photo_is_gone_from_the_url_and_from_disk(client, edition):
    album = await published_album(client, edition, photos=1)
    (url, _large) = await rendition_urls(client, album["id"])
    photo = (await client.get(f"/api/photo-albums/{album['id']}", headers=ADMIN_HEADERS)).json()["photos"][0]
    assert (await client.get(url)).status_code == 200
    await client.delete(f"/api/photo-albums/{album['id']}/photos/{photo['id']}", headers=ADMIN_HEADERS)
    assert (await client.get(url)).status_code == 404
    assert list(album_photo_files.root().iterdir()) == []


async def test_only_widths_that_exist_and_plain_names_are_served(client, edition):
    album = await published_album(client, edition, photos=1)
    photo = (await client.get(f"/api/photo-albums/{album['id']}", headers=ADMIN_HEADERS)).json()["photos"][0]
    base = f"/api/album-photos/{photo['id']}"
    assert (await client.get(f"{base}/480.webp")).status_code == 200
    for bad in (
        "123.webp",
        "0480.webp.png",
        "480.jpg",
        "480",
        "480.webp/",
        "..%2F480.webp",
        "%2e%2e%2f480.webp",
        ".webp",
        "a.webp",
        "480.WEBP",
    ):
        assert (await client.get(f"{base}/{bad}")).status_code in (404, 307, 308), bad
    assert (await client.get("/api/album-photos/..%2Fphoto/480.webp")).status_code == 404
    assert (await client.get(f"/api/album-photos/{photo['id']}/1.webp")).json()["code"] == "album_photo_not_found"


async def test_the_admin_can_check_a_photo_of_an_unpublished_album_through_the_admin_route(client, edition):
    album = await add_album(client, edition)
    photo = await add_photo(client, album["id"])
    assert photo["thumbnail_url"] == f"/api/photo-albums/photos/{photo['id']}/480.webp"
    response = await client.get(photo["thumbnail_url"], headers=ADMIN_HEADERS)
    assert response.status_code == 200 and response.headers["content-type"] == "image/webp"
    assert response.headers["cache-control"] == "private, no-cache"
    assert (
        await client.get(f"/api/photo-albums/photos/{photo['id']}/7.webp", headers=ADMIN_HEADERS)
    ).status_code == 404
    assert (await client.get("/api/photo-albums/photos/photo_x/480.webp", headers=ADMIN_HEADERS)).status_code == 404


def test_the_gallery_is_not_held_back_by_the_general_rate_limit():
    """A gallery page loads dozens of photos, which would use up a visitor's allowance of the API."""
    from app.main import general_rate_limiter
    from app.routers import photo_album_files

    assert photo_album_files.public_album_photo in general_rate_limiter.exempt_routes
    from app.routers import photo_albums

    assert photo_albums.get_photo_file_admin not in general_rate_limiter.exempt_routes  # admin reads stay limited


# --- Audit ----------------------------------------------------------------------------------------------------------


async def test_every_change_is_audited_and_the_audit_trail_names_the_album(client, db_session, edition):
    album = await add_album(client, edition)
    photo = await add_photo(client, album["id"])
    await client.put(
        f"/api/photo-albums/{album['id']}/photos/{photo['id']}", json={"alt_nl": "x"}, headers=ADMIN_HEADERS
    )
    await publish_album(client, album["id"])
    await client.delete(f"/api/photo-albums/{album['id']}/photos/{photo['id']}", headers=ADMIN_HEADERS)
    await client.delete(f"/api/photo-albums/{album['id']}", headers=ADMIN_HEADERS)
    entries = (await db_session.scalars(select(AuditEntry).where(AuditEntry.resource_type == "photo_album"))).all()
    assert {entry.action for entry in entries} == {
        "photo_album_created",
        "album_photo_added",
        "album_photo_updated",
        "photo_album_updated",
        "album_photo_deleted",
        "photo_album_deleted",
    }
    assert all(entry.resource_id == album["id"] for entry in entries)
    added = next(entry for entry in entries if entry.action == "album_photo_added")
    assert added.details["photo_id"] == photo["id"] and "file" not in added.details


# --- The pages, the sitemap and the links ------------------------------------------------------------------------------


async def test_the_pages_answer_404_while_nothing_is_public(client, edition):
    album = await add_album(client, edition)
    await add_photo(client, album["id"])  # still a draft
    for path in (*PAGES, f"/fotos/{album['id']}", f"/en/photos/{album['id']}"):
        assert (await client.get(path)).status_code == 404, path
    assert not any("foto" in url or "photos" in url for url in _parse((await client.get("/sitemap.xml")).text))


async def test_the_list_and_album_pages_are_rendered_per_locale_with_translated_slugs(client, edition):
    album = await add_album(
        client,
        edition,
        title_nl="Openingsavond",
        title_en="Opening night",
        description_en="The first evening",
    )
    await add_photo(client, album["id"], 0, alt_nl="Een glas", alt_en="A glass", caption_nl="Proost")
    await add_photo(client, album["id"], 1)
    await publish_album(client, album["id"])
    public_render_cache.invalidate()
    album_id = album["id"]

    nl = await client.get("/fotos")
    assert nl.status_code == 200
    assert "<title>Foto's — Champagnefestival</title>" in nl.text
    assert f'href="/fotos/{album_id}"' in nl.text and "Openingsavond" in nl.text and "2 foto's" in nl.text
    assert "Champagnefestival maart 2024" in nl.text and 'loading="lazy"' in nl.text
    assert f'<link rel="canonical" href="{BASE}/fotos"' in nl.text
    for hreflang, href in (
        ("nl", f"{BASE}/fotos"),
        ("en", f"{BASE}/en/photos"),
        ("fr", f"{BASE}/fr/photos"),
        ("x-default", f"{BASE}/fotos"),
    ):
        assert f'<link rel="alternate" hreflang="{hreflang}" href="{href}">' in nl.text
    en = await client.get("/en/photos")
    assert "<title>Photos — Champagnefestival</title>" in en.text and f'href="/en/photos/{album_id}"' in en.text
    assert "Opening night" in en.text and "2 photos" in en.text
    fr = await client.get("/fr/photos")
    assert f'href="/fr/photos/{album_id}"' in fr.text

    page = await client.get(f"/en/photos/{album_id}")
    assert page.status_code == 200
    assert "<title>Opening night — Champagnefestival</title>" in page.text
    assert 'alt="A glass"' in page.text and "Photo 2 of Opening night" in page.text  # the fallback is numbered
    assert "<figcaption>Proost</figcaption>" in page.text  # Dutch caption, no English one
    assert "The first evening" in page.text and "March 2024" in page.text
    assert f'<link rel="canonical" href="{BASE}/en/photos/{album_id}"' in page.text
    assert f'hreflang="fr" href="{BASE}/fr/photos/{album_id}"' in page.text
    assert 'content="' + f"{BASE}/api/album-photos/" in page.text  # the share image is the cover
    # Takedown path and privacy note on every album, in every language.
    assert 'href="/en#contact"' in page.text and "Are you in a photo and would you like us to remove it?" in page.text
    assert 'href="/en/privacy"' in page.text and "privacy policy" in page.text.lower()
    assert 'href="/en/editions/ed-2024"' in page.text and 'href="/en/photos"' in page.text
    nl_page = await client.get(f"/fotos/{album_id}")
    assert 'href="/#contact"' in nl_page.text and 'href="/privacy"' in nl_page.text
    fr_page = await client.get(f"/fr/photos/{album_id}")
    assert 'href="/fr#contact"' in fr_page.text and "Vous figurez sur une photo" in fr_page.text
    body = page.text.lower().split("</head>")[1]
    for forbidden in ("register", "book", "ticket", "reserv"):
        assert forbidden not in body, forbidden


async def test_a_wrong_locale_slug_redirects_to_the_locale_s_own(client):
    redirect = await client.get("/en/fotos", follow_redirects=False)
    assert redirect.status_code == 301 and redirect.headers["location"] == "/en/photos"
    other = await client.get("/photos/album_x", follow_redirects=False)
    assert other.status_code == 301 and other.headers["location"] == "/fotos/album_x"


async def test_the_sitemap_lists_the_list_and_each_public_album_and_loses_them_when_unpublished(client, edition):
    first = await published_album(client, edition, title_nl="Eerste")
    second = await published_album(client, edition, title_nl="Tweede")
    hidden = await add_album(client, edition, title_nl="Verborgen")
    public_render_cache.invalidate()
    entries = _parse((await client.get("/sitemap.xml")).text)
    assert_valid_sitemap(entries)
    for album in (first, second):
        for path in (f"/fotos/{album['id']}", f"/en/photos/{album['id']}", f"/fr/photos/{album['id']}"):
            assert f"{BASE}{path}" in entries
    assert {f"{BASE}/fotos", f"{BASE}/en/photos", f"{BASE}/fr/photos"} <= set(entries)
    assert not any(hidden["id"] in url for url in entries)

    await publish_album(client, first["id"], False)
    public_render_cache.invalidate()
    after = _parse((await client.get("/sitemap.xml")).text)
    assert not any(first["id"] in url for url in after) and any(second["id"] in url for url in after)
    assert (await client.get(f"/fotos/{first['id']}")).status_code == 404
    await publish_album(client, second["id"], False)
    public_render_cache.invalidate()
    assert not any("foto" in url or "photos" in url for url in _parse((await client.get("/sitemap.xml")).text))


async def test_markup_in_album_text_is_escaped_in_the_fallback_content(client, edition):
    album = await add_album(client, edition, title_nl="<script>x</script> Album", description_nl="<b>vet</b>")
    await add_photo(client, album["id"], 0, alt_nl='"><img src=x onerror=alert(1)>', caption_nl="<i>cursief</i>")
    await publish_album(client, album["id"])
    public_render_cache.invalidate()
    for path in ("/fotos", f"/fotos/{album['id']}"):
        body = (await client.get(path)).text.split("</head>")[1]
        assert "<script>x</script>" not in body and "<img src=x onerror" not in body and "<i>cursief</i>" not in body
    assert "&lt;script&gt;x&lt;/script&gt;" in (await client.get(f"/fotos/{album['id']}")).text


async def test_the_edition_page_links_its_public_albums_and_only_those(client, edition):
    shown = await published_album(client, edition, title_nl="Zichtbaar", photos=2)
    await add_album(client, edition, title_nl="Concept")
    await make_edition(client, await make_venue(client), "ed-2022", year=2022, dates=("2022-03-12",))
    await published_album(client, "ed-2022", title_nl="Ander jaar")
    public_render_cache.invalidate()
    page = await client.get("/edities/ed-2024")
    assert (
        f'href="/fotos/{shown["id"]}"' in page.text
        and "Zichtbaar" in page.text
        and "2 foto&#x27;s" in page.text.replace("2 foto's", "2 foto&#x27;s")
    )
    assert "Concept" not in page.text and "Ander jaar" not in page.text
    en = await client.get("/en/editions/ed-2024")
    assert f'href="/en/photos/{shown["id"]}"' in en.text
    bare = await client.get("/edities/ed-2022")
    assert "Ander jaar" in bare.text
    await publish_album(client, shown["id"], False)
    public_render_cache.invalidate()
    assert "Zichtbaar" not in (await client.get("/edities/ed-2024")).text


async def test_deleting_an_edition_with_albums_removes_them(client, edition):
    album = await published_album(client, edition)
    assert (await client.delete(f"/api/editions/{edition}", headers=ADMIN_HEADERS)).status_code in (200, 204)
    assert await public_list(client) == []
    assert (await client.get(f"/api/photo-albums/{album['id']}", headers=ADMIN_HEADERS)).status_code == 404


# --- The frontend and the backend agree ---------------------------------------------------------------------------------


def test_the_frontend_navigation_and_router_use_the_backend_slugs():
    frontend = Path(__file__).parents[3] / "frontend" / "src"
    navigation = (frontend / "config" / "navigation.ts").read_text(encoding="utf-8")
    router = (frontend / "app" / "router.tsx").read_text(encoding="utf-8")
    assert 'id: "photos"' in navigation
    assert 'slugs: { nl: "fotos", en: "photos", fr: "photos" }' in navigation
    for path in (*PAGES, "/fotos/$albumId", "/en/photos/$albumId", "/fr/photos/$albumId"):
        assert f'"{path}"' in router, path


def test_the_server_text_equals_the_translation_files():
    from app.services import frontend_i18n_snippets as snippets

    messages_dir = Path(__file__).parents[3] / "frontend" / "messages"
    for locale in ("nl", "en", "fr"):
        messages = json.loads((messages_dir / f"{locale}.json").read_text(encoding="utf-8"))
        assert messages["photos_title"] == snippets.PHOTOS_TITLE[locale] == messages["nav_photos"]
        assert messages["photos_lead"] == snippets.PHOTOS_LEAD[locale]
        assert messages["photos_removal"] == snippets.PHOTOS_REMOVAL[locale]
        assert messages["photos_privacy_note"] == snippets.PHOTOS_PRIVACY_NOTE[locale]
        assert messages["photos_privacy_link"] == snippets.PHOTOS_PRIVACY_LINK[locale]
        assert messages["photos_all_albums"] == snippets.PHOTOS_ALL_ALBUMS[locale]
        assert messages["photos_edition_link"] == snippets.PHOTOS_EDITION_LINK[locale]
        assert messages["photos_count_one"] == snippets.PHOTOS_COUNT_ONE[locale]
        assert messages["photos_count_other"] == snippets.PHOTOS_COUNT_OTHER[locale]
        assert messages["photos_alt_fallback"] == snippets.PHOTOS_ALT_FALLBACK[locale]
    assert snippets.photo_count_text(1, "nl") == "1 foto" and snippets.photo_count_text(12, "nl") == "12 foto's"
    assert snippets.photo_count_text(0, "en") == "0 photos" and snippets.photo_count_text(1, "fr") == "1 photo"
    assert snippets.photo_alt_text("", "Opening", 3, "en") == "Photo 3 of Opening"
    assert snippets.photo_alt_text("Een glas", "Opening", 3, "nl") == "Een glas"
