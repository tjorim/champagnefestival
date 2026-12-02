"""Marker replacement into the built frontend shell for the public pages (#992, #1801).

The shell (`index.html`
as built by Vite) stays owned by the frontend; this module only fills
reserved slots (``<!--ssr:head-->``, ``<!--ssr:content-->``) and rewrites a
handful of existing static meta tags (title, description, og:*, twitter:*,
canonical, `<html lang>`) so a crawler never sees two conflicting values.

Every interpolated value goes through ``_text``/``_attr`` below, which
escape by default — no call site hand-concatenates HTML. This matters
because FAQ answers and event titles/descriptions are admin-authored free
text, not developer-controlled strings.
"""

from __future__ import annotations

import html
import json
import re
from collections.abc import Mapping, Sequence
from itertools import groupby

from app.services.frontend_i18n_snippets import (
    FAQ_TITLE,
    PHOTOS_TITLE,
    PRODUCERS_TITLE,
    SCHEDULE_TITLE,
    SPONSOR_TIER_LABEL,
    SPONSORS_TITLE,
    Locale,
)

# The shell ships no CSS framework reset for these fragments, so the wrapper
# carries its own centred, padded column. Replaced wholesale when React mounts.
_CONTENT_WRAPPER_STYLE = "max-width:60rem;margin:0 auto;padding:3rem 1rem"


def _text(value: str) -> str:
    """Escape *value* for use as HTML element content."""
    return html.escape(value, quote=False)


def _attr(value: str) -> str:
    """Escape *value* for use inside a double-quoted HTML attribute."""
    return html.escape(value, quote=True)


def json_ld_script(data: Mapping) -> str:
    """A `<script type="application/ld+json">` block safe against a
    `</script>` sequence in any string field, marked so the client
    component (JsonLd.tsx) can detect it and not render a duplicate."""
    payload = json.dumps(dict(data), separators=(",", ":")).replace("<", "\\u003c")
    return f'<script type="application/ld+json" data-ssr-jsonld="true">{payload}</script>'


def hero_preload_link(href: str) -> str:
    """A high-priority image preload for the home page's hero photo. The hero is a CSS
    background (themes read ``--edition-hero-image``), which the browser would otherwise
    only discover after the theme stylesheet has loaded."""
    return f'<link rel="preload" as="image" href="{_attr(href)}" fetchpriority="high">'


def _rewrite_title(shell_html: str, title: str) -> str:
    return re.sub(r"(<title>)[^<]*(</title>)", lambda m: m.group(1) + _text(title) + m.group(2), shell_html, count=1)


def _rewrite_meta_content(shell_html: str, *, attr: str, value: str, content: str) -> str:
    pattern = re.compile(rf'(<meta\s+{attr}="{re.escape(value)}"\s+content=")[^"]*("\s*/?>)')
    return pattern.sub(lambda m: m.group(1) + _attr(content) + m.group(2), shell_html, count=1)


def _rewrite_link_href(shell_html: str, *, rel: str, href: str) -> str:
    pattern = re.compile(rf'(<link\s+rel="{re.escape(rel)}"\s+href=")[^"]*("\s*/?>)')
    return pattern.sub(lambda m: m.group(1) + _attr(href) + m.group(2), shell_html, count=1)


def _rewrite_html_lang(shell_html: str, lang: str) -> str:
    return re.sub(r'(<html\s+lang=")[^"]*(")', lambda m: m.group(1) + _attr(lang) + m.group(2), shell_html, count=1)


def rewrite_head_meta(
    shell_html: str,
    *,
    title: str,
    description: str,
    url: str,
    locale: Locale,
    alternates: Sequence[tuple[str, str]],
    image: str | None = None,
) -> str:
    """Rewrite the shell's static title/description/og:*/twitter:*/canonical/lang
    in place — see module docstring. *image* (an absolute URL, the active
    edition's uploaded sharing image) replaces `og:image`/`twitter:image`; without
    it the shell keeps its static default. *alternates* are the page's `(hreflang, URL)`
    pairs from the public page registry (`alternate_urls`): translated slugs differ per
    locale, so they cannot be derived from *url*. Each substitution is `count=1` and
    matched by attribute name/value, not by the placeholder text Vite already
    replaced at build time (this process only ever sees the built output)."""
    html_out = _rewrite_title(shell_html, title)
    html_out = _rewrite_meta_content(html_out, attr="name", value="title", content=title)
    html_out = _rewrite_meta_content(html_out, attr="name", value="description", content=description)
    html_out = _rewrite_meta_content(html_out, attr="property", value="og:url", content=url)
    html_out = _rewrite_meta_content(html_out, attr="property", value="og:title", content=title)
    html_out = _rewrite_meta_content(html_out, attr="property", value="og:description", content=description)
    html_out = _rewrite_meta_content(html_out, attr="name", value="twitter:url", content=url)
    html_out = _rewrite_meta_content(html_out, attr="name", value="twitter:title", content=title)
    html_out = _rewrite_meta_content(html_out, attr="name", value="twitter:description", content=description)
    if image is not None:
        html_out = _rewrite_meta_content(html_out, attr="property", value="og:image", content=image)
        html_out = _rewrite_meta_content(html_out, attr="name", value="twitter:image", content=image)
    html_out = _rewrite_link_href(html_out, rel="canonical", href=url)
    # Alternates must follow the current document, not the shell's homepage.
    html_out = re.sub(r'<link\b(?=[^>]*\brel=["\']alternate["\'])(?=[^>]*\bhreflang=)[^>]*>', "", html_out)
    alternate_links = "".join(
        f'<link rel="alternate" hreflang="{_attr(language)}" href="{_attr(href)}">' for language, href in alternates
    )
    html_out = html_out.replace("</head>", alternate_links + "</head>")
    html_out = _rewrite_html_lang(html_out, locale)
    return html_out


def inject_marker(shell_html: str, marker: str, fragment: str) -> str:
    """Replace one `<!--marker-->` comment with *fragment* — inert in every
    other serving path (pnpm dev, any route the backend doesn't render)."""
    return shell_html.replace(f"<!--{marker}-->", fragment, 1)


def render_faq_section(faq_items: list[dict], *, locale: Locale) -> str:
    if not faq_items:
        return ""
    items_html = "".join(
        f"<details><summary>{_text(item['question'])}</summary><p>{_text(item['answer'])}</p></details>"
        for item in faq_items
    )
    return f"<section><h2>{_text(FAQ_TITLE[locale])}</h2>{items_html}</section>"


def render_schedule_section(events: list[dict], *, locale: Locale) -> str:
    if not events:
        return ""
    items_html = "".join(f"<li>{_text(event['title'])} — {_text(str(event['date']))}</li>" for event in events)
    return f"<section><h2>{_text(SCHEDULE_TITLE[locale])}</h2><ul>{items_html}</ul></section>"


def render_home_content(*, faq_items: list[dict], events: list[dict], locale: Locale) -> str:
    """Fragment for `/`'s `<!--ssr:content-->` slot: crawler-visible FAQ and
    schedule text, visible without JavaScript, with a readable inline layout. The shell
    hides this wrapper before first paint when its theme bootstrap runs.
    Replaced wholesale when React mounts (`createRoot`, not `hydrateRoot` —
    see decision 4: no hydration-mismatch failure mode to design around, so
    this doesn't try to pixel-match the client render). The JSON-LD script
    is a separate fragment (`json_ld_script`) injected into `<!--ssr:head-->`
    instead — see `app.routers.public_pages`."""
    return (
        f'<div class="site-server-content" style="{_CONTENT_WRAPPER_STYLE}">'
        + render_schedule_section(events, locale=locale)
        + render_faq_section(faq_items, locale=locale)
        + "</div>"
    )


def render_privacy_content(*, title: str, html_body: str) -> str:
    """Fragment for `/privacy`'s `<!--ssr:content-->` slot. *html_body* is
    already-sanitized output from ``app.services.policy_markdown.render_markdown``
    — the single renderer/sanitizer pair #944 established, reused rather than
    a second one (see decision 1's "Escaping is the part worth being
    deliberate about" section)."""
    return f'<div class="site-server-content" style="{_CONTENT_WRAPPER_STYLE}"><h1>{_text(title)}</h1>{html_body}</div>'


def render_content_page_content(*, title: str, html_body: str) -> str:
    """Fragment for a managed text page's `<!--ssr:content-->` slot. *html_body* is already-sanitised output of
    `app.services.policy_markdown.render_markdown`, the same renderer the privacy policy uses."""
    return render_privacy_content(title=title, html_body=html_body)


def render_past_editions_list_content(*, title: str, lead: str, editions: Sequence[Mapping]) -> str:
    """Fragment for the archive list's `<!--ssr:content-->` slot: each edition as a link with its dates
    and venue. Every item holds `name`, `href`, `dates` and `venue` (already formatted text)."""
    items_html = "".join(
        f'<li><a href="{_attr(item["href"])}">{_text(item["name"])}</a> — '
        f"{_text(item['dates'])}, {_text(item['venue'])}</li>"
        for item in editions
    )
    return (
        f'<div class="site-server-content" style="{_CONTENT_WRAPPER_STYLE}">'
        f"<h1>{_text(title)}</h1><p>{_text(lead)}</p><ul>{items_html}</ul></div>"
    )


def render_participants_content(*, title: str, lead: str, participants: Sequence[Mapping]) -> str:
    """Fragment for the producers overview's `<!--ssr:content-->` slot. Every item holds `name`,
    `description`, `website` (an http(s) address or empty) and `appearances`, each with the edition's
    `name` and `href` and the `role` as text. No registration or booking text."""

    def one(item: Mapping) -> str:
        name = _text(item["name"])
        if item["website"]:
            name = f'<a href="{_attr(item["website"])}" rel="noopener noreferrer">{name}</a>'
        appearances = "".join(
            f'<li><a href="{_attr(a["href"])}">{_text(a["name"])}</a> — {_text(a["role"])}</li>'
            for a in item["appearances"]
        )
        description = f"<p>{_text(item['description'])}</p>" if item["description"] else ""
        return f"<li><h2>{name}</h2>{description}<ul>{appearances}</ul></li>"

    return (
        f'<div class="site-server-content" style="{_CONTENT_WRAPPER_STYLE}">'
        f"<h1>{_text(title)}</h1><p>{_text(lead)}</p><ul>{''.join(one(item) for item in participants)}</ul></div>"
    )


def render_news_content(*, title: str, lead: str, years: Sequence[Mapping]) -> str:
    """Fragment for the press mentions page's `<!--ssr:content-->` slot: the items newest first, grouped under
    a heading per year. Every year holds `year` and `items`; every item `title`, `url` (an http(s) address),
    `outlet`, `date` (already formatted text) and `excerpt` (possibly empty). The links open the publisher's
    own page; there are no detail pages and no registration text."""

    def one(item: Mapping) -> str:
        excerpt = f"<p>{_text(item['excerpt'])}</p>" if item["excerpt"] else ""
        return (
            f'<li><a href="{_attr(item["url"])}" rel="noopener noreferrer">{_text(item["title"])}</a>'
            f"<br>{_text(item['outlet'])} — {_text(item['date'])}{excerpt}</li>"
        )

    sections = "".join(
        f"<section><h2>{_text(str(group['year']))}</h2><ul>{''.join(one(item) for item in group['items'])}</ul></section>"
        for group in years
    )
    return (
        f'<div class="site-server-content" style="{_CONTENT_WRAPPER_STYLE}">'
        f"<h1>{_text(title)}</h1><p>{_text(lead)}</p>{sections}</div>"
    )


def render_press_content(
    *, title: str, lead: str, intro_html: str, downloads: Sequence[Mapping], contact_label: str, contact_href: str
) -> str:
    """Fragment for the press kit page's `<!--ssr:content-->` slot: the managed introduction (*intro_html* is already
    sanitised, possibly empty), the downloads in order and a contact link. Every download holds `title`,
    `description` (possibly empty), `href` (the guarded download path), `type` and `size` (already formatted
    text). There are no registration or booking links."""

    def one(item: Mapping) -> str:
        description = f"<br>{_text(item['description'])}" if item["description"] else ""
        return (
            f'<li><a href="{_attr(item["href"])}">{_text(item["title"])}</a>'
            f" ({_text(item['type'])}, {_text(item['size'])}){description}</li>"
        )

    listing = f"<ul>{''.join(one(item) for item in downloads)}</ul>" if downloads else ""
    return (
        f'<div class="site-server-content" style="{_CONTENT_WRAPPER_STYLE}">'
        f"<h1>{_text(title)}</h1><p>{_text(lead)}</p>{intro_html}{listing}"
        f'<p><a href="{_attr(contact_href)}">{_text(contact_label)}</a></p></div>'
    )


def _name_list(title: str, names: Sequence[str]) -> str:
    if not names:
        return ""
    return f"<section><h2>{_text(title)}</h2><ul>{''.join(f'<li>{_text(name)}</li>' for name in names)}</ul></section>"


def render_past_edition_content(
    *,
    name: str,
    dates: str,
    venue: str,
    events: Sequence[Mapping],
    producers: Sequence[str],
    sponsors: Sequence[Mapping],
    locale: Locale,
    albums: Sequence[Mapping] = (),
) -> str:
    """Fragment for one archived edition's `<!--ssr:content-->` slot. *events* hold `date`, `start_time`,
    `title` and `description`; *sponsors* hold `name` and `tier` in tier order; *albums* (#1807) hold `title`,
    `href` and `count` (already formatted text). There is no registration or booking text: the edition
    has ended."""
    programme = ""
    if events:
        rows = "".join(
            f"<li>{_text(event['date'])} {_text(event['start_time'])} — {_text(event['title'])}"
            + (f"<br>{_text(event['description'])}" if event["description"] else "")
            + "</li>"
            for event in events
        )
        programme = f"<section><h2>{_text(SCHEDULE_TITLE[locale])}</h2><ul>{rows}</ul></section>"
    sponsor_html = ""
    if sponsors:
        groups = "".join(
            (f"<h3>{_text(SPONSOR_TIER_LABEL[tier][locale])}</h3>" if tier in SPONSOR_TIER_LABEL else "")
            + "<ul>"
            + "".join(f"<li>{_text(sponsor['name'])}</li>" for sponsor in group)
            + "</ul>"
            for tier, group in ((tier, list(group)) for tier, group in groupby(sponsors, key=lambda s: s["tier"]))
        )
        sponsor_html = f"<section><h2>{_text(SPONSORS_TITLE[locale])}</h2>{groups}</section>"
    return (
        f'<div class="site-server-content" style="{_CONTENT_WRAPPER_STYLE}">'
        f"<h1>{_text(name)}</h1><p>{_text(dates)}<br>{_text(venue)}</p>"
        + programme
        + _name_list(PRODUCERS_TITLE[locale], list(producers))
        + sponsor_html
        + _album_links(albums, locale)
        + "</div>"
    )


def _album_links(albums: Sequence[Mapping], locale: Locale) -> str:
    if not albums:
        return ""
    rows = "".join(
        f'<li><a href="{_attr(album["href"])}">{_text(album["title"])}</a> ({_text(album["count"])})</li>'
        for album in albums
    )
    return f"<section><h2>{_text(PHOTOS_TITLE[locale])}</h2><ul>{rows}</ul></section>"


def render_photos_content(*, title: str, lead: str, albums: Sequence[Mapping]) -> str:
    """Fragment for the gallery list's `<!--ssr:content-->` slot (#1807). Every album holds `title`, `href`,
    `edition` (the edition's name), `count` (already formatted text) and its cover: `cover_src`, `cover_alt` and
    the cover's `width` and `height`. No registration or booking text."""

    def one(album: Mapping) -> str:
        return (
            f'<li><a href="{_attr(album["href"])}">'
            f'<img src="{_attr(album["cover_src"])}" alt="{_attr(album["cover_alt"])}" '
            f'width="{int(album["width"])}" height="{int(album["height"])}" loading="lazy"><br>'
            f"{_text(album['title'])}</a> — {_text(album['edition'])}, {_text(album['count'])}</li>"
        )

    return (
        f'<div class="site-server-content" style="{_CONTENT_WRAPPER_STYLE}">'
        f"<h1>{_text(title)}</h1><p>{_text(lead)}</p><ul>{''.join(one(album) for album in albums)}</ul></div>"
    )


def render_album_content(
    *,
    title: str,
    description: str,
    edition: str,
    count: str,
    photos: Sequence[Mapping],
    back_label: str,
    back_href: str,
    edition_label: str,
    edition_href: str | None,
    privacy_note: str,
    privacy_label: str,
    privacy_href: str,
    removal_label: str,
    removal_href: str,
) -> str:
    """Fragment for one album's `<!--ssr:content-->` slot (#1807). Every photo holds `src`, `alt` (never empty), `width`,
    `height` and an optional `caption`. Ends with the privacy note and the request-removal link every album
    carries. No registration or booking text."""

    def one(photo: Mapping) -> str:
        caption = f"<figcaption>{_text(photo['caption'])}</figcaption>" if photo["caption"] else ""
        return (
            f'<li><figure><img src="{_attr(photo["src"])}" alt="{_attr(photo["alt"])}" '
            f'width="{int(photo["width"])}" height="{int(photo["height"])}" loading="lazy">{caption}</figure></li>'
        )

    edition_link = f'<a href="{_attr(edition_href)}">{_text(edition_label)}</a> · ' if edition_href else ""
    return (
        f'<div class="site-server-content" style="{_CONTENT_WRAPPER_STYLE}">'
        f"<h1>{_text(title)}</h1><p>{_text(edition)} · {_text(count)}</p>"
        + (f"<p>{_text(description)}</p>" if description else "")
        + f"<ul>{''.join(one(photo) for photo in photos)}</ul>"
        f'<p>{_text(privacy_note)} <a href="{_attr(privacy_href)}">{_text(privacy_label)}</a></p>'
        f'<p><a href="{_attr(removal_href)}">{_text(removal_label)}</a></p>'
        f'<p>{edition_link}<a href="{_attr(back_href)}">{_text(back_label)}</a></p></div>'
    )


__all__ = [
    "hero_preload_link",
    "inject_marker",
    "json_ld_script",
    "render_faq_section",
    "render_home_content",
    "render_album_content",
    "render_news_content",
    "render_past_edition_content",
    "render_participants_content",
    "render_past_editions_list_content",
    "render_photos_content",
    "render_press_content",
    "render_privacy_content",
    "render_schedule_section",
    "rewrite_head_meta",
]
