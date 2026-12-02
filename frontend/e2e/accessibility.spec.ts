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

/** Press kit downloads and their introduction (#1806), seeded the way the mock API reads them. */
const PRESS_KIT_SEED = JSON.stringify([
  {
    id: "press-axe-1",
    title: "Champagnefestival logo",
    description: "Het logo in kleur, op een transparante achtergrond.",
    file_type: "image/png",
    file_size: 184320,
    download_url: "/api/press-kit/press-axe-1/download",
  },
  {
    id: "press-axe-2",
    title: "Persbericht",
    description: "",
    file_type: "application/pdf",
    file_size: 3 * 1024 * 1024,
    download_url: "/api/press-kit/press-axe-2/download",
  },
  {
    id: "press-axe-3",
    title: "Beeldmateriaal",
    description: "Foto's van eerdere edities in hoge resolutie.",
    file_type: "application/zip",
    file_size: 24 * 1024 * 1024,
    download_url: "/api/press-kit/press-axe-3/download",
  },
]);
const PRESS_INTRO_SEED = JSON.stringify({
  press: {
    key: "press",
    title: "Persmap",
    locale: "nl",
    html: '<p>Welkom in de <strong>persmap</strong> van het Champagnefestival. Gebruik de bestanden vrij bij je berichtgeving over het festival, of lees eerst <a href="/praktisch">de praktische informatie</a>.</p>',
    updated_at: "2026-12-01T09:00:00Z",
  },
});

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
  {
    path: "/pers",
    ready: "main#main-content #press-kit-downloads",
    allThemes: true,
    seed: { "press-kit": PRESS_KIT_SEED, "content-pages": PRESS_INTRO_SEED },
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
