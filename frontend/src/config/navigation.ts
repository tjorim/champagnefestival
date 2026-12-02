import { m } from "@/paraglide/messages";
import type { Locale } from "@/paraglide/runtime";

/** Everything the list needs to know about the current visit to decide what to show. */
export interface NavigationContext {
  locale: Locale;
  /** Path of the page being shown, without a hash (`/en/history`); empty when unknown. */
  currentPath: string;
  /** Prefix of in-page anchors: empty on the landing page, its own path on an inner page. */
  anchorBase: string;
  /** Whether the landing page has an "Other events" section to link to. */
  hasOtherEvents: boolean;
  /** Ids of the page links whose page is published; a page not in here is not linked. */
  publishedPages: ReadonlySet<string>;
}

interface NavigationItemBase {
  /** Stable id, also the key of `publishedPages` for a page link. */
  id: string;
  getLabel: () => string;
}

/** A section of the landing page, reached through its fragment. */
export interface AnchorNavigationItem extends NavigationItemBase {
  kind: "anchor";
  /** Id of the section element, without the `#`. */
  anchor: string;
  /** Hide the entry while its section is not shown. */
  isVisible?: (context: NavigationContext) => boolean;
}

/** A real page of the site. */
export interface PageNavigationItem extends NavigationItemBase {
  kind: "page";
  /**
   * The page's slug per locale, without slashes (`{ nl: "geschiedenis", en: "history",
   * fr: "histoire" }`). Dutch is unprefixed, English and French live under `/en` and `/fr`.
   * Keep them equal to the page's slugs in the backend's public page registry.
   */
  slugs: Record<Locale, string>;
}

export type NavigationItem = AnchorNavigationItem | PageNavigationItem;

/** The archive of previous editions (#1803): `/edities`, with one page per edition below it. */
export const editionsPageItem: PageNavigationItem = {
  kind: "page",
  id: "editions",
  slugs: { nl: "edities", en: "editions", fr: "editions-precedentes" },
  getLabel: () => m.nav_previous_editions(),
};

/** History (#1802), a managed text page. The id is the page's key in the backend (`content_pages`). */
export const historyPageItem: PageNavigationItem = {
  kind: "page",
  id: "history",
  slugs: { nl: "geschiedenis", en: "history", fr: "histoire" },
  getLabel: () => m.nav_history(),
};

/** Practical information (#1802), a managed text page: getting there, accessibility, what to expect. */
export const practicalInformationPageItem: PageNavigationItem = {
  kind: "page",
  id: "practical-information",
  slugs: { nl: "praktisch", en: "practical-information", fr: "pratique" },
  getLabel: () => m.nav_practical_information(),
};

/** The producers and sponsors of previous editions (#1804): `/producenten`. */
export const participantsPageItem: PageNavigationItem = {
  kind: "page",
  id: "participants",
  slugs: { nl: "producenten", en: "producers", fr: "producteurs" },
  getLabel: () => m.nav_producers(),
};

/** The press mentions (#1805): `/in-de-pers`, external links to articles on the publishers' own sites. */
export const newsPageItem: PageNavigationItem = {
  kind: "page",
  id: "news",
  slugs: { nl: "in-de-pers", en: "in-the-news", fr: "dans-la-presse" },
  getLabel: () => m.nav_news(),
};

/**
 * The press kit (#1806): `/pers`, the downloads for journalists below a managed introduction text. The id is
 * also the key of that text in the backend (`content_pages`), so its publication links the page too.
 */
export const pressPageItem: PageNavigationItem = {
  kind: "page",
  id: "press",
  slugs: { nl: "pers", en: "press", fr: "presse" },
  getLabel: () => m.nav_press(),
};

/**
 * The photo albums (#1807): `/fotos`, one page per album below it (`/fotos/<id>`, the album's id is its stable
 * address). Shown while at least one album is public.
 */
export const photosPageItem: PageNavigationItem = {
  kind: "page",
  id: "photos",
  slugs: { nl: "fotos", en: "photos", fr: "photos" },
  getLabel: () => m.nav_photos(),
};

/**
 * The one list header, mobile menu and footer read. Landing-page sections are anchors; a page
 * link shows only once its id is in `publishedPages`, so the list never links to a page that
 * does not exist. Pages are added here by the issue that adds the page, in display order (Previous
 * editions, #1803, is the first). Keep the "My orders" entry (#953) out until its email gate passes, and do
 * not add an entry that presents registering as the way in.
 */
export const navigationItems: NavigationItem[] = [
  editionsPageItem,
  historyPageItem,
  practicalInformationPageItem,
  participantsPageItem,
  newsPageItem,
  pressPageItem,
  photosPageItem,
  { kind: "anchor", id: "schedule", anchor: "schedule", getLabel: () => m.nav_schedule() },
  {
    kind: "anchor",
    id: "other-events",
    anchor: "other-events",
    getLabel: () => m.nav_other_events(),
    isVisible: ({ hasOtherEvents }) => hasOtherEvents,
  },
  { kind: "anchor", id: "faq", anchor: "faq", getLabel: () => m.nav_faq() },
  { kind: "anchor", id: "map", anchor: "map", getLabel: () => m.nav_location() },
  { kind: "anchor", id: "contact", anchor: "contact", getLabel: () => m.nav_contact() },
];

export interface NavigationLink {
  id: string;
  label: string;
  href: string;
  /** True for the page link of the page being shown (rendered with `aria-current="page"`). */
  current: boolean;
}

export interface ResolvedNavigation {
  /** Page links, in list order. */
  pages: NavigationLink[];
  /** Landing-page section links, in list order. */
  sections: NavigationLink[];
  /**
   * Whether the header groups the sections under one "This edition" entry. Only worth it once
   * there are page links next to them; with sections alone the header stays a flat row.
   */
  grouped: boolean;
}

/** The path of a page link in a locale: `/geschiedenis`, `/en/history`. */
export function pageLinkPath(item: PageNavigationItem, locale: Locale): string {
  const slug = item.slugs[locale];
  return locale === "nl" ? `/${slug}` : `/${locale}/${slug}`;
}

function normalisePath(path: string): string {
  return path.replace(/\/+$/, "") || "/";
}

/** A page is current on its own path and below it (`/edities` also covers `/edities/2026`). */
export function isCurrentPath(href: string, currentPath: string): boolean {
  if (!currentPath) return false;
  const target = normalisePath(href);
  const here = normalisePath(currentPath);
  return here === target || here.startsWith(`${target}/`);
}

/** Apply the visibility rules and locale to the list. */
export function resolveNavigation(
  items: readonly NavigationItem[],
  context: NavigationContext,
): ResolvedNavigation {
  const pages: NavigationLink[] = [];
  const sections: NavigationLink[] = [];

  for (const item of items) {
    if (item.kind === "page") {
      if (!context.publishedPages.has(item.id)) continue;
      const href = pageLinkPath(item, context.locale);
      pages.push({
        id: item.id,
        label: item.getLabel(),
        href,
        current: isCurrentPath(href, context.currentPath),
      });
    } else {
      if (item.isVisible && !item.isVisible(context)) continue;
      sections.push({
        id: item.id,
        label: item.getLabel(),
        href: `${context.anchorBase}#${item.anchor}`,
        current: false,
      });
    }
  }

  return { pages, sections, grouped: pages.length > 0 && sections.length > 0 };
}
