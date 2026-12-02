import { test, expect } from "@playwright/test";
import type {
  AppSettingsOut,
  ContentPagePublicOut,
  ContentPageSummaryOut,
  EditionPublicOut,
  FaqItemPublicOut,
} from "../src/api-types";
import { activeEdition, seedEvents } from "../src/mocks/data/editions";

test("one online visit makes public information available after an offline reload", async ({
  page,
  context,
}) => {
  await context.route("**/api/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    const json =
      path === "/api/settings"
        ? ({
            member_limit: null,
            member_inactivity_months: null,
            stamp_card_type_id: null,
            maintenance_mode: false,
            public_email: "offline@example.com",
            public_phone: "+32 400 00 00 00",
            facebook_url: "https://www.facebook.com/offline",
            updated_at: "2026-01-01T00:00:00Z",
          } satisfies AppSettingsOut)
        : path === "/api/editions/active"
          ? ({
              ...activeEdition!,
              events: seedEvents.filter((event) => event.edition_id === activeEdition!.id),
            } satisfies EditionPublicOut)
          : path === "/api/faq/active"
            ? ([
                {
                  id: "offline-faq",
                  question: "Offline test question",
                  answer: "Saved festival information",
                },
              ] satisfies FaqItemPublicOut[])
            : [];
    await route.fulfill({
      json: json satisfies AppSettingsOut | EditionPublicOut | FaqItemPublicOut[],
    });
  });
  await page.goto("/en");
  await page.evaluate(async () => {
    await navigator.serviceWorker.ready;
  });
  await expect
    .poll(() =>
      page.evaluate(async () =>
        (await caches.keys()).some((name) => name.startsWith("public-site-")),
      ),
    )
    .toBe(true);
  await page.evaluate(
    () =>
      new Promise<void>((resolve) => {
        if (navigator.serviceWorker.controller) resolve();
        else
          navigator.serviceWorker.addEventListener("controllerchange", () => resolve(), {
            once: true,
          });
      }),
  );
  await context.unroute("**/api/**");
  await context.setOffline(true);
  await page.reload();
  await expect(page.getByRole("status").filter({ hasText: "You're offline" })).toBeVisible();
  await expect(page.getByText("Offline test question")).toBeVisible();
  await expect(page.getByText("offline@example.com", { exact: true }).first()).toBeVisible();
  await expect(page.locator("#schedule")).toBeVisible();
  await expect(page.locator("#map")).toBeVisible();
  await expect(page.getByText(/Last updated:/)).toBeVisible();
  const sent = await page.evaluate(() => {
    const form = document.querySelector("form");
    if (!form) throw new Error("Contact form missing");
    return form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
  });
  expect(sent).toBe(false);
});

test("a saved text page opens offline and a page that is not saved says it needs a connection", async ({
  page,
  context,
}) => {
  await context.route("**/api/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/content-pages/published") {
      await route.fulfill({
        json: [{ key: "history", title: "History" }] satisfies ContentPageSummaryOut[],
      });
    } else if (path === "/api/content-pages/published/history") {
      await route.fulfill({
        json: {
          key: "history",
          title: "History",
          locale: "en",
          html: "<p>Saved for the evening.</p>",
          updated_at: "2026-12-01T09:00:00Z",
        } satisfies ContentPagePublicOut,
      });
    } else if (path === "/api/editions/active") {
      await route.fulfill({
        json: {
          ...activeEdition!,
          events: seedEvents.filter((event) => event.edition_id === activeEdition!.id),
        } satisfies EditionPublicOut,
      });
    } else if (path === "/api/settings") {
      await route.fulfill({
        json: {
          member_limit: null,
          member_inactivity_months: null,
          stamp_card_type_id: null,
          maintenance_mode: false,
          public_email: "offline@example.com",
          public_phone: "+32 400 00 00 00",
          facebook_url: "https://www.facebook.com/offline",
          updated_at: "2026-01-01T00:00:00Z",
        } satisfies AppSettingsOut,
      });
    } else {
      await route.fulfill({
        json: [] /* Fixture exception: every other public list endpoint answers empty, whatever its schema. */,
      });
    }
  });
  await page.goto("/en");
  await page.evaluate(async () => {
    await navigator.serviceWorker.ready;
  });
  await expect
    .poll(() =>
      page.evaluate(async () => {
        const names = (await caches.keys()).filter((name) => name.startsWith("public-site-"));
        const cache = names[0] ? await caches.open(names[0]) : undefined;
        const keys = (await cache?.keys()) ?? [];
        return keys.some((request) =>
          request.url.includes("/api/content-pages/published/history?locale=en"),
        );
      }),
    )
    .toBe(true);
  await page.evaluate(
    () =>
      new Promise<void>((resolve) => {
        if (navigator.serviceWorker.controller) resolve();
        else
          navigator.serviceWorker.addEventListener("controllerchange", () => resolve(), {
            once: true,
          });
      }),
  );
  await context.unroute("**/api/**");
  await context.setOffline(true);

  await page.goto("/en/history");
  await expect(page.getByRole("heading", { level: 1, name: "History" })).toBeVisible();
  await expect(page.getByText("Saved for the evening.")).toBeVisible();

  for (const path of ["/en/photos", "/en/in-the-news", "/en/press", "/en/editions"]) {
    await page.goto(path);
    await expect(
      page.getByRole("heading", { level: 1, name: "This page isn't available offline" }),
    ).toBeVisible();
    await expect(page.getByRole("link", { name: "Go to the home page" })).toBeVisible();
  }
});
