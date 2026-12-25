import { expect, test } from "@playwright/test";

test("language menu changes the document language on /admin", async ({ page }) => {
  await page.addInitScript(() => {
    // Seed only the first load, so the locale the menu stores survives its reload.
    if (!sessionStorage.getItem("seeded")) {
      sessionStorage.setItem("seeded", "1");
      localStorage.setItem("PARAGLIDE_LOCALE", "en");
    }
  });
  await page.goto("/admin");
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.locator("section#admin.admin-authenticated")).toBeVisible();

  await page.getByRole("button", { name: /^EN: / }).click();
  await page.getByRole("menuitem", { name: /Français/ }).click();

  await expect(page.locator("html")).toHaveAttribute("lang", "fr");
  await expect(page.locator("section#admin.admin-authenticated")).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("lang", "fr");
});
