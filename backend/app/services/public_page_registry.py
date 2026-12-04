"""The registry model for server-rendered public pages (#1801, step 3 of #1670).

A public page is one `PublicPage`: a key, a slug per locale, a renderer that
returns the readable fallback fragment plus its metadata, and a listing that says
which instances exist and are published (one for a fixed page, one per edition or
album for a dynamic one). Everything else is derived from that single definition:
the routes and wrong-locale redirects (`app.routers.public_pages`), the canonical
and hreflang URLs, and `sitemap.xml` (`app.services.public_sitemap`). Adding a page
means writing its `PublicPage` and adding it to `PUBLIC_PAGES` in
`app.services.public_page_defs`.

URL scheme: Dutch is unprefixed, English and French use `/en` and `/fr`. A slug is
translated per locale (`geschiedenis`, `history`, `histoire`) and may hold
`{name}` placeholders for a dynamic page (`edities/{id}`); the empty slug is the
site root. Every locale of one page shares the same placeholder values.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Literal
from urllib.parse import quote

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.vocabularies import Locale

LOCALES: tuple[Locale, ...] = ("nl", "en", "fr")
LOCALE_PREFIX: dict[Locale, str] = {"nl": "", "en": "/en", "fr": "/fr"}
DEFAULT_LOCALE: Locale = "nl"

Params = Mapping[str, str]
ChangeFrequency = Literal["always", "hourly", "daily", "weekly", "monthly", "yearly", "never"]

_PLACEHOLDER = re.compile(r"\{(\w+)\}")


@dataclass(frozen=True)
class RenderedPage:
    """What a renderer returns; `app.services.public_page_document` puts it in the shell.

    *content* is the fragment for `<!--ssr:content-->` (escaped by the renderer, see
    `app.services.public_render`), *head* the one for `<!--ssr:head-->`.
    *content_locale* is the language the content is written in, which differs from
    the requested locale when a translation is missing and the page falls back to Dutch.
    """

    title: str
    description: str
    content: str
    content_locale: Locale
    head: str = ""
    image: str | None = None


@dataclass(frozen=True)
class PageInstance:
    """One published instance of a page: its placeholder values and, optionally, when it last changed."""

    params: Params = field(default_factory=dict)
    lastmod: date | None = None


@dataclass(frozen=True)
class PageContext:
    db: AsyncSession
    locale: Locale
    params: Params


Renderer = Callable[[PageContext], Awaitable[RenderedPage]]
Lister = Callable[[AsyncSession], Awaitable[Sequence[PageInstance]]]


async def list_single_instance(_db: AsyncSession) -> Sequence[PageInstance]:
    """Listing of a fixed page that is always published."""
    return [PageInstance()]


@dataclass(frozen=True)
class PublicPage:
    """One public page. A renderer raises `NotFoundError` for an unpublished or unknown
    instance (a 404, remembered briefly by `app.services.public_render_cache`); a lister
    returns only published instances, so an unpublished page is not in the sitemap."""

    key: str
    slugs: Mapping[Locale, str]
    render: Renderer
    list_instances: Lister = list_single_instance
    changefreq: ChangeFrequency = "monthly"
    priority: float = 0.5

    def __post_init__(self) -> None:
        if set(self.slugs) != set(LOCALES):
            raise ValueError(f"Public page {self.key!r} needs a slug for each of {LOCALES}.")
        names = {locale: set(_PLACEHOLDER.findall(slug)) for locale, slug in self.slugs.items()}
        if len({frozenset(n) for n in names.values()}) != 1:
            raise ValueError(f"Public page {self.key!r} must use the same placeholders in every locale.")
        for slug in self.slugs.values():
            if slug.startswith("/") or slug.endswith("/"):
                raise ValueError(f"Public page {self.key!r}: slug {slug!r} must not start or end with '/'.")
        if not 0.0 <= self.priority <= 1.0:
            raise ValueError(f"Public page {self.key!r}: priority must be between 0 and 1.")


def route_pattern(locale: Locale, slug: str) -> str:
    """The Starlette path for *slug* under *locale*'s prefix: `/` or `/en` for the root."""
    if not slug:
        return LOCALE_PREFIX[locale] or "/"
    return f"{LOCALE_PREFIX[locale]}/{slug}"


def page_path(page: PublicPage, locale: Locale, params: Params | None = None) -> str:
    path = route_pattern(locale, page.slugs[locale])
    if not params:
        return path
    # A value is one path segment: an id with a space, `?` or `#` must not break the URL.
    return _PLACEHOLDER.sub(lambda m: quote(params[m.group(1)], safe=""), path)


def public_url(path: str = "") -> str:
    """The absolute URL of *path* on the public site. The root has no trailing slash,
    matching the canonical URL the home page always had."""
    return settings.public_url.rstrip("/") + ("" if path == "/" else path)


def page_url(page: PublicPage, locale: Locale, params: Params | None = None) -> str:
    return public_url(page_path(page, locale, params))


def alternate_urls(page: PublicPage, params: Params | None = None) -> list[tuple[str, str]]:
    """`(hreflang, absolute URL)` for every locale plus `x-default` (the Dutch URL)."""
    links: list[tuple[str, str]] = [(locale, page_url(page, locale, params)) for locale in LOCALES]
    links.append(("x-default", page_url(page, DEFAULT_LOCALE, params)))
    return links


@dataclass(frozen=True)
class PageRoute:
    """A path the backend answers: either the page itself or a redirect to its right slug."""

    pattern: str
    page: PublicPage
    locale: Locale
    redirect: bool


def page_routes(pages: Sequence[PublicPage]) -> list[PageRoute]:
    """Every path the pages answer. Each locale answers its own slug, and the slugs of the
    other locales redirect to it, so `/en/geschiedenis` lands on `/en/history`."""
    routes: list[PageRoute] = []
    seen: dict[str, str] = {}
    keys: set[str] = set()
    for page in pages:
        if page.key in keys:
            raise ValueError(f"Duplicate public page key {page.key!r}.")
        keys.add(page.key)
        for locale in LOCALES:
            own = page.slugs[locale]
            for slug in sorted(set(page.slugs.values()), key=lambda s: (s != own, s)):
                pattern = route_pattern(locale, slug)
                shape = _PLACEHOLDER.sub("{}", pattern)
                if shape in seen:
                    raise ValueError(f"Public page {page.key!r} and {seen[shape]!r} both answer {pattern}.")
                seen[shape] = page.key
                routes.append(PageRoute(pattern=pattern, page=page, locale=locale, redirect=slug != own))
    return routes


__all__ = [
    "DEFAULT_LOCALE",
    "LOCALES",
    "LOCALE_PREFIX",
    "PageContext",
    "PageInstance",
    "PageRoute",
    "Params",
    "PublicPage",
    "RenderedPage",
    "alternate_urls",
    "list_single_instance",
    "page_path",
    "page_routes",
    "page_url",
    "public_url",
    "route_pattern",
]
