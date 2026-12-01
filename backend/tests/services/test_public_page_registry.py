"""The public page registry (#1801): URL scheme, route table, hreflang and the generated sitemap."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import date

import pytest

from app.core.config import settings
from app.models import Policy, PolicyVersion
from app.services.public_page_defs import PUBLIC_PAGES
from app.services.public_page_registry import (
    PageInstance,
    PublicPage,
    RenderedPage,
    alternate_urls,
    page_path,
    page_routes,
    page_url,
)
from app.services.public_sitemap import render_sitemap

SM = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
XHTML = "{http://www.w3.org/1999/xhtml}"


async def _render(ctx) -> RenderedPage:
    return RenderedPage(title="t", description="d", content="", content_locale=ctx.locale)


def _page(key: str, nl: str, en: str, fr: str, **kwargs) -> PublicPage:
    return PublicPage(key=key, slugs={"nl": nl, "en": en, "fr": fr}, render=_render, **kwargs)


HISTORY = _page("history", "geschiedenis", "history", "histoire")


def test_urls_follow_the_locale_scheme_with_translated_slugs():
    base = settings.public_url.rstrip("/")
    assert page_path(HISTORY, "nl") == "/geschiedenis"
    assert page_path(HISTORY, "en") == "/en/history"
    assert page_path(HISTORY, "fr") == "/fr/histoire"
    assert alternate_urls(HISTORY) == [
        ("nl", f"{base}/geschiedenis"),
        ("en", f"{base}/en/history"),
        ("fr", f"{base}/fr/histoire"),
        ("x-default", f"{base}/geschiedenis"),
    ]


def test_the_root_has_no_trailing_slash_in_its_url_but_a_slash_as_its_path():
    home = next(page for page in PUBLIC_PAGES if page.key == "home")
    assert page_path(home, "nl") == "/"
    assert page_path(home, "en") == "/en"
    assert page_url(home, "nl") == settings.public_url.rstrip("/")
    assert page_url(home, "fr") == settings.public_url.rstrip("/") + "/fr"


def test_placeholders_are_filled_per_locale():
    album = _page("album", "fotos/{album}", "photos/{album}", "photos/{album}")
    assert page_path(album, "nl", {"album": "2026"}) == "/fotos/2026"
    assert page_path(album, "en", {"album": "2026"}) == "/en/photos/2026"


def test_a_placeholder_value_stays_one_path_segment():
    album = _page("album", "fotos/{album}", "photos/{album}", "photos/{album}")
    assert page_path(album, "nl", {"album": "a b?c#d/e"}) == "/fotos/a%20b%3Fc%23d%2Fe"


def test_a_page_needs_a_slug_for_every_locale_with_the_same_placeholders():
    with pytest.raises(ValueError, match="slug for each"):
        PublicPage(key="x", slugs={"nl": "x", "en": "x"}, render=_render)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="same placeholders"):
        _page("x", "a/{id}", "a", "a/{id}")
    with pytest.raises(ValueError, match="start or end"):
        _page("x", "/a", "a", "a")


def test_every_locale_answers_its_slug_and_redirects_the_others():
    routes = {(r.pattern, r.locale): r for r in page_routes([HISTORY])}
    assert len(routes) == 9
    assert not routes[("/geschiedenis", "nl")].redirect
    assert routes[("/history", "nl")].redirect
    assert routes[("/histoire", "nl")].redirect
    assert not routes[("/en/history", "en")].redirect
    assert routes[("/en/geschiedenis", "en")].redirect
    assert not routes[("/fr/histoire", "fr")].redirect
    assert routes[("/fr/history", "fr")].redirect


def test_a_shared_slug_has_one_route_per_locale():
    patterns = [r.pattern for r in page_routes([_page("privacy", "privacy", "privacy", "privacy")])]
    assert patterns == ["/privacy", "/en/privacy", "/fr/privacy"]


def test_colliding_pages_are_rejected():
    with pytest.raises(ValueError, match="both answer"):
        page_routes([HISTORY, _page("other", "geschiedenis", "stories", "contes")])
    with pytest.raises(ValueError, match="Duplicate"):
        page_routes([HISTORY, HISTORY])
    with pytest.raises(ValueError, match="both answer"):
        page_routes([_page("a", "fotos/{album}", "p/{album}", "q/{album}"), _page("b", "fotos/{x}", "r/{x}", "s/{x}")])


def test_the_registered_pages_have_no_conflicting_routes():
    assert page_routes(PUBLIC_PAGES)


def _parse(xml: str) -> dict[str, dict[str, str]]:
    """`{loc: {hreflang: href}}` of a sitemap, after checking it is well-formed."""
    root = ET.fromstring(xml)
    entries: dict[str, dict[str, str]] = {}
    for url in root.findall(f"{SM}url"):
        loc = url.findtext(f"{SM}loc")
        assert loc is not None and loc not in entries
        entries[loc] = {str(link.get("hreflang")): str(link.get("href")) for link in url.findall(f"{XHTML}link")}
    return entries


def assert_valid_sitemap(entries: dict[str, dict[str, str]]) -> None:
    """Every URL is absolute, lists all languages plus x-default, includes itself, and every
    alternate is itself listed with the same alternates (reciprocal hreflang)."""
    for loc, alternates in entries.items():
        assert loc.startswith(("https://", "http://"))
        assert set(alternates) == {"nl", "en", "fr", "x-default"}
        assert loc in alternates.values()
        assert alternates["x-default"] == alternates["nl"]
        for href in alternates.values():
            assert href in entries
            assert entries[href] == alternates


async def test_sitemap_lists_each_published_instance_once_per_locale_with_reciprocal_alternates(db_session):
    base = settings.public_url.rstrip("/")

    async def list_albums(_db):
        return [PageInstance({"album": "2025"}, date(2025, 11, 2)), PageInstance({"album": "2026"})]

    albums = _page("albums", "fotos/{album}", "photos/{album}", "photos/{album}", list_instances=list_albums)
    xml = await render_sitemap(db_session, [HISTORY, albums])
    entries = _parse(xml)

    assert_valid_sitemap(entries)
    assert len(entries) == 3 + 6
    assert entries[f"{base}/en/history"]["fr"] == f"{base}/fr/histoire"
    assert entries[f"{base}/fotos/2025"]["en"] == f"{base}/en/photos/2025"
    assert xml.count("<lastmod>2025-11-02</lastmod>") == 3


async def test_sitemap_skips_a_page_without_published_instances(db_session):
    async def none(_db):
        return []

    entries = _parse(
        await render_sitemap(db_session, [_page("draft", "concept", "draft", "brouillon", list_instances=none)])
    )
    assert entries == {}


async def test_sitemap_escapes_urls(db_session):
    async def list_odd(_db):
        return [PageInstance({"id": "a&b"})]

    odd = _page("odd", "x&y/{id}", "x&y/{id}", "x&y/{id}", list_instances=list_odd)
    # The value is percent-encoded into the path; the `&` of the slug is escaped for XML.
    assert f"{settings.public_url.rstrip('/')}/x&amp;y/a%26b" in await render_sitemap(db_session, [odd])


async def test_the_registered_pages_produce_a_valid_sitemap(db_session):
    db_session.add(Policy(key="privacy", title_nl="Privacy"))
    db_session.add(
        PolicyVersion(
            id="privacy-v1",
            policy_key="privacy",
            version_number=1,
            status="published",
            content_nl="Tekst",
            created_by="t",
        )
    )
    await db_session.commit()
    entries = _parse(await render_sitemap(db_session, PUBLIC_PAGES))
    assert_valid_sitemap(entries)
    base = settings.public_url.rstrip("/")
    assert set(entries) == {
        base,
        f"{base}/en",
        f"{base}/fr",
        f"{base}/privacy",
        f"{base}/en/privacy",
        f"{base}/fr/privacy",
    }
