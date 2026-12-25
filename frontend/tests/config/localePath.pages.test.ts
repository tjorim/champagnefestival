import { expect, it } from "vitest";
import {
  EDITIONS_PATHS,
  EDITION_PATHS,
  HISTORY_PATHS,
  NEWS_PATHS,
  PARTICIPANTS_PATHS,
  PHOTO_ALBUM_PATHS,
  PHOTOS_PATHS,
  PRACTICAL_INFORMATION_PATHS,
  PRESS_PATHS,
} from "@/app/router";
import { localizedPublicPath, pathLocale } from "@/config/localePath";
import {
  editionsPageItem,
  historyPageItem,
  newsPageItem,
  pageLinkPath,
  participantsPageItem,
  photosPageItem,
  practicalInformationPageItem,
  pressPageItem,
} from "@/config/navigation";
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

it("keeps the router's text page paths equal to the page links' translated slugs", () => {
  expect(HISTORY_PATHS).toEqual(
    (["nl", "en", "fr"] as const).map((locale) => pageLinkPath(historyPageItem, locale)),
  );
  expect(PRACTICAL_INFORMATION_PATHS).toEqual(
    (["nl", "en", "fr"] as const).map((locale) =>
      pageLinkPath(practicalInformationPageItem, locale),
    ),
  );
});

it("keeps the router's producers paths equal to the page link's translated slugs", () => {
  expect(PARTICIPANTS_PATHS).toEqual([
    pageLinkPath(participantsPageItem, "nl"),
    pageLinkPath(participantsPageItem, "en"),
    pageLinkPath(participantsPageItem, "fr"),
  ]);
  expect(PARTICIPANTS_PATHS).toEqual(["/producenten", "/en/producers", "/fr/producteurs"]);
});

it("keeps the router's press mention paths equal to the page link's translated slugs", () => {
  expect(NEWS_PATHS).toEqual([
    pageLinkPath(newsPageItem, "nl"),
    pageLinkPath(newsPageItem, "en"),
    pageLinkPath(newsPageItem, "fr"),
  ]);
  expect(NEWS_PATHS).toEqual(["/in-de-pers", "/en/in-the-news", "/fr/dans-la-presse"]);
});

it("keeps the router's press kit paths equal to the page link's translated slugs", () => {
  expect(PRESS_PATHS).toEqual([
    pageLinkPath(pressPageItem, "nl"),
    pageLinkPath(pressPageItem, "en"),
    pageLinkPath(pressPageItem, "fr"),
  ]);
  expect(PRESS_PATHS).toEqual(["/pers", "/en/press", "/fr/presse"]);
});

it("keeps the router's photo gallery paths equal to the page link's translated slugs", () => {
  expect(PHOTOS_PATHS).toEqual([
    pageLinkPath(photosPageItem, "nl"),
    pageLinkPath(photosPageItem, "en"),
    pageLinkPath(photosPageItem, "fr"),
  ]);
  expect(PHOTOS_PATHS).toEqual(["/fotos", "/en/photos", "/fr/photos"]);
  expect(PHOTO_ALBUM_PATHS).toEqual(PHOTOS_PATHS.map((path) => `${path}/$albumId`));
});
