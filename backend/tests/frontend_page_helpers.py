"""The slugs of a public page must be the same in the backend registry and the frontend."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

from app.core.vocabularies import Locale

_FRONTEND = Path(__file__).parents[2] / "frontend" / "src"


def assert_frontend_page_slugs(page_id: str, slugs: Mapping[Locale, str]) -> None:
    """The navigation item *page_id* takes its slugs from `config/publicPages.ts`, and they equal *slugs*."""
    public_pages = (_FRONTEND / "config" / "publicPages.ts").read_text(encoding="utf-8")
    navigation = (_FRONTEND / "config" / "navigation.ts").read_text(encoding="utf-8")
    expected = f'slugs: {{ nl: "{slugs["nl"]}", en: "{slugs["en"]}", fr: "{slugs["fr"]}" }},'
    entry = rf'^  "?{re.escape(page_id)}"?: \{{\n    {re.escape(expected)}$'
    assert re.search(entry, public_pages, re.MULTILINE), f"publicPages.ts: {page_id} must have {expected}"
    assert f'id: "{page_id}"' in navigation
    accessor = rf'PUBLIC_PAGES(\.{re.escape(page_id)}|\["{re.escape(page_id)}"\])\.slugs'
    assert re.search(accessor, navigation), f"navigation.ts: {page_id} must take its slugs from PUBLIC_PAGES"
