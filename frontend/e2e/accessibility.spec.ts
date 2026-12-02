import { expect, test } from "@playwright/test";
import {
  AXE_THEMES,
  DEFAULT_AXE_THEME,
  expectNoAxeViolations,
  prepareScenario,
  scenariosForTheme,
  seedVisualTheme,
} from "./axe";

/**
 * Page-level axe scans of the public routes (the jest-axe unit tests cover
 * components). The authenticated routes live in accessibility.authenticated.spec.ts
 * so they run under the logged-in project. Contrast beyond what axe detects and
 * screen-reader behavior are out of scope.
 *
 * Every route is scanned in the default theme; routes marked `allThemes` are also scanned in
 * every other visual theme (see AXE_THEMES in axe.ts).
 */
/** Press mentions for the "In the news" page, seeded the way the mock API reads them (`msw:news`). */
const NEWS_SEED = JSON.stringify([
  {
    id: "news-axe-1",
    title: "Champagnefestival lokt duizenden bezoekers",
    outlet: "Het Nieuwsblad",
    published_on: "2025-03-10",
    url: "https://www.nieuwsblad.example/champagnefestival",
    excerpt: "Een weekend vol bubbels, producenten en proevers.",
    image: `/uploads/news/${"a".repeat(32)}-${"b".repeat(64)}.jpg`,
  },
  {
    id: "news-axe-2",
    title: "Kleine producenten schitteren in Bredene",
    outlet: "De Standaard",
    published_on: "2024-03-12",
    url: "https://www.standaard.example/bredene",
    excerpt: "",
    image: null,
  },
]);

const PUBLIC_ROUTES: readonly {
  path: string;
  ready: string;
  allThemes?: boolean;
  /** `msw:<key>` entries put in localStorage before load, for state the mock API reads. */
  seed?: Readonly<Record<string, string>>;
}[] = [
  { path: "/", ready: "main#main-content #welcome", allThemes: true },
  { path: "/privacy", ready: "main, h1", allThemes: true },
  {
    path: "/in-de-pers",
    ready: "main#main-content h2",
    allThemes: true,
    seed: { news: NEWS_SEED },
  },
  { path: "/me", ready: "#my-account-title" },
  { path: "/check-in", ready: "#checkin-title", allThemes: true },
];

for (const theme of AXE_THEMES) {
  for (const route of PUBLIC_ROUTES) {
    if (theme.value !== DEFAULT_AXE_THEME && !route.allThemes) continue;
    test.describe(`axe: ${route.path} [${theme.value}]`, () => {
      for (const scenario of scenariosForTheme(theme)) {
        test(scenario.name, async ({ page }) => {
          await prepareScenario(page, scenario);
          await seedVisualTheme(page, theme.value);
          if (route.seed) {
            await page.addInitScript((entries) => {
              for (const [key, value] of Object.entries(entries))
                window.localStorage.setItem(`msw:${key}`, value);
            }, route.seed);
          }
          await page.goto(route.path);
          await expect(page.locator("html")).toHaveAttribute("data-visual-theme", theme.value);
          await expect(page.locator(route.ready).first()).toBeVisible();
          await page.waitForLoadState("networkidle");
          await expectNoAxeViolations(page, route.path, scenario, theme.value);
        });
      }
    });
  }
}
