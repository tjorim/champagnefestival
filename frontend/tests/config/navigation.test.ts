import { describe, expect, it } from "vitest";
import {
  editionsPageItem,
  historyPageItem,
  isCurrentPath,
  navigationItems,
  newsPageItem,
  pressPageItem,
  photosPageItem,
  pageLinkPath,
  resolveNavigation,
  type NavigationContext,
  type NavigationItem,
  practicalInformationPageItem,
} from "@/config/navigation";

const history = historyPageItem;
const editions = editionsPageItem;
const list: NavigationItem[] = [
  editions,
  history,
  ...navigationItems.filter((item) => item.kind === "anchor"),
];

function context(overrides: Partial<NavigationContext> = {}): NavigationContext {
  return {
    locale: "nl",
    currentPath: "/",
    anchorBase: "",
    hasOtherEvents: false,
    publishedPages: new Set(),
    ...overrides,
  };
}

describe("navigation list", () => {
  it("links the archive, the text pages, the producers page, the press mentions, the press kit and the photos and has no registration or orders entry in production", () => {
    expect(navigationItems.filter((item) => item.kind === "page").map((item) => item.id)).toEqual([
      "editions",
      "history",
      "practical-information",
      "participants",
      "news",
      "press",
      "photos",
    ]);
    expect(navigationItems.map((item) => item.id)).toEqual([
      "editions",
      "history",
      "practical-information",
      "participants",
      "news",
      "press",
      "photos",
      "schedule",
      "other-events",
      "faq",
      "map",
      "contact",
    ]);
  });
});

describe("press mentions page", () => {
  it("uses the translated slugs the backend registry serves", () => {
    expect(pageLinkPath(newsPageItem, "nl")).toBe("/in-de-pers");
    expect(pageLinkPath(newsPageItem, "en")).toBe("/en/in-the-news");
    expect(pageLinkPath(newsPageItem, "fr")).toBe("/fr/dans-la-presse");
  });

  it("is linked only while a press mention is published", () => {
    const hidden = resolveNavigation(navigationItems, context());
    expect(hidden.pages.map((link) => link.id)).not.toContain("news");
    const shown = resolveNavigation(
      navigationItems,
      context({ locale: "en", publishedPages: new Set(["news"]) }),
    );
    expect(shown.pages).toEqual([expect.objectContaining({ id: "news", href: "/en/in-the-news" })]);
  });
});

describe("press kit page", () => {
  it("uses the translated slugs the backend registry serves", () => {
    expect(pageLinkPath(pressPageItem, "nl")).toBe("/pers");
    expect(pageLinkPath(pressPageItem, "en")).toBe("/en/press");
    expect(pageLinkPath(pressPageItem, "fr")).toBe("/fr/presse");
  });

  it("is linked only while the page has something to show", () => {
    const hidden = resolveNavigation(navigationItems, context());
    expect(hidden.pages.map((link) => link.id)).not.toContain("press");
    const shown = resolveNavigation(
      navigationItems,
      context({ locale: "fr", publishedPages: new Set(["press"]) }),
    );
    expect(shown.pages).toEqual([expect.objectContaining({ id: "press", href: "/fr/presse" })]);
  });
});

describe("photos page", () => {
  it("uses the translated slugs the backend registry serves", () => {
    expect(pageLinkPath(photosPageItem, "nl")).toBe("/fotos");
    expect(pageLinkPath(photosPageItem, "en")).toBe("/en/photos");
    expect(pageLinkPath(photosPageItem, "fr")).toBe("/fr/photos");
  });

  it("is linked only while an album is public", () => {
    const hidden = resolveNavigation(navigationItems, context());
    expect(hidden.pages.map((link) => link.id)).not.toContain("photos");
    const shown = resolveNavigation(
      navigationItems,
      context({ locale: "en", publishedPages: new Set(["photos"]) }),
    );
    expect(shown.pages).toEqual([expect.objectContaining({ id: "photos", href: "/en/photos" })]);
  });

  it("is the current page on an album below it", () => {
    const shown = resolveNavigation(
      navigationItems,
      context({ currentPath: "/fotos/album_1", publishedPages: new Set(["photos"]) }),
    );
    expect(shown.pages[0]).toMatchObject({ id: "photos", current: true });
  });
});

describe("text pages", () => {
  it("use the translated slugs the backend registry serves", () => {
    expect(pageLinkPath(practicalInformationPageItem, "nl")).toBe("/praktisch");
    expect(pageLinkPath(practicalInformationPageItem, "en")).toBe("/en/practical-information");
    expect(pageLinkPath(practicalInformationPageItem, "fr")).toBe("/fr/pratique");
  });
});

describe("pageLinkPath", () => {
  it("leaves Dutch unprefixed and puts the translated slug under /en and /fr", () => {
    expect(pageLinkPath(history, "nl")).toBe("/geschiedenis");
    expect(pageLinkPath(history, "en")).toBe("/en/history");
    expect(pageLinkPath(history, "fr")).toBe("/fr/histoire");
  });
});

describe("isCurrentPath", () => {
  it("matches the page itself, a trailing slash and the pages below it", () => {
    expect(isCurrentPath("/en/editions", "/en/editions")).toBe(true);
    expect(isCurrentPath("/en/editions", "/en/editions/")).toBe(true);
    expect(isCurrentPath("/en/editions", "/en/editions/2026")).toBe(true);
  });

  it("does not match a sibling that starts with the same letters, or an unknown path", () => {
    expect(isCurrentPath("/en/editions", "/en/editions-archive")).toBe(false);
    expect(isCurrentPath("/en/editions", "/en")).toBe(false);
    expect(isCurrentPath("/en/editions", "")).toBe(false);
  });
});

describe("resolveNavigation", () => {
  it("shows a page link only once its page is published", () => {
    const none = resolveNavigation(list, context());
    expect(none.pages).toEqual([]);
    expect(none.grouped).toBe(false);

    const some = resolveNavigation(list, context({ publishedPages: new Set(["history"]) }));
    expect(some.pages.map((link) => link.id)).toEqual(["history"]);
  });

  it("keeps page links in list order with translated paths per locale", () => {
    const published = new Set(["history", "editions"]);
    const nl = resolveNavigation(list, context({ publishedPages: published }));
    expect(nl.pages.map((link) => link.href)).toEqual(["/edities", "/geschiedenis"]);

    const fr = resolveNavigation(list, context({ locale: "fr", publishedPages: published }));
    expect(fr.pages.map((link) => link.href)).toEqual(["/fr/editions-precedentes", "/fr/histoire"]);
  });

  it("marks only the page being shown as current", () => {
    const published = new Set(["history", "editions"]);
    const resolved = resolveNavigation(
      list,
      context({ locale: "en", currentPath: "/en/editions/2026", publishedPages: published }),
    );
    expect(resolved.pages.map((link) => [link.id, link.current])).toEqual([
      ["editions", true],
      ["history", false],
    ]);
    expect(resolved.sections.every((link) => !link.current)).toBe(true);
  });

  it("keeps anchors in-page on the landing page and prefixes them on an inner page", () => {
    const home = resolveNavigation(list, context());
    expect(home.sections.map((link) => link.href)).toEqual([
      "#schedule",
      "#faq",
      "#map",
      "#contact",
    ]);

    const inner = resolveNavigation(list, context({ anchorBase: "/en", locale: "en" }));
    expect(inner.sections.map((link) => link.href)).toEqual([
      "/en#schedule",
      "/en#faq",
      "/en#map",
      "/en#contact",
    ]);

    const dutchInner = resolveNavigation(list, context({ anchorBase: "/" }));
    expect(dutchInner.sections[0]?.href).toBe("/#schedule");
  });

  it("shows Other events only while there is something to show", () => {
    const without = resolveNavigation(list, context());
    expect(without.sections.map((link) => link.id)).not.toContain("other-events");
    const withEvents = resolveNavigation(list, context({ hasOtherEvents: true }));
    expect(withEvents.sections.map((link) => link.id)).toContain("other-events");
  });

  it("groups the sections only when page links sit next to them", () => {
    expect(resolveNavigation(list, context()).grouped).toBe(false);
    expect(resolveNavigation(list, context({ publishedPages: new Set(["history"]) })).grouped).toBe(
      true,
    );
  });
});
