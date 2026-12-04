"""Registry-driven public routes (#1801): translated slugs, wrong-locale redirects,
unpublished pages and the generated `sitemap.xml`."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.db.session import get_db
from app.models import Policy
from app.routers.public_pages import build_router
from app.services.errors import NotFoundError
from app.services.public_page_registry import PageInstance, PublicPage, RenderedPage
from tests.helpers import ADMIN_HEADERS
from tests.services.test_public_page_registry import _parse, assert_valid_sitemap

_FIXTURE_DIST = Path(__file__).parents[1] / "fixtures" / "frontend_dist"
BASE = settings.public_url.rstrip("/")


@pytest.fixture(autouse=True)
def _use_fixture_shell(monkeypatch):
    monkeypatch.setattr(settings, "frontend_dist_path", str(_FIXTURE_DIST))


class _Site:
    """A fake registry: a fixed page that can be unpublished and a dynamic one."""

    def __init__(self) -> None:
        self.history_published = True
        self.albums = {"2025": "Winter 2025"}
        self.history_renders = 0
        self.album_renders: list[str] = []

    def pages(self) -> list[PublicPage]:
        async def render_history(ctx):
            self.history_renders += 1
            if not self.history_published:
                raise NotFoundError("unpublished")
            return RenderedPage(
                title="Geschiedenis <b>",
                description="Over ons",
                content="<p>Verhaal</p>",
                content_locale=ctx.locale,
                head='<meta name="x-test" content="head">',
            )

        async def list_history(_db):
            return [PageInstance()] if self.history_published else []

        async def render_album(ctx):
            self.album_renders.append(ctx.params["album"])
            name = self.albums.get(ctx.params["album"])
            if name is None:
                raise NotFoundError("no such album")
            return RenderedPage(title=name, description=name, content=f"<h1>{name}</h1>", content_locale=ctx.locale)

        async def list_albums(_db):
            return [PageInstance({"album": key}) for key in self.albums]

        return [
            PublicPage(
                "history", {"nl": "geschiedenis", "en": "history", "fr": "histoire"}, render_history, list_history
            ),
            PublicPage(
                "album",
                {"nl": "fotos/{album}", "en": "photos/{album}", "fr": "photos/{album}"},
                render_album,
                list_albums,
            ),
        ]


@pytest.fixture
def site():
    return _Site()


@pytest.fixture
async def site_client(db_session, site):
    fake = FastAPI()
    fake.include_router(build_router(site.pages()))

    async def override_get_db():
        yield db_session

    fake.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=fake), base_url="http://test") as c:
        yield c


async def test_a_new_page_gets_metadata_hreflang_and_readable_content_in_every_locale(site_client):
    for path, locale in (("/geschiedenis", "nl"), ("/en/history", "en"), ("/fr/histoire", "fr")):
        r = await site_client.get(path)
        assert r.status_code == 200, path
        assert f'html lang="{locale}"' in r.text
        assert "<title>Geschiedenis &lt;b&gt;</title>" in r.text
        assert "<p>Verhaal</p>" in r.text
        assert 'name="x-test"' in r.text
        assert "<!--ssr:" not in r.text
        assert f'rel="canonical" href="{BASE}{path}"' in r.text
        assert f'hreflang="nl" href="{BASE}/geschiedenis"' in r.text
        assert f'hreflang="en" href="{BASE}/en/history"' in r.text
        assert f'hreflang="fr" href="{BASE}/fr/histoire"' in r.text
        assert f'hreflang="x-default" href="{BASE}/geschiedenis"' in r.text
        assert r.headers["cache-control"] == "public, max-age=60"


@pytest.mark.parametrize(
    "wrong,right",
    [
        ("/history", "/geschiedenis"),
        ("/histoire", "/geschiedenis"),
        ("/en/geschiedenis", "/en/history"),
        ("/en/histoire", "/en/history"),
        ("/fr/history", "/fr/histoire"),
        ("/fr/geschiedenis", "/fr/histoire"),
    ],
)
async def test_a_wrong_locale_slug_redirects_to_the_right_one(site_client, wrong, right):
    r = await site_client.get(wrong, follow_redirects=False)
    assert r.status_code == 301
    assert r.headers["location"] == right


async def test_a_redirect_keeps_the_query_string_and_the_dynamic_part(site_client):
    r = await site_client.get("/en/fotos/2025?utm=1", follow_redirects=False)
    assert r.status_code == 301
    assert r.headers["location"] == "/en/photos/2025?utm=1"


async def test_a_dynamic_page_renders_its_instance_and_404s_an_unknown_one(site_client):
    ok = await site_client.get("/fr/photos/2025")
    assert ok.status_code == 200
    assert "<h1>Winter 2025</h1>" in ok.text
    assert f'hreflang="nl" href="{BASE}/fotos/2025"' in ok.text
    assert (await site_client.get("/fotos/1999")).status_code == 404


async def test_an_unpublished_page_404s_in_every_locale_and_is_not_listed(site_client, site):
    site.history_published = False
    for path in ("/geschiedenis", "/en/history", "/fr/histoire"):
        assert (await site_client.get(path)).status_code == 404
    sitemap = await site_client.get("/sitemap.xml")
    assert all("geschiedenis" not in loc for loc in _parse(sitemap.text))


async def test_unpublishing_a_page_stops_serving_its_cached_render(site_client, site):
    assert (await site_client.get("/geschiedenis")).status_code == 200
    site.history_published = False
    from app.services.public_render_cache import public_render_cache

    public_render_cache.invalidate()
    assert (await site_client.get("/geschiedenis")).status_code == 404
    site.history_published = True
    public_render_cache.invalidate()
    assert (await site_client.get("/geschiedenis")).status_code == 200


async def test_repeated_requests_for_an_unknown_id_run_a_single_render(site_client, site):
    for _ in range(3):
        r = await site_client.get("/fotos/1999")
        assert (r.status_code, r.text) == (404, "Not Found")
    assert site.album_renders == ["1999"]
    # Another id and another locale are separate answers.
    await site_client.get("/fotos/1998")
    await site_client.get("/en/photos/1999")
    assert site.album_renders == ["1999", "1998", "1999"]


async def test_publishing_a_missing_page_ends_its_remembered_404(site_client, site):
    assert (await site_client.get("/fotos/2026")).status_code == 404
    site.albums["2026"] = "Summer 2026"
    assert (await site_client.get("/fotos/2026")).status_code == 404
    from app.services.public_render_cache import public_render_cache

    public_render_cache.invalidate()
    assert (await site_client.get("/fotos/2026")).status_code == 200


async def test_a_page_is_rendered_once_per_locale_within_the_ttl(site_client, site):
    await site_client.get("/geschiedenis")
    await site_client.get("/geschiedenis")
    await site_client.get("/en/history")
    assert site.history_renders == 2


async def test_sitemap_is_generated_from_the_registry(site_client):
    r = await site_client.get("/sitemap.xml")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/xml")
    entries = _parse(r.text)
    assert_valid_sitemap(entries)
    assert set(entries) == {
        f"{BASE}/geschiedenis",
        f"{BASE}/en/history",
        f"{BASE}/fr/histoire",
        f"{BASE}/fotos/2025",
        f"{BASE}/en/photos/2025",
        f"{BASE}/fr/photos/2025",
    }


async def test_the_real_sitemap_lists_privacy_only_once_it_is_published(client, db_session):
    base_urls = {BASE, f"{BASE}/en", f"{BASE}/fr"}
    before = _parse((await client.get("/sitemap.xml")).text)
    assert set(before) == base_urls

    db_session.add(Policy(key="privacy", title_nl="Privacybeleid"))
    await db_session.commit()
    created = await client.post("/api/policies/privacy/draft", json={}, headers=ADMIN_HEADERS)
    assert created.status_code == 201
    await client.put("/api/policies/privacy/draft", json={"content_nl": "## Titel"}, headers=ADMIN_HEADERS)
    assert (await client.post("/api/policies/privacy/draft/publish", headers=ADMIN_HEADERS)).status_code == 200

    from app.services.public_render_cache import public_render_cache

    public_render_cache.invalidate()
    after = _parse((await client.get("/sitemap.xml")).text)
    assert_valid_sitemap(after)
    assert set(after) == base_urls | {f"{BASE}/privacy", f"{BASE}/en/privacy", f"{BASE}/fr/privacy"}


@pytest.mark.parametrize(
    "path,status",
    [
        ("/geschiedenis", 200),
        ("/en/photos/2025", 200),
        ("/en/geschiedenis", 301),  # a wrong-locale slug
        ("/fotos/1999", 404),  # unpublished or unknown
        ("/sitemap.xml", 200),
    ],
)
async def test_head_answers_like_get(site_client, path, status):
    """Caddy sends HEAD to the API too and only falls back to the static file on a 404 (#1832)."""
    head = await site_client.head(path)
    get = await site_client.get(path)

    assert head.status_code == get.status_code == status
    assert head.headers == get.headers


@pytest.mark.parametrize("path,status", [("/", 200), ("/en/edities", 301), ("/en/privacy", 404), ("/sitemap.xml", 200)])
async def test_the_real_public_routes_answer_head(client, path, status):
    head = await client.head(path)
    get = await client.get(path)

    assert head.status_code == get.status_code == status
    for name in ("content-type", "content-length", "cache-control", "location"):
        assert head.headers.get(name) == get.headers.get(name), name
