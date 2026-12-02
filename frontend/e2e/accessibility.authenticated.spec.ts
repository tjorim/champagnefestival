import { expect, test } from "@playwright/test";
import {
  AXE_SCENARIOS,
  AXE_THEMES,
  expectNoAxeViolations,
  prepareScenario,
  scenariosForTheme,
  seedVisualTheme,
} from "./axe";

/**
 * Page-level axe scans of the admin shell, run logged in as the dev-bypass
 * admin (see auth.setup.ts). Public routes are in accessibility.spec.ts.
 */
const ADMIN_ROUTES: readonly {
  path: string;
  ready: string;
  settled: string;
}[] = [
  // Scan both the task home and the registration workspace after their data settles.
  {
    path: "/admin",
    ready: "section#admin.admin-authenticated",
    settled: "text=/Pending bookings: [0-9]+/",
  },
  {
    path: "/admin?section=registrations",
    ready: "section#admin.admin-authenticated",
    settled: "text=alice@moet.com",
  },
];

// Scan both admin destinations in every visual theme.
for (const theme of AXE_THEMES) {
  for (const route of ADMIN_ROUTES) {
    test.describe(`axe: ${route.path} (authenticated) [${theme.value}]`, () => {
      for (const scenario of scenariosForTheme(theme)) {
        test(scenario.name, async ({ page }) => {
          await prepareScenario(page, scenario);
          await seedVisualTheme(page, theme.value);
          await page.goto(route.path);
          await expect(page.locator("html")).toHaveAttribute("data-visual-theme", theme.value);
          await expect(page.locator(route.ready)).toBeVisible();
          await expect(page.locator(route.settled).first()).toBeVisible();
          // Not "networkidle": the admin shell keeps live-update requests in flight.
          await page.waitForLoadState("load");
          await expectNoAxeViolations(page, route.path, scenario, theme.value);
        });
      }
    });
  }
}

/**
 * The press mentions screen (#1805) with its seeded rows, and its editor dialog open. The unpublished
 * row is marked with a badge rather than dimmed: dimmed text fails the colour contrast check.
 */
for (const scenario of AXE_SCENARIOS) {
  test(`axe: /admin?section=news (authenticated) [${scenario.name}]`, async ({ page }) => {
    await prepareScenario(page, scenario);
    await page.addInitScript(() => localStorage.setItem("PARAGLIDE_LOCALE", "en"));
    await page.goto("/admin?section=news");
    await expect(page.locator("section#admin.admin-authenticated")).toBeVisible();
    await expect(page.getByText("Kleine producenten schitteren in Bredene")).toBeVisible();
    await expect(page.getByText("Unpublished")).toBeVisible();
    await page.waitForLoadState("load");
    await expectNoAxeViolations(page, "/admin?section=news", scenario);

    await page.getByRole("button", { name: "Add press mention" }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await expectNoAxeViolations(page, "/admin?section=news (editor)", scenario);
  });
}

/**
 * The press kit screen (#1806) with its seeded rows (one without a file, shown with a badge and a disabled
 * Publish button), and its editor dialog open. Unpublished rows are not dimmed: dimmed text fails the contrast check.
 */
for (const scenario of AXE_SCENARIOS) {
  test(`axe: /admin?section=press-kit (authenticated) [${scenario.name}]`, async ({ page }) => {
    await prepareScenario(page, scenario);
    await page.addInitScript(() => localStorage.setItem("PARAGLIDE_LOCALE", "en"));
    await page.goto("/admin?section=press-kit");
    await expect(page.locator("section#admin.admin-authenticated")).toBeVisible();
    await expect(page.getByText("Persbericht")).toBeVisible();
    await expect(page.getByText("No file")).toBeVisible();
    await page.waitForLoadState("load");
    await expectNoAxeViolations(page, "/admin?section=press-kit", scenario);

    await page.getByRole("button", { name: "Add download" }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await expectNoAxeViolations(page, "/admin?section=press-kit (editor)", scenario);
  });
}

/**
 * The photo albums screen (#1807) with its seeded rows (a published album with two photos, a draft without any),
 * the photo panel of the first album with an upload field, and the dialog that edits a photo's texts. Unpublished
 * rows are not dimmed: dimmed text fails the contrast check.
 */
for (const scenario of AXE_SCENARIOS) {
  test(`axe: /admin?section=photo-albums (authenticated) [${scenario.name}]`, async ({ page }) => {
    await prepareScenario(page, scenario);
    await page.addInitScript(() => localStorage.setItem("PARAGLIDE_LOCALE", "en"));
    await page.goto("/admin?section=photo-albums");
    await expect(page.locator("section#admin.admin-authenticated")).toBeVisible();
    await expect(page.getByText("Openingsavond")).toBeVisible();
    await expect(page.getByText("No photos")).toBeVisible();
    await page.waitForLoadState("load");
    await expectNoAxeViolations(page, "/admin?section=photo-albums", scenario);

    await page.getByRole("button", { name: "Photos of Openingsavond" }).click();
    await expect(page.getByRole("region", { name: "Photos of Openingsavond" })).toBeVisible();
    await expect(page.getByText("No alt text")).toBeVisible();
    await expectNoAxeViolations(page, "/admin?section=photo-albums (photos)", scenario);

    await page.getByRole("button", { name: "Edit the texts of photo 2" }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await expectNoAxeViolations(page, "/admin?section=photo-albums (photo texts)", scenario);
  });
}

/**
 * Every section of the admin sidebar, not just the default Registrations view: each one is
 * a different screen with its own tables, forms and badges. Sections are read from the
 * sidebar so a new one is covered without editing this list.
 */
for (const scenario of AXE_SCENARIOS) {
  test(`axe: every admin section (authenticated) [${scenario.name}]`, async ({ page }) => {
    test.setTimeout(240_000);
    const menu = page.locator('[data-sidebar="menu-button"], [data-sidebar="menu-sub-button"]');

    await prepareScenario(page, scenario);
    await page.goto("/admin?section=registrations");
    await expect(page.locator("section#admin.admin-authenticated")).toBeVisible();
    await expect(page.locator("text=alice@moet.com").first()).toBeVisible();

    const openNavigation = async () => {
      if (scenario.name === "narrow") {
        await page.locator('[data-sidebar="trigger"]').click();
      }
    };
    await openNavigation();

    // Open every collapsed group so its sections are reachable.
    for (let attempt = 0; attempt < 8; attempt++) {
      const collapsed = menu.and(page.locator('[aria-expanded="false"]')).first();
      if ((await collapsed.count()) === 0) break;
      await collapsed.click();
    }

    const sections = menu.and(page.locator(":not([aria-expanded])"));
    const labels = (await sections.allTextContents()).map((label) => label.trim());
    expect(labels.length).toBeGreaterThan(10);

    for (const label of labels) {
      await sections.filter({ hasText: label }).first().click();
      await expect(page.locator(".admin-content-pane .admin-skeleton")).toHaveCount(0);
      await expectNoAxeViolations(page, `/admin (${label})`, scenario);
      await openNavigation();
    }
  });
}
