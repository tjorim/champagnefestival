/**
 * The public pages' slugs and their offline policy (#1808).
 *
 * This module has no imports on purpose: the public service worker (`src/sw/public.ts`) is a separate
 * bundle and must not pull in the message catalogue, and the navigation (`config/navigation.ts`) takes
 * its slugs from here so the two can never disagree. The slugs also have to equal the ones in the
 * backend's public page registry and in `app/router.tsx` (a test checks the router).
 *
 * The offline decision per page is written down in `docs/frontend-ui.md`, "Offline policy of the public
 * pages". `cached` pages are warmed by the service worker and open without a connection; `online-only`
 * pages are never cached, and the offline shell tells the visitor so.
 */

export type PublicLocale = "nl" | "fr" | "en";

export const PUBLIC_LOCALES: readonly PublicLocale[] = ["nl", "fr", "en"];

export type OfflinePolicy = "cached" | "online-only";

interface PublicPageDefinition {
  /** The page's slug per locale, without slashes. Dutch is unprefixed, English and French live under `/en` and `/fr`. */
  slugs: Record<PublicLocale, string>;
  offline: OfflinePolicy;
  /** Whether pages live below the slug (`/edities/<id>`); the policy covers them too. */
  hasSubPages?: boolean;
}

/** Keyed by the page's id in `navigationItems`. */
export const PUBLIC_PAGES = {
  editions: {
    slugs: { nl: "edities", en: "editions", fr: "editions-precedentes" },
    offline: "online-only",
    hasSubPages: true,
  },
  history: {
    slugs: { nl: "geschiedenis", en: "history", fr: "histoire" },
    offline: "cached",
  },
  "practical-information": {
    slugs: { nl: "praktisch", en: "practical-information", fr: "pratique" },
    offline: "cached",
  },
  participants: {
    slugs: { nl: "producenten", en: "producers", fr: "producteurs" },
    offline: "online-only",
  },
  news: {
    slugs: { nl: "in-de-pers", en: "in-the-news", fr: "dans-la-presse" },
    offline: "online-only",
  },
  press: {
    slugs: { nl: "pers", en: "press", fr: "presse" },
    offline: "online-only",
  },
  photos: {
    slugs: { nl: "fotos", en: "photos", fr: "photos" },
    offline: "online-only",
    hasSubPages: true,
  },
} as const satisfies Record<string, PublicPageDefinition>;

export type PublicPageId = keyof typeof PUBLIC_PAGES;

/** The landing page's offline pages: the shell and the public information it shows are always saved. */
export type OfflineKind = "home" | OfflinePolicy;

/**
 * Text pages (#1802) the service worker saves next to the landing page: their API keys, which are also
 * the page ids above. Keep this list equal to the `cached` pages that are managed text pages.
 */
export const CACHED_CONTENT_PAGE_KEYS = ["history", "practical-information"] as const;

/**
 * Responses the service worker must never store or serve: guarded downloads and files with an
 * unpublish guarantee. A press kit file is a guarded download, and an album photo is served only while
 * its album is public, with its own one-hour cache lifetime (`docs/photo-albums.md`).
 */
export const NEVER_CACHED_PATHS: readonly RegExp[] = [
  /^\/api\/press-kit\/[^/]+\/download\/?$/,
  /^\/api\/album-photos(?:\/|$)/,
];

export function isNeverCachedPath(pathname: string): boolean {
  return NEVER_CACHED_PATHS.some((pattern) => pattern.test(pathname));
}

/**
 * What the offline shell does with a path: `home` for the landing page (`/`, `/en`, `/fr`, `/nl`),
 * `cached` or `online-only` for a page of the table above, and `undefined` for anything else. The privacy
 * policy is a legal document that must be current, so it is online-only too.
 */
export function publicPathOfflineKind(pathname: string): OfflineKind | undefined {
  if (/^\/(?:nl|en|fr)?\/?$/.test(pathname)) return "home";
  const prefix = /^\/(en|fr)(?=\/)/.exec(pathname)?.[1] as PublicLocale | undefined;
  const locale = prefix ?? "nl";
  const [first, ...rest] = pathname
    .slice(prefix ? prefix.length + 1 : 0)
    .split("/")
    .filter(Boolean);
  if (first === "privacy" && rest.length === 0) return "online-only";
  for (const page of Object.values<PublicPageDefinition>(PUBLIC_PAGES)) {
    if (page.slugs[locale] !== first) continue;
    if (rest.length === 0 || (page.hasSubPages && rest.length === 1)) return page.offline;
  }
  return undefined;
}
