import { expect, test } from "@playwright/test";

for (const path of ["/admin", "/me", "/check-in", "/venue-plan"] as const) {
  test(`signed-out ${path} declares the chosen language`, async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem("PARAGLIDE_LOCALE", "fr"));
    await page.goto(path);
    await expect(page.locator("html")).toHaveAttribute("lang", "fr");
  });
}
