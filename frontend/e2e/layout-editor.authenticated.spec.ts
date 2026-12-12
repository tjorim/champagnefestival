import { test, expect } from "@playwright/test";
import en from "../messages/en.json" with { type: "json" };

for (const [width, height, zoom] of [
  // One corner per width and zoom (narrowest and widest effective viewports included):
  // 1280/1366/1440 share one layout, so the full width × zoom grid repeats the same checks.
  [1280, 800, 1.5],
  [1366, 768, 1.25],
  [1440, 900, 1],
  [853, 512, 1],
  [390, 844, 1],
] as const) {
  test(`floor-plan inspector ${width}x${height} at native zoom ${zoom}`, async ({ baseURL }) => {
    const { chromium } = await import("@playwright/test");
    const { mkdtemp, mkdir, writeFile, readFile, rm } = await import("node:fs/promises");
    const { tmpdir } = await import("node:os");
    const { join } = await import("node:path");
    const profile = await mkdtemp(join(tmpdir(), "plan-zoom-"));
    const extension = join(profile, "extension");
    await mkdir(extension);
    await writeFile(
      join(extension, "manifest.json"),
      JSON.stringify({
        manifest_version: 3,
        name: "Plan zoom test",
        version: "1.0",
        permissions: ["tabs"],
        background: { service_worker: "background.js" },
      }),
    );
    await writeFile(
      join(extension, "background.js"),
      "chrome.runtime.onInstalled.addListener(() => {});",
    );
    const state = JSON.parse(await readFile("e2e/.auth/admin.json", "utf8"));
    const context = await chromium.launchPersistentContext(profile, {
      baseURL,
      channel: "chromium",
      headless: true,
      viewport: { width, height },
      args: [`--disable-extensions-except=${extension}`, `--load-extension=${extension}`],
    });
    try {
      await context.addInitScript((origins) => {
        for (const origin of origins)
          if (origin.origin === location.origin)
            for (const entry of origin.localStorage) localStorage.setItem(entry.name, entry.value);
      }, state.origins);
      const worker = context.serviceWorkers()[0] ?? (await context.waitForEvent("serviceworker"));
      const page = await context.newPage();
      await page.setViewportSize({ width, height });
      await page.addInitScript(() => {
        localStorage.setItem("PARAGLIDE_LOCALE", "en");
        const original = window.fetch.bind(window);
        window.fetch = async (input, init) => {
          const request = new Request(input, init);
          const path = new URL(request.url, location.origin).pathname;
          if (request.method === "GET" && path === "/api/areas")
            return Response.json([
              {
                id: "prep-area",
                layout_id: "layout-01",
                label: "Preparation area",
                icon: "bi-shop",
                organization_id: null,
                x: 5,
                y: 5,
                rotation: 0,
                width_m: 2,
                length_m: 2,
              },
            ]);
          if (request.method === "GET" && path === "/api/rooms")
            return Response.json([
              {
                id: "room-01",
                venue_id: "venue-01",
                name: "Preparation hall",
                width_m: 20,
                length_m: 15,
                color: "#4a90d9",
                archived_at: null,
              },
            ]);
          if (request.method === "GET" && path === "/api/tables")
            return Response.json(
              Array.from({ length: 24 }, (_, i) => ({
                id: `dense-${i}`,
                name: `Table ${i + 1}`,
                capacity: 20,
                x: (i % 6) * 16,
                y: Math.floor(i / 6) * 23,
                rotation: 0,
                table_type_id: "tt-01",
                layout_id: "layout-01",
                registration_ids: [],
              })),
            );
          if (request.method === "GET" && path === "/api/registrations")
            return Response.json({
              total: 15,
              limit: 100,
              page: 1,
              items: Array.from({ length: 15 }, (_, i) => ({
                id: `booking-${i}`,
                person_id: `person-${i}`,
                person: {
                  id: `person-${i}`,
                  name: `Guest ${i} with a long booking name`,
                  email: "guest@example.com",
                  phone: "",
                  preferred_language: null,
                },
                event_id: "event-01",
                // The API always embeds the event; a registration without one is not a valid response.
                event: {
                  id: "event-01",
                  edition_id: "edition-1",
                  title: "Friday",
                  description: "",
                  title_nl: null,
                  title_fr: null,
                  title_en: null,
                  description_nl: null,
                  description_fr: null,
                  description_en: null,
                  date: "2026-03-06",
                  start_time: "18:00",
                  end_time: null,
                  category: "festival",
                  volunteers_only: false,
                  members_only: false,
                  registration_required: true,
                  registrations_open_from: null,
                  registrations_close_at: null,
                  published: true,
                  edition: null,
                  order_questions: [],
                  products: [],
                  created_at: "2026-01-01T00:00:00Z",
                  updated_at: "2026-01-01T00:00:00Z",
                },
                guest_count: 1,
                status: "confirmed",
                payment_status: "paid",
                order_items: [],
                order_answers: [],
                booked_table_quantity: 0,
                allocations: [{ table_id: "dense-23", guest_count: 1, exclusive: false }],
                notes: "",
                table_id: "dense-23",
                amount_due: null,
                amount_paid: "0.00",
                refund_due: null,
                checked_in: false,
                checked_in_at: null,
                strap_issued: false,
                created_at: "2026-01-01T00:00:00Z",
                updated_at: "2026-01-01T00:00:00Z",
              })),
            });
          return original(input, init);
        };
      });
      await page.goto("/admin");
      // Scroll at once: an animated scroll still running would make every position check a race.
      await page.addStyleTag({ content: "html { scroll-behavior: auto !important; }" });
      await worker.evaluate(
        `new Promise(resolve => chrome.tabs.query({}, tabs => chrome.tabs.setZoom(tabs.find(tab => tab.url?.includes('/admin')).id, ${zoom}, resolve)))`,
      );

      await page.getByRole("link", { name: en.admin_floor_plans_tab, exact: true }).click();
      const inspector = page.getByRole("complementary", { name: en.admin_layout_inspector });
      await expect(inspector.getByText(en.admin_layout_select_object)).toBeVisible();
      const search = inspector.getByRole("searchbox");
      await search.fill("Table 24");
      const result = inspector.getByRole("button", { name: "Table 24", exact: true });
      const map = page.getByRole("region", { name: "Preparation hall", exact: true });
      const located = map.locator('[data-plan-table="dense-23"]');
      // The locator just inside the window and the plan above it: picking a table must not
      // scroll on to the inspector and take the table out of view.
      await result.evaluate((node) => node.scrollIntoView({ block: "end" }));
      await result.focus();
      await page.keyboard.press("Enter");
      await expect(result).toHaveAttribute("aria-pressed", "true");
      await expect(inspector.getByRole("textbox", { name: en.admin_table_name })).toBeVisible();
      await expect(located).toBeInViewport();
      // Scrolled past the plan, picking it again must bring the table back.
      await result.evaluate((node) => node.scrollIntoView({ block: "start" }));
      if (width / zoom < 1200 || height / zoom < 600) await expect(located).not.toBeInViewport();
      await page.keyboard.press("Enter");
      await expect(located).toBeInViewport();
      await search.fill("no match");
      await expect(inspector.getByRole("textbox", { name: en.admin_table_name })).toBeVisible();
      await page.screenshot({ path: test.info().outputPath("selected-table.png") });
      const lastBooking = inspector.getByText("Guest 14 with a long booking name", { exact: true });
      await lastBooking.scrollIntoViewIfNeeded();
      await expect(lastBooking).toBeVisible();
      const mapBox = await map.boundingBox();
      const inspectorBox = await inspector.boundingBox();
      if (width / zoom >= 1200 && height / zoom >= 600) {
        expect(inspectorBox!.x).toBeGreaterThan(mapBox!.x + mapBox!.width - 1);
        expect(mapBox!.y).toBeGreaterThanOrEqual(0);
      } else {
        // Below the two-column breakpoint the inspector stacks under the map.
        expect(inspectorBox!.y).toBeGreaterThanOrEqual(mapBox!.y + mapBox!.height - 1);
      }
      // A new canvas selection must reveal the inspector header after a long allocation list.
      const firstTable = map.locator('[data-plan-table="dense-0"]');
      await firstTable.scrollIntoViewIfNeeded();
      await firstTable.focus();
      await page.keyboard.press("Enter");
      await expect(inspector.getByRole("textbox", { name: en.admin_table_name })).toHaveValue(
        "Table 1",
      );
      expect(await inspector.evaluate((node) => node.scrollTop)).toBe(0);
      await page.getByRole("button", { name: en.admin_layout_areas, exact: true }).click();
      const area = map.getByRole("button", { name: /Preparation area/ });
      await area.focus();
      await page.keyboard.press("Enter");
      await expect(inspector.locator('input[value="Preparation area"]')).toBeVisible();
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
      ).toBe(true);
    } finally {
      await context.close();
      await rm(profile, { recursive: true, force: true });
    }
  });
}
