import { jsonResponse } from "@/mocks/response";
import { render } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { http, HttpResponse } from "msw/http";

import EventStructuredData from "@/features/site/JsonLd";
import { server } from "@/mocks/server";
import { createTestQueryClientWrapper } from "../../utils/queryClient";

vi.mock("@/paraglide/messages", () => ({
  m: {
    festival_name: () => "Champagnefestival",
    welcome_subtitle: () => "A celebration of fine champagne and community",
  },
}));

vi.mock("@/paraglide/runtime", () => ({
  getLocale: vi.fn().mockReturnValue("en"),
}));

const apiEdition: import("@/api-types").EditionPublicOut = {
  edition_type: "festival",
  vendors: [],
  co_organizer: null,
  flyer_image: null,
  hero_image: null,
  share_image: null,
  is_current: false,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
  id: "2026-march",
  year: 2026,
  month: "march",
  dates: ["2026-03-13", "2026-03-14", "2026-03-15"],
  venue: {
    id: "",
    archived_at: "2025-01-01T00:00:00Z",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    name: "Staf Versluys",
    address: "Kapelstraat 76",
    city: "Bredene",
    postal_code: "8450",
    country: "België",
    lat: 51.25,
    lng: 2.97,
  },
  events: [],
  producers: [],
  sponsors: [],
};

function getStructuredData(container: HTMLElement) {
  const script = container.querySelector('script[type="application/ld+json"]');
  return script ? JSON.parse(script.innerHTML) : null;
}

describe("EventStructuredData", () => {
  it("renders nothing when there's no active edition", async () => {
    const handled = vi.fn();
    server.use(
      http.get("/api/editions/active", () => {
        handled();
        return HttpResponse.json(
          /* Fixture exception: error response; intentionally outside the success schema. */ null,
          { status: 404 },
        );
      }),
    );

    const wrapper = createTestQueryClientWrapper();
    const { container } = render(<EventStructuredData />, { wrapper });

    // Wait for the (failed) request to settle, and confirm no structured data was rendered.
    await vi.waitFor(() => {
      expect(handled).toHaveBeenCalled();
      expect(container.querySelector('script[type="application/ld+json"]')).toBeNull();
    });
  });

  it("renders the active edition as schema.org Event data", async () => {
    server.use(
      http.get("/api/editions/active", () =>
        jsonResponse<import("@/api-types").EditionPublicOut>(apiEdition),
      ),
    );

    const wrapper = createTestQueryClientWrapper();
    const { container } = render(<EventStructuredData />, { wrapper });

    await vi.waitFor(() => {
      expect(container.querySelector('script[type="application/ld+json"]')).not.toBeNull();
    });

    const data = getStructuredData(container);
    expect(data["@type"]).toBe("Event");
    expect(data.name).toBe("Champagnefestival 2026");
    expect(data.startDate).toMatch(/^2026-03-13T/);
    expect(data.endDate).toMatch(/^2026-03-15T/);
    expect(data.location.name).toBe("Staf Versluys");
    expect(data.location.address.streetAddress).toBe("Kapelstraat 76");
    expect(data.location.geo.latitude).toBe(51.25);
    expect(data.location.geo.longitude).toBe(2.97);
  });

  it("points the image at the edition's sharing image, then its hero, and ignores unmanaged paths", async () => {
    const share = `/uploads/editions/${"a".repeat(32)}-${"b".repeat(64)}.jpg`;
    const hero = `/uploads/editions/${"c".repeat(32)}-${"d".repeat(64)}.jpg`;
    const render_ = async (extra: Record<string, unknown>) => {
      server.use(
        http.get("/api/editions/active", () =>
          jsonResponse<import("@/api-types").EditionPublicOut>({ ...apiEdition, ...extra }),
        ),
      );
      const { container, unmount } = render(<EventStructuredData />, {
        wrapper: createTestQueryClientWrapper(),
      });
      await vi.waitFor(() => {
        expect(container.querySelector('script[type="application/ld+json"]')).not.toBeNull();
      });
      const image = getStructuredData(container).image as string[];
      unmount();
      return image;
    };

    expect((await render_({ share_image: share, hero_image: hero }))[0]).toMatch(
      new RegExp(`${share}$`),
    );
    expect((await render_({ hero_image: hero }))[0]).toMatch(new RegExp(`${hero}$`));
    expect((await render_({ share_image: "/etc/passwd" }))[0]).toMatch(/\/images\/og-image\.jpg$/);
    expect((await render_({}))[0]).toMatch(/\/images\/og-image\.jpg$/);
  });
});
