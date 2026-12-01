import { test, expect } from "@playwright/test";

test.describe("Public landing page", () => {
  test.beforeEach(async ({ page }) => {
    await page.goto("/");
    // Wait for the app to hydrate past the initial loading state
    await page.waitForLoadState("networkidle");
  });

  test("welcome section is visible", async ({ page }) => {
    const welcome = page.locator("main#main-content #welcome");
    await expect(welcome).toBeVisible();
    await expect(welcome.getByRole("heading", { level: 1 })).toBeVisible();
  });

  test("header is rendered", async ({ page }) => {
    await expect(page.locator("header, nav.navbar")).toBeVisible();
  });

  test("navigation links are present", async ({ page }) => {
    // Navigation links are anchors in the header
    const nav = page.locator("header, nav.navbar");
    await expect(nav.locator("a")).not.toHaveCount(0);
  });

  test("schedule section is reachable via navigation", async ({ page }) => {
    const scheduleLink = page.locator('a[href="#schedule"]').first();
    await expect(scheduleLink).toBeVisible();
    await scheduleLink.click();
    await expect(page.locator("#schedule")).toBeInViewport();
  });

  test("contact section is reachable via navigation", async ({ page }) => {
    const contactLink = page.locator('a[href="#contact"]').first();
    await expect(contactLink).toBeVisible();
    await contactLink.click();
    await expect(page.locator("#contact")).toBeInViewport();
  });

  test("faq section exists on page", async ({ page }) => {
    await expect(page.locator("#faq")).toBeVisible();
  });

  test("footer is rendered", async ({ page }) => {
    await expect(page.locator("footer")).toBeVisible();
  });
});

test.describe("Language links", () => {
  test("locale paths select the language and switching preserves the hash", async ({ page }) => {
    await page.goto("/fr#faq");
    await expect(page.locator("html")).toHaveAttribute("lang", "fr");
    await expect(page.getByRole("heading", { level: 1 })).toContainText("Bienvenue");

    await page.locator(".site-lang-toggle").click();
    await page.getByRole("menuitem", { name: /English/ }).click();

    await expect(page).toHaveURL(/\/en#faq$/);
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    await expect(page.getByRole("heading", { level: 1 })).toContainText("Welcome");

    await page.locator(".site-lang-toggle").click();
    await page.getByRole("menuitem", { name: /Nederlands/ }).click();
    await expect(page).toHaveURL(/\/#faq$/);
    await expect(page.locator("html")).toHaveAttribute("lang", "nl");
  });
});

test("privacy locale switching keeps the document and hash", async ({ page }) => {
  await page.goto("/fr/privacy#privacy-policy");
  await expect(page.locator("#privacy-policy")).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("lang", "fr");
  await page.locator(".site-lang-toggle").click();
  await page.getByRole("menuitem", { name: /English/ }).click();
  await expect(page).toHaveURL(/\/en\/privacy#privacy-policy$/);
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.locator("#privacy-policy")).toBeVisible();
});

test.describe("Navigation from an inner page", () => {
  // An unprefixed path takes the browser's language, so pin Dutch for the unprefixed case.
  test.use({ locale: "nl-BE" });

  const inner = [
    { path: "/privacy", landing: "/", lang: "nl" },
    { path: "/en/privacy", landing: "/en", lang: "en" },
    { path: "/fr/privacy", landing: "/fr", lang: "fr" },
  ];

  for (const { path, landing, lang } of inner) {
    test(`header and footer sections lead back to the landing page from ${path}`, async ({
      page,
    }) => {
      await page.goto(path);
      await expect(page.locator("html")).toHaveAttribute("lang", lang);
      await expect(page.locator(".site-nav").locator('a[href$="#faq"]')).toHaveAttribute(
        "href",
        `${landing}#faq`,
      );

      await page.locator("footer nav").locator('a[href$="#faq"]').click();
      await expect(page).toHaveURL(new RegExp(`${landing === "/" ? "/" : landing}#faq$`));
      await expect(page.locator("main#main-content #welcome")).toBeVisible();
      await expect(page.locator("#faq")).toBeInViewport();
    });

    test(`marks the privacy policy as the current page on ${path}`, async ({ page }) => {
      await page.goto(path);
      await expect(page.locator('footer a[aria-current="page"]')).toHaveAttribute("href", path);
      await expect(page.locator('.site-nav a[aria-current="page"]')).toHaveCount(0);
    });
  }

  test("the landing page marks no page as current", async ({ page }) => {
    await page.goto("/");
    await expect(page.locator("footer")).toBeVisible();
    await expect(page.locator('[aria-current="page"]')).toHaveCount(0);
  });

  test("the mobile menu leads back to a section of the landing page", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/en/privacy");

    await page.locator(".site-menu-button").click();
    const menu = page.getByRole("dialog");
    await menu.getByRole("link", { name: "FAQ" }).click();
    await expect(page).toHaveURL(/\/en#faq$/);
    await expect(page.locator("#faq")).toBeInViewport();
  });
});
