import { expect, test, type Page } from "@playwright/test";

/**
 * Image loading and layout stability of the new public pages (#1808), at phone width.
 *
 * There is no lab measurement here (no LCP or CLS numbers): those depend on the machine and the
 * network, so a threshold would flake in CI. These checks assert what the numbers come from instead,
 * deterministically: every image reserves its box before it loads (an aspect-ratio box or width and
 * height attributes, so nothing shifts when it arrives), only the images at the top of a page load
 * eagerly (they are the LCP candidates) and everything below the fold is lazy, and opening the photo
 * viewer does not move the page behind it. `docs/ui-maintenance.md` records what was checked by hand.
 */
test.use({ viewport: { width: 375, height: 667 } });

const NEWS_SEED = JSON.stringify([
  {
    id: "news-perf-1",
    title: "Champagnefestival lokt duizenden bezoekers",
    outlet: "Het Nieuwsblad",
    published_on: "2025-03-10",
    url: "https://www.nieuwsblad.example/champagnefestival",
    excerpt: "Een weekend vol bubbels, producenten en proevers.",
    image: `/uploads/news/${"a".repeat(32)}-${"b".repeat(64)}.jpg`,
  },
]);

const photo = (id: number, alt: string) => ({
  id: `photo-perf-${id}`,
  alt,
  caption: "",
  width: 1920,
  height: 1280,
  renditions: [
    { width: 480, height: 320, url: `/api/album-photos/photo-perf-${id}/480.webp` },
    { width: 960, height: 640, url: `/api/album-photos/photo-perf-${id}/960.webp` },
    { width: 1920, height: 1280, url: `/api/album-photos/photo-perf-${id}/1920.webp` },
  ],
});
const PHOTOS = [photo(1, "Een glas champagne"), photo(2, "Producenten"), photo(3, "De zaal")];
const ALBUMS_SEED = JSON.stringify([
  {
    id: "album-perf-1",
    title: "Openingsavond",
    description: "",
    edition_id: "march-2027",
    edition_year: 2024,
    edition_month: "march",
    edition_type: "festival",
    edition_archived: true,
    photo_count: PHOTOS.length,
    cover: PHOTOS[0],
    updated_at: "2026-12-01T09:00:00Z",
    photos: PHOTOS,
  },
]);

async function seed(page: Page, key: string, value: string) {
  await page.addInitScript(
    ([name, entries]) => window.localStorage.setItem(`msw:${name}`, entries),
    [key, value] as const,
  );
}

/** What each image of the page's main content declares before and while it loads. */
async function images(page: Page) {
  return page.locator("main#main-content img").evaluateAll((nodes) =>
    nodes.map((node) => {
      const image = node as HTMLImageElement;
      const box = image.parentElement;
      const sized = image.hasAttribute("width") && image.hasAttribute("height");
      return {
        loading: image.getAttribute("loading"),
        reserved: sized || (box !== null && getComputedStyle(box).aspectRatio !== "auto"),
      };
    }),
  );
}

test.describe("public pages at phone width", () => {
  test("news: the first image loads eagerly and reserves its box", async ({ page }) => {
    await seed(page, "news", NEWS_SEED);
    await page.goto("/in-de-pers");
    await expect(page.locator("main#main-content h2").first()).toBeVisible();
    const report = await images(page);
    expect(report).toEqual([{ loading: "eager", reserved: true }]);
  });

  test("photo list: the first cover loads eagerly and reserves its box", async ({ page }) => {
    await seed(page, "photo-albums", ALBUMS_SEED);
    await page.goto("/fotos");
    await expect(page.locator("main#main-content #photos li").first()).toBeVisible();
    expect(await images(page)).toEqual([{ loading: "eager", reserved: true }]);
  });

  test("album: the first row loads eagerly, the rest lazily, and every photo reserves its box", async ({
    page,
  }) => {
    await seed(page, "photo-albums", ALBUMS_SEED);
    await page.goto("/fotos/album-perf-1");
    await expect(page.locator("main#main-content #photos figure").first()).toBeVisible();
    expect(await images(page)).toEqual([
      { loading: "eager", reserved: true },
      { loading: "eager", reserved: true },
      { loading: "lazy", reserved: true },
    ]);
  });

  test("previous editions: images reserve their box and only the first loads eagerly", async ({
    page,
  }) => {
    await page.goto("/edities");
    await expect(page.locator("main#main-content h1")).toBeVisible();
    await page.waitForLoadState("networkidle");
    const report = await images(page);
    expect(report.every((image) => image.reserved)).toBe(true);
    expect(report.filter((image) => image.loading === "eager").length).toBeLessThanOrEqual(1);
  });

  test("the photo viewer leaves the page behind it where it is", async ({ page }) => {
    await seed(page, "photo-albums", ALBUMS_SEED);
    await page.goto("/fotos/album-perf-1");
    const heading = page.locator("main#main-content h1");
    await expect(heading).toBeVisible();
    await page.waitForLoadState("networkidle");
    const before = await heading.boundingBox();
    await page.getByRole("button", { name: /Een glas champagne/ }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible();
    // The viewer's photo declares its size, so it does not resize the dialog when it arrives.
    const viewerImage = dialog.locator("img");
    await expect(viewerImage).toHaveAttribute("width", "1920");
    await expect(viewerImage).toHaveAttribute("height", "1280");
    expect(await heading.boundingBox()).toEqual(before);
  });
});
