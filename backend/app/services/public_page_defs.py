"""The public pages themselves (#1801). `PUBLIC_PAGES` is the registry.

To add a page, write its `PublicPage` (here or in a module of its own) and add it to
`PUBLIC_PAGES`: routes, redirects, metadata, hreflang and the sitemap follow. A dynamic page
(an edition or an album) puts `{name}` in its slugs, returns one `PageInstance` per published
record from its `list_instances` and raises `NotFoundError` from its renderer for an
unpublished or unknown one. See `app.services.public_page_registry`.
"""

from __future__ import annotations

from typing import cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.vocabularies import Locale
from app.models import FaqItem
from app.services import editions_service, jsonld_service, policies_service
from app.services.errors import NotFoundError
from app.services.policy_markdown import render_markdown
from app.services.public_page_content import CONTENT_PAGES
from app.services.public_page_editions import EDITION, EDITIONS
from app.services.public_page_news import NEWS
from app.services.public_page_participants import PARTICIPANTS
from app.services.public_page_photos import ALBUM, PHOTOS
from app.services.public_page_press import PRESS_KIT
from app.services.public_page_registry import (
    PageContext,
    PageInstance,
    PublicPage,
    RenderedPage,
)
from app.services.public_render import (
    hero_preload_link,
    json_ld_script,
    render_home_content,
    render_privacy_content,
)
from app.services.serializers import faq_item_to_public_out

# The static photo the themes fall back to while an edition has no uploaded hero
# (`DEFAULT_HERO` in frontend/src/lib/editions/editionArtwork.ts).
DEFAULT_HERO_IMAGE = "/images/champagne-hero.webp"


async def _load_published_faq_items(db: AsyncSession, *, locale: Locale) -> list[dict]:
    result = await db.execute(select(FaqItem).where(FaqItem.published.is_(True)).order_by(FaqItem.sort_order))
    return [faq_item_to_public_out(f, locale).model_dump() for f in result.scalars().all()]


async def _render_home(ctx: PageContext) -> RenderedPage:
    locale = ctx.locale
    edition = await editions_service.find_current_edition(ctx.db)
    faq_items = await _load_published_faq_items(ctx.db, locale=locale)

    events: list[dict] = []
    json_ld = None
    share_image = None
    hero_image = DEFAULT_HERO_IMAGE
    # The site's own tagline, not edition-dependent — a quiet period between
    # editions never regresses to a bare site name.
    description = jsonld_service.WELCOME_SUBTITLE[locale]
    if edition is not None:
        payload = (
            await editions_service.edition_payload(ctx.db, edition, active_only=True, public=True, locale=locale)
        ).model_dump()
        events = payload["events"]
        json_ld = jsonld_service.build_event_json_ld(payload, base_url=settings.public_url, locale=locale)
        share_image = jsonld_service.edition_share_image(payload, base_url=settings.public_url)
        hero_image = payload.get("hero_image") or DEFAULT_HERO_IMAGE

    return RenderedPage(
        title="Champagnefestival",
        description=description,
        content=render_home_content(faq_items=faq_items, events=events, locale=locale),
        content_locale=locale,
        head=hero_preload_link(hero_image) + (json_ld_script(json_ld) if json_ld is not None else ""),
        image=share_image,
    )


async def _render_privacy(ctx: PageContext) -> RenderedPage:
    policy, version = await policies_service.get_published(ctx.db, policy_key="privacy")
    title, content_source, content_locale = policies_service.resolve_published(policy, version, ctx.locale)
    if not content_source.strip():
        raise NotFoundError("Policy 'privacy' has no published content.")
    return RenderedPage(
        title=f"{title} — Champagnefestival",
        description=title,
        content=render_privacy_content(title=title, html_body=render_markdown(content_source)),
        content_locale=cast(Locale, content_locale),
    )


async def _list_privacy(db: AsyncSession) -> list[PageInstance]:
    """Listed once the policy has a published version (its Dutch text is never empty)."""
    try:
        _, version = await policies_service.get_published(db, policy_key="privacy")
    except NotFoundError:
        return []
    return [PageInstance(lastmod=version.published_at.date() if version.published_at else None)]


HOME = PublicPage(
    key="home",
    slugs={"nl": "", "en": "", "fr": ""},
    render=_render_home,
    changefreq="weekly",
    priority=1.0,
)

PRIVACY = PublicPage(
    key="privacy",
    slugs={"nl": "privacy", "en": "privacy", "fr": "privacy"},
    render=_render_privacy,
    list_instances=_list_privacy,
    changefreq="monthly",
    priority=0.3,
)

PUBLIC_PAGES: tuple[PublicPage, ...] = (
    HOME,
    PRIVACY,
    EDITIONS,
    EDITION,
    PARTICIPANTS,
    NEWS,
    PRESS_KIT,
    PHOTOS,
    ALBUM,
    *CONTENT_PAGES,
)
