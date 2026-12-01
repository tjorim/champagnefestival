"""Compose a registered page into the built frontend shell (#1801, from #992).

The shell (`index.html` as built by Vite) stays owned by the frontend; this module reads
it, asks the page's renderer for its fragment and metadata, and lets
`app.services.public_render` rewrite the head and fill the slots.
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.vocabularies import Locale
from app.services.errors import NotFoundError
from app.services.public_page_registry import PageContext, Params, PublicPage, alternate_urls, page_url
from app.services.public_render import inject_marker, rewrite_head_meta


class _ShellCache:
    """The built `index.html`, re-read when the file's mtime changes (a frontend deploy
    replaces this file and its hashed asset names while the backend keeps running, so
    caching it at process start would serve `<script>` tags pointing at assets that no
    longer exist)."""

    def __init__(self) -> None:
        self._content: str | None = None
        self._mtime: float | None = None

    def read(self, path: Path) -> str | None:
        try:
            stat = path.stat()
        except OSError:
            return None
        if self._content is not None and self._mtime == stat.st_mtime:
            return self._content
        try:
            content = path.read_text(encoding="utf-8")
        except OSError:
            return None
        self._content = content
        self._mtime = stat.st_mtime
        return content


_shell_cache = _ShellCache()


def read_shell() -> str | None:
    """``None`` when the frontend build isn't mounted/present — callers return a 404 rather than crash."""
    return _shell_cache.read(Path(settings.frontend_dist_path) / "index.html")


async def render_document(db: AsyncSession, page: PublicPage, *, locale: Locale, params: Params) -> str:
    """The full HTML document of *page* for *locale*. Raises `NotFoundError` when the build is
    missing or the renderer reports the page as unpublished or unknown."""
    shell = read_shell()
    if shell is None:
        raise NotFoundError("Frontend build not found.")

    rendered = await page.render(PageContext(db=db, locale=locale, params=params))
    html_out = rewrite_head_meta(
        shell,
        title=rendered.title,
        description=rendered.description,
        url=page_url(page, locale, params),
        locale=rendered.content_locale,
        image=rendered.image,
        alternates=alternate_urls(page, params),
    )
    return inject_marker(inject_marker(html_out, "ssr:head", rendered.head), "ssr:content", rendered.content)
