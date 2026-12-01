"""`sitemap.xml` generated from the public page registry (#1801).

Every published instance of every page is listed once per locale, each entry carrying
reciprocal `xhtml:link` alternates for all locales plus `x-default`, so the sitemap and the
`<link rel="alternate">` tags of the pages themselves come from the same URLs.
"""

from __future__ import annotations

from collections.abc import Sequence
from xml.sax.saxutils import escape, quoteattr

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.public_page_registry import LOCALES, PublicPage, alternate_urls, page_url


async def render_sitemap(db: AsyncSession, pages: Sequence[PublicPage]) -> str:
    entries: list[str] = []
    for page in pages:
        for instance in await page.list_instances(db):
            alternates = "".join(
                f'\n    <xhtml:link rel="alternate" hreflang={quoteattr(language)} href={quoteattr(url)} />'
                for language, url in alternate_urls(page, instance.params)
            )
            lastmod = f"\n    <lastmod>{instance.lastmod.isoformat()}</lastmod>" if instance.lastmod else ""
            for locale in LOCALES:
                entries.append(
                    f"  <url>\n    <loc>{escape(page_url(page, locale, instance.params))}</loc>"
                    f"{alternates}{lastmod}"
                    f"\n    <changefreq>{page.changefreq}</changefreq>"
                    f"\n    <priority>{page.priority:.1f}</priority>\n  </url>"
                )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
        + "\n".join(entries)
        + ("\n" if entries else "")
        + "</urlset>\n"
    )
