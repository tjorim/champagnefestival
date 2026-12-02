"""The managed text pages that exist (#1802, step 5 of #1670).

A page is a row in ``content_pages`` named by its ``key``; what is fixed per key lives here, in code: the
translated URL slugs (so the navigation, the public page registry and the sitemap agree and an admin cannot
rename a URL that search engines know) and the starting titles migration 025 seeds. A later page of the same
kind adds a definition here and a migration that seeds its row. The press kit's introduction text is one that
no page of its own shows (``standalone=False``): the press kit page does (``app.services.public_page_press``).

Keep the slugs equal to the page items in ``frontend/src/config/navigation.ts``.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.core.vocabularies import Locale


@dataclass(frozen=True)
class ContentPageDefinition:
    key: str
    slugs: dict[Locale, str]
    """The page's slug per locale: `geschiedenis`, `history`, `histoire`."""
    titles: dict[Locale, str]
    """The titles a new row starts with; an admin edits them afterwards."""
    sort_order: int
    """Where the page goes in the admin list."""
    standalone: bool = True
    """Whether the text is a public page of its own. False when another page shows it (the press kit's
    introduction, #1806): the page is then registered by that feature, with these slugs."""


HISTORY = ContentPageDefinition(
    key="history",
    slugs={"nl": "geschiedenis", "en": "history", "fr": "histoire"},
    titles={"nl": "Geschiedenis", "en": "History", "fr": "Histoire"},
    sort_order=0,
)

PRACTICAL_INFORMATION = ContentPageDefinition(
    key="practical-information",
    slugs={"nl": "praktisch", "en": "practical-information", "fr": "pratique"},
    titles={"nl": "Praktische informatie", "en": "Practical information", "fr": "Informations pratiques"},
    sort_order=1,
)

PRESS = ContentPageDefinition(
    key="press",
    slugs={"nl": "pers", "en": "press", "fr": "presse"},
    titles={"nl": "Persmap", "en": "Press kit", "fr": "Dossier de presse"},
    sort_order=2,
    standalone=False,
)
"""The introduction text of the press kit page (#1806): `/pers`, `/en/press`, `/fr/presse`. The page lists the
downloads below this text and is registered by `app.services.public_page_press` with these slugs."""

CONTENT_PAGE_DEFINITIONS: tuple[ContentPageDefinition, ...] = (HISTORY, PRACTICAL_INFORMATION, PRESS)
DEFINITIONS_BY_KEY: dict[str, ContentPageDefinition] = {page.key: page for page in CONTENT_PAGE_DEFINITIONS}
