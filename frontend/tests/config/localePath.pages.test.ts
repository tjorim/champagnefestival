import { expect, it } from "vitest";
import { EDITIONS_PATHS, EDITION_PATHS } from "@/app/router";
import { localizedPublicPath, pathLocale } from "@/config/localePath";
import { editionsPageItem, pageLinkPath } from "@/config/navigation";
import { pastEditionPath, pastEditionsPath } from "@/lib/editions/pastEditionPath";

it("keeps the router's archive paths equal to the page link's translated slugs", () => {
  expect(EDITIONS_PATHS).toEqual([
    pageLinkPath(editionsPageItem, "nl"),
    pageLinkPath(editionsPageItem, "en"),
    pageLinkPath(editionsPageItem, "fr"),
  ]);
  expect(EDITION_PATHS).toEqual(EDITIONS_PATHS.map((path) => `${path}/$editionId`));
  expect(pastEditionsPath("fr")).toBe("/fr/editions-precedentes");
  expect(pastEditionPath("2025-march", "en")).toBe("/en/editions/2025-march");
});

it("reads the locale of a prefixed page path and ignores unknown ones", () => {
  expect(pathLocale("/en/editions")).toBe("en");
  expect(pathLocale("/fr/editions-precedentes/2025-march")).toBe("fr");
  expect(pathLocale("/edities")).toBeUndefined();
  for (const path of ["/en/edities", "/fr/editions", "/en/unknown", "/en/editionsx"])
    expect(pathLocale(path)).toBeUndefined();
});

it("switches the language of a page path to the target locale's slug, keeping the edition", () => {
  expect(localizedPublicPath("/edities", "en")).toBe("/en/editions");
  expect(localizedPublicPath("/edities/2025-march", "fr")).toBe(
    "/fr/editions-precedentes/2025-march",
  );
  expect(localizedPublicPath("/en/editions/2025-march", "nl")).toBe("/edities/2025-march");
  expect(localizedPublicPath("/fr/editions-precedentes", "en")).toBe("/en/editions");
  expect(localizedPublicPath("/en/editions/", "fr")).toBe("/fr/editions-precedentes");
});
