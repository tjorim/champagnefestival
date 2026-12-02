import { describe, expect, it } from "vitest";
import { navigationItems, pageLinkPath } from "@/config/navigation";
import {
  CACHED_CONTENT_PAGE_KEYS,
  PUBLIC_LOCALES,
  PUBLIC_PAGES,
  isNeverCachedPath,
  publicPathOfflineKind,
} from "@/config/publicPages";
import {
  EDITIONS_PATHS,
  HISTORY_PATHS,
  NEWS_PATHS,
  PARTICIPANTS_PATHS,
  PHOTOS_PATHS,
  PHOTO_ALBUM_PATHS,
  PRACTICAL_INFORMATION_PATHS,
  PRESS_PATHS,
} from "@/app/router";

describe("public page offline policy", () => {
  it("decides every page of the navigation, and nothing else", () => {
    const ids = navigationItems.flatMap((item) => (item.kind === "page" ? [item.id] : []));
    expect([...ids].sort()).toEqual(Object.keys(PUBLIC_PAGES).sort());
  });

  it("saves only the landing page and the managed text pages", () => {
    const cached = Object.entries(PUBLIC_PAGES)
      .filter(([, page]) => page.offline === "cached")
      .map(([id]) => id);
    expect([...cached].sort()).toEqual([...CACHED_CONTENT_PAGE_KEYS].sort());
    expect(cached).toEqual(["history", "practical-information"]);
  });

  it("keeps news, press kit, photos and previous editions out of the cache", () => {
    for (const id of ["news", "press", "photos", "editions", "participants"] as const) {
      expect(PUBLIC_PAGES[id].offline).toBe("online-only");
    }
  });

  it("matches the paths of the router, in every locale", () => {
    const expected: [readonly string[], string, string?][] = [
      [HISTORY_PATHS, "cached"],
      [PRACTICAL_INFORMATION_PATHS, "cached"],
      [NEWS_PATHS, "online-only"],
      [PRESS_PATHS, "online-only"],
      [PHOTOS_PATHS, "online-only"],
      [PARTICIPANTS_PATHS, "online-only"],
      [EDITIONS_PATHS, "online-only"],
    ];
    for (const [paths, kind] of expected) {
      for (const path of paths) expect(publicPathOfflineKind(path)).toBe(kind);
    }
    for (const path of [...PHOTO_ALBUM_PATHS, "/edities/$editionId"]) {
      expect(
        publicPathOfflineKind(path.replace("$albumId", "a1").replace("$editionId", "e1")),
      ).toBe("online-only");
    }
  });

  it("agrees with the navigation's own link paths", () => {
    for (const item of navigationItems) {
      if (item.kind !== "page") continue;
      for (const locale of PUBLIC_LOCALES) {
        expect(publicPathOfflineKind(pageLinkPath(item, locale))).toBe(
          PUBLIC_PAGES[item.id as keyof typeof PUBLIC_PAGES].offline,
        );
      }
    }
  });

  it("knows the landing page and nothing outside the public pages", () => {
    for (const path of ["/", "/nl", "/en", "/fr", "/en/", "/nl/"]) {
      expect(publicPathOfflineKind(path)).toBe("home");
    }
    for (const path of [
      "/admin",
      "/check-in",
      "/me",
      "/signage/lobby",
      "/en/unknown",
      "/geschiedenis/extra",
      "/en/geschiedenis",
      "/history",
    ]) {
      expect(publicPathOfflineKind(path)).toBeUndefined();
    }
  });

  it("treats the privacy policy as a page that needs a connection", () => {
    expect(publicPathOfflineKind("/privacy")).toBe("online-only");
    expect(publicPathOfflineKind("/fr/privacy")).toBe("online-only");
  });

  it("never caches guarded downloads and album photos", () => {
    expect(isNeverCachedPath("/api/press-kit/abc/download")).toBe(true);
    expect(isNeverCachedPath("/api/album-photos/p1/960.webp")).toBe(true);
    expect(isNeverCachedPath("/api/content-pages/published")).toBe(false);
    expect(isNeverCachedPath("/api/settings")).toBe(false);
  });
});
