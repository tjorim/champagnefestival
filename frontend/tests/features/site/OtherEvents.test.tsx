import { jsonResponse } from "@/mocks/response";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { HttpResponse, http } from "msw/http";
import { describe, expect, it } from "vitest";
import OtherEvents from "@/features/site/OtherEvents";
import { server } from "@/mocks/server";

const BASE_EVENT = {
  order_questions: [],
  products: [],
  edition_id: "edition-bourse",
  description: "Meet collectors from across Belgium.",
  date: "2027-11-21",
  start_time: "10:00",
  end_time: "16:00",
  category: "community",
  registration_required: false,
  registrations_open_from: null,
  published: true,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

function renderOtherEvents(): void {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={queryClient}>
      <OtherEvents />
    </QueryClientProvider>,
  );
}

describe("OtherEvents", () => {
  it("renders validated off-festival editions and ignores unexpected festival results", async () => {
    server.use(
      http.get("/api/editions/upcoming", ({ request }) => {
        const edition_type = new URL(request.url).searchParams.get("edition_type");
        if (edition_type !== "bourse")
          return jsonResponse<import("@/api-types").EditionPublicOut[]>([]);

        return jsonResponse<import("@/api-types").EditionPublicOut[]>([
          {
            year: 0,
            month: "march",
            dates: [],
            producers: [],
            sponsors: [],
            vendors: [],
            co_organizer: null,
            flyer_image: null,
            hero_image: null,
            share_image: null,
            is_current: false,
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
            id: "edition-festival",
            edition_type: "festival",
            venue: {
              id: "",
              address: "",
              city: "",
              postal_code: "",
              country: "",
              lat: 0,
              lng: 0,
              archived_at: "2025-01-01T00:00:00Z",
              created_at: "2026-01-01T00:00:00Z",
              updated_at: "2026-01-01T00:00:00Z",
              name: "Festival Hall",
            },
            events: [
              {
                title_nl: null,
                title_fr: null,
                title_en: null,
                description_nl: null,
                description_fr: null,
                description_en: null,
                volunteers_only: false,
                members_only: false,
                registrations_close_at: null,
                ...BASE_EVENT,
                id: "event-festival",
                edition_id: "edition-festival",
                title: "Festival should be ignored",
              },
            ],
          },
          {
            year: 0,
            month: "march",
            dates: [],
            producers: [],
            sponsors: [],
            vendors: [],
            co_organizer: null,
            flyer_image: null,
            hero_image: null,
            share_image: null,
            is_current: false,
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
            id: "edition-bourse",
            edition_type: "bourse",
            venue: {
              id: "",
              address: "",
              city: "",
              postal_code: "",
              country: "",
              lat: 0,
              lng: 0,
              archived_at: "2025-01-01T00:00:00Z",
              created_at: "2026-01-01T00:00:00Z",
              updated_at: "2026-01-01T00:00:00Z",
              name: "Staf Versluys",
            },
            events: [
              {
                title_nl: null,
                title_fr: null,
                title_en: null,
                description_nl: null,
                description_fr: null,
                description_en: null,
                volunteers_only: false,
                members_only: false,
                registrations_close_at: null,
                ...BASE_EVENT,
                id: "event-bourse",
                title: "Bourse tasting",
              },
            ],
          },
        ]);
      }),
    );

    renderOtherEvents();

    expect(await screen.findByRole("heading", { name: "Bourse" })).toBeInTheDocument();
    expect(screen.getByText("Meet collectors from across Belgium.")).toBeInTheDocument();
    expect(screen.queryByText("Festival should be ignored")).not.toBeInTheDocument();
  });

  it("orders merged edition types chronologically", async () => {
    server.use(
      http.get("/api/editions/upcoming", ({ request }) => {
        const edition_type = new URL(request.url).searchParams.get("edition_type");
        const isBourse = edition_type === "bourse";
        return jsonResponse<import("@/api-types").EditionPublicOut[]>([
          {
            year: 0,
            month: "march",
            dates: [],
            producers: [],
            sponsors: [],
            vendors: [],
            co_organizer: null,
            flyer_image: null,
            hero_image: null,
            share_image: null,
            is_current: false,
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
            id: isBourse ? "edition-bourse" : "edition-capsule",
            edition_type: isBourse ? "bourse" : "capsule_exchange",
            venue: {
              id: "",
              address: "",
              city: "",
              postal_code: "",
              country: "",
              lat: 0,
              lng: 0,
              archived_at: "2025-01-01T00:00:00Z",
              created_at: "2026-01-01T00:00:00Z",
              updated_at: "2026-01-01T00:00:00Z",
              name: "Staf Versluys",
            },
            events: [
              {
                title_nl: null,
                title_fr: null,
                title_en: null,
                description_nl: null,
                description_fr: null,
                description_en: null,
                volunteers_only: false,
                members_only: false,
                registrations_close_at: null,
                ...BASE_EVENT,
                id: isBourse ? "event-bourse" : "event-capsule",
                edition_id: isBourse ? "edition-bourse" : "edition-capsule",
                title: isBourse ? "Later bourse" : "Earlier capsule exchange",
                date: isBourse ? "2027-11-21" : "2027-10-01",
              },
            ],
          },
        ]);
      }),
    );

    renderOtherEvents();

    const headings = await screen.findAllByRole("heading", { level: 3 });
    expect(headings.map((heading) => heading.textContent)).toEqual(["Capsule Exchange", "Bourse"]);
  });

  it("renders every published event for an edition, ordered by date and start time", async () => {
    server.use(
      http.get("/api/editions/upcoming", ({ request }) => {
        const edition_type = new URL(request.url).searchParams.get("edition_type");
        if (edition_type !== "bourse")
          return jsonResponse<import("@/api-types").EditionPublicOut[]>([]);

        return jsonResponse<import("@/api-types").EditionPublicOut[]>([
          {
            year: 0,
            month: "march",
            dates: [],
            producers: [],
            sponsors: [],
            vendors: [],
            co_organizer: null,
            flyer_image: null,
            hero_image: null,
            share_image: null,
            is_current: false,
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
            id: "edition-bourse",
            edition_type: "bourse",
            venue: {
              id: "",
              address: "",
              city: "",
              postal_code: "",
              country: "",
              lat: 0,
              lng: 0,
              archived_at: "2025-01-01T00:00:00Z",
              created_at: "2026-01-01T00:00:00Z",
              updated_at: "2026-01-01T00:00:00Z",
              name: "Staf Versluys",
            },
            events: [
              {
                title_nl: null,
                title_fr: null,
                title_en: null,
                description_nl: null,
                description_fr: null,
                description_en: null,
                volunteers_only: false,
                members_only: false,
                registrations_close_at: null,
                ...BASE_EVENT,
                id: "event-auction",
                title: "Bourse Auction",
                start_time: "15:00",
              },
              {
                title_nl: null,
                title_fr: null,
                title_en: null,
                description_nl: null,
                description_fr: null,
                description_en: null,
                volunteers_only: false,
                members_only: false,
                registrations_close_at: null,
                ...BASE_EVENT,
                id: "event-opening",
                title: "Bourse Opening",
                start_time: "10:00",
              },
            ],
          },
        ]);
      }),
    );

    renderOtherEvents();

    const titles = await screen.findAllByText(/^Bourse (Opening|Auction)$/);
    expect(titles.map((title) => title.textContent)).toEqual(["Bourse Opening", "Bourse Auction"]);
  });

  it("omits inactive events from the public list", async () => {
    server.use(
      http.get("/api/editions/upcoming", ({ request }) => {
        const edition_type = new URL(request.url).searchParams.get("edition_type");
        if (edition_type !== "bourse")
          return jsonResponse<import("@/api-types").EditionPublicOut[]>([]);

        return jsonResponse<import("@/api-types").EditionPublicOut[]>([
          {
            year: 0,
            month: "march",
            dates: [],
            producers: [],
            sponsors: [],
            vendors: [],
            co_organizer: null,
            flyer_image: null,
            hero_image: null,
            share_image: null,
            is_current: false,
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
            id: "edition-bourse",
            edition_type: "bourse",
            venue: {
              id: "",
              address: "",
              city: "",
              postal_code: "",
              country: "",
              lat: 0,
              lng: 0,
              archived_at: "2025-01-01T00:00:00Z",
              created_at: "2026-01-01T00:00:00Z",
              updated_at: "2026-01-01T00:00:00Z",
              name: "Staf Versluys",
            },
            events: [
              {
                title_nl: null,
                title_fr: null,
                title_en: null,
                description_nl: null,
                description_fr: null,
                description_en: null,
                volunteers_only: false,
                members_only: false,
                registrations_close_at: null,
                ...BASE_EVENT,
                id: "event-opening",
                title: "Bourse Opening",
                published: true,
              },
              {
                title_nl: null,
                title_fr: null,
                title_en: null,
                description_nl: null,
                description_fr: null,
                description_en: null,
                volunteers_only: false,
                members_only: false,
                registrations_close_at: null,
                ...BASE_EVENT,
                id: "event-draft",
                title: "Draft Tasting",
                published: false,
              },
            ],
          },
        ]);
      }),
    );

    renderOtherEvents();

    expect(await screen.findByText("Bourse Opening")).toBeInTheDocument();
    expect(screen.queryByText("Draft Tasting")).not.toBeInTheDocument();
  });

  it("shows an error for malformed successful API responses", async () => {
    server.use(
      http.get("/api/editions/upcoming", () =>
        HttpResponse.json(
          /* Deliberately malformed response: exercises runtime rejection. */ {
            edition_type: "bourse",
            events: "not-an-array",
          },
        ),
      ),
    );

    renderOtherEvents();

    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });

  it("rejects events that do not belong to their containing edition", async () => {
    server.use(
      http.get("/api/editions/upcoming", () =>
        jsonResponse<import("@/api-types").EditionPublicOut[]>([
          {
            year: 0,
            month: "march",
            dates: [],
            producers: [],
            sponsors: [],
            vendors: [],
            co_organizer: null,
            flyer_image: null,
            hero_image: null,
            share_image: null,
            is_current: false,
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
            id: "edition-bourse",
            edition_type: "bourse",
            venue: {
              id: "",
              address: "",
              city: "",
              postal_code: "",
              country: "",
              lat: 0,
              lng: 0,
              archived_at: "2025-01-01T00:00:00Z",
              created_at: "2026-01-01T00:00:00Z",
              updated_at: "2026-01-01T00:00:00Z",
              name: "Staf Versluys",
            },
            events: [
              {
                title_nl: null,
                title_fr: null,
                title_en: null,
                description_nl: null,
                description_fr: null,
                description_en: null,
                volunteers_only: false,
                members_only: false,
                registrations_close_at: null,
                ...BASE_EVENT,
                id: "event-other-edition",
                edition_id: "edition-other",
                title: "Mismatched event",
              },
            ],
          },
        ]),
      ),
    );

    renderOtherEvents();

    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });

  it("rejects editions without an events array", async () => {
    server.use(
      http.get("/api/editions/upcoming", () =>
        HttpResponse.json(
          /* Fixture exception: deliberately missing events tests malformed-response rejection. */ [
            {
              id: "edition-bourse",
              edition_type: "bourse",
              venue: { name: "Staf Versluys" },
            },
          ],
        ),
      ),
    );

    renderOtherEvents();

    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });

  it("rejects editions without a valid venue", async () => {
    server.use(
      http.get("/api/editions/upcoming", () =>
        HttpResponse.json(
          /* Deliberately malformed response: exercises runtime rejection. */ [
            {
              id: "edition-bourse",
              edition_type: "bourse",
              venue: null,
              events: [{ ...BASE_EVENT, id: "event-bourse", title: "Bourse tasting" }],
            },
          ],
        ),
      ),
    );

    renderOtherEvents();

    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });

  it("rejects malformed optional event fields", async () => {
    server.use(
      http.get("/api/editions/upcoming", () =>
        HttpResponse.json(
          /* Deliberately malformed response: exercises runtime rejection. */ [
            {
              id: "edition-bourse",
              edition_type: "bourse",
              venue: { name: "Staf Versluys" },
              events: [
                {
                  ...BASE_EVENT,
                  id: "event-bourse",
                  title: "Bourse tasting",
                  registrations_open_from: 123,
                },
              ],
            },
          ],
        ),
      ),
    );

    renderOtherEvents();

    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });

  it("redirects the legacy #community-events anchor to the renamed section", async () => {
    // The section moved from #community-events to #other-events; bookmarks and
    // already-shared links must still land on it.
    window.location.hash = "#community-events";
    renderOtherEvents();

    await waitFor(() => {
      expect(window.location.hash).toBe("#other-events");
    });
    expect(document.getElementById("other-events")).toBeInTheDocument();
  });

  it("leaves an unrelated hash alone", async () => {
    window.location.hash = "#schedule";
    renderOtherEvents();

    await waitFor(() => {
      expect(document.getElementById("other-events")).toBeInTheDocument();
    });
    expect(window.location.hash).toBe("#schedule");
  });

  it("offers an in-app table reservation for a bourse", async () => {
    // Bookings run through the app; there is no partner inbox to fall back to.
    server.use(
      http.get("/api/editions/upcoming", ({ request }) => {
        const edition_type = new URL(request.url).searchParams.get("edition_type");
        if (edition_type !== "bourse")
          return jsonResponse<import("@/api-types").EditionPublicOut[]>([]);
        return jsonResponse<import("@/api-types").EditionPublicOut[]>([
          {
            year: 0,
            month: "march",
            dates: [],
            producers: [],
            sponsors: [],
            vendors: [],
            co_organizer: null,
            flyer_image: null,
            hero_image: null,
            share_image: null,
            is_current: false,
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
            id: "edition-bourse",
            edition_type: "bourse",
            venue: {
              id: "",
              address: "",
              city: "",
              postal_code: "",
              country: "",
              lat: 0,
              lng: 0,
              archived_at: "2025-01-01T00:00:00Z",
              created_at: "2026-01-01T00:00:00Z",
              updated_at: "2026-01-01T00:00:00Z",
              name: "Staf Versluys",
            },
            events: [
              {
                title_nl: null,
                title_fr: null,
                title_en: null,
                description_nl: null,
                description_fr: null,
                description_en: null,
                volunteers_only: false,
                members_only: false,
                registrations_close_at: null,
                ...BASE_EVENT,
                id: "event-bourse",
                title: "Bourse De la Comtesse",
                registration_required: true,
              },
            ],
          },
        ]);
      }),
    );

    renderOtherEvents();

    expect(await screen.findByRole("button", { name: /Reserve a table/ })).toBeInTheDocument();
    // No mailto anywhere on the card — reserving is the only route.
    expect(document.querySelector('a[href^="mailto:"]')).toBeNull();
  });

  it("hides the reservation button for a walk-in event with nothing to order", async () => {
    server.use(
      http.get("/api/editions/upcoming", ({ request }) => {
        const edition_type = new URL(request.url).searchParams.get("edition_type");
        if (edition_type !== "bourse")
          return jsonResponse<import("@/api-types").EditionPublicOut[]>([]);
        return jsonResponse<import("@/api-types").EditionPublicOut[]>([
          {
            year: 0,
            month: "march",
            dates: [],
            producers: [],
            sponsors: [],
            vendors: [],
            co_organizer: null,
            flyer_image: null,
            hero_image: null,
            share_image: null,
            is_current: false,
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
            id: "edition-bourse",
            edition_type: "bourse",
            venue: {
              id: "",
              address: "",
              city: "",
              postal_code: "",
              country: "",
              lat: 0,
              lng: 0,
              archived_at: "2025-01-01T00:00:00Z",
              created_at: "2026-01-01T00:00:00Z",
              updated_at: "2026-01-01T00:00:00Z",
              name: "Staf Versluys",
            },
            events: [
              {
                title_nl: null,
                title_fr: null,
                title_en: null,
                description_nl: null,
                description_fr: null,
                description_en: null,
                volunteers_only: false,
                members_only: false,
                registrations_close_at: null,
                ...BASE_EVENT,
                id: "event-bourse",
                title: "Free walk-in tasting",
              },
            ],
          },
        ]);
      }),
    );

    renderOtherEvents();

    expect(await screen.findByText("Free walk-in tasting")).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("offers an optional VIP-package reservation for a walk-in event with products", async () => {
    // Not every event requires registration, but some still sell a VIP package —
    // registration is optional there, offered rather than mandatory.
    server.use(
      http.get("/api/editions/upcoming", ({ request }) => {
        const edition_type = new URL(request.url).searchParams.get("edition_type");
        if (edition_type !== "bourse")
          return jsonResponse<import("@/api-types").EditionPublicOut[]>([]);
        return jsonResponse<import("@/api-types").EditionPublicOut[]>([
          {
            year: 0,
            month: "march",
            dates: [],
            producers: [],
            sponsors: [],
            vendors: [],
            co_organizer: null,
            flyer_image: null,
            hero_image: null,
            share_image: null,
            is_current: false,
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
            id: "edition-bourse",
            edition_type: "bourse",
            venue: {
              id: "",
              address: "",
              city: "",
              postal_code: "",
              country: "",
              lat: 0,
              lng: 0,
              archived_at: "2025-01-01T00:00:00Z",
              created_at: "2026-01-01T00:00:00Z",
              updated_at: "2026-01-01T00:00:00Z",
              name: "Staf Versluys",
            },
            events: [
              {
                title_nl: null,
                title_fr: null,
                title_en: null,
                description_nl: null,
                description_fr: null,
                description_en: null,
                volunteers_only: false,
                members_only: false,
                registrations_close_at: null,
                ...BASE_EVENT,
                id: "event-bourse",
                title: "Free walk-in tasting",
                products: [
                  {
                    description: "",
                    name_nl: null,
                    name_fr: null,
                    name_en: null,
                    description_nl: null,
                    description_fr: null,
                    description_en: null,
                    unit: "item",
                    required: false,
                    purchasable: false,
                    available_quantity: null,
                    sold_out: false,
                    inclusions: [],
                    id: "product-1",
                    name: "VIP Package",
                    price: "50",
                    category: "other",
                  },
                ],
              },
            ],
          },
        ]);
      }),
    );

    renderOtherEvents();

    expect(await screen.findByRole("button", { name: /Reserve VIP package/ })).toBeInTheDocument();
  });

  it("credits the co-organizing producer, linking to them when a website is known", async () => {
    server.use(
      http.get("/api/editions/upcoming", ({ request }) => {
        const edition_type = new URL(request.url).searchParams.get("edition_type");
        if (edition_type !== "bourse")
          return jsonResponse<import("@/api-types").EditionPublicOut[]>([]);
        return jsonResponse<import("@/api-types").EditionPublicOut[]>([
          {
            year: 0,
            month: "march",
            dates: [],
            producers: [],
            sponsors: [],
            vendors: [],
            flyer_image: null,
            hero_image: null,
            share_image: null,
            is_current: false,
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
            id: "edition-bourse",
            edition_type: "bourse",
            co_organizer: {
              description_nl: null,
              description_fr: null,
              description_en: null,
              id: 0,
              image: "",
              type: "producer",
              sponsor_tier: null,
              name: "Champagne Comtesse",
              website: "https://comtesse.example",
            },
            venue: {
              id: "",
              address: "",
              city: "",
              postal_code: "",
              country: "",
              lat: 0,
              lng: 0,
              archived_at: "2025-01-01T00:00:00Z",
              created_at: "2026-01-01T00:00:00Z",
              updated_at: "2026-01-01T00:00:00Z",
              name: "Staf Versluys",
            },
            events: [
              {
                title_nl: null,
                title_fr: null,
                title_en: null,
                description_nl: null,
                description_fr: null,
                description_en: null,
                volunteers_only: false,
                members_only: false,
                registrations_close_at: null,
                ...BASE_EVENT,
                id: "event-bourse",
                title: "Bourse De la Comtesse",
              },
            ],
          },
        ]);
      }),
    );

    renderOtherEvents();

    const link = await screen.findByRole("link", { name: "Champagne Comtesse" });
    expect(link).toHaveAttribute("href", "https://comtesse.example");
    // The label and the link are separate nodes, so match on the line as a whole.
    expect(link.closest("p")?.textContent).toContain("Co-organised with");
    // Opens off-site, so it must not hand the opener over.
    expect(link).toHaveAttribute("rel", expect.stringContaining("noopener"));
  });

  it("omits the credit when an edition has no co-organizer", async () => {
    server.use(
      http.get("/api/editions/upcoming", ({ request }) => {
        const edition_type = new URL(request.url).searchParams.get("edition_type");
        if (edition_type !== "bourse")
          return jsonResponse<import("@/api-types").EditionPublicOut[]>([]);
        return jsonResponse<import("@/api-types").EditionPublicOut[]>([
          {
            year: 0,
            month: "march",
            dates: [],
            producers: [],
            sponsors: [],
            vendors: [],
            flyer_image: null,
            hero_image: null,
            share_image: null,
            is_current: false,
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
            id: "edition-bourse",
            edition_type: "bourse",
            co_organizer: null,
            venue: {
              id: "",
              address: "",
              city: "",
              postal_code: "",
              country: "",
              lat: 0,
              lng: 0,
              archived_at: "2025-01-01T00:00:00Z",
              created_at: "2026-01-01T00:00:00Z",
              updated_at: "2026-01-01T00:00:00Z",
              name: "Staf Versluys",
            },
            events: [
              {
                title_nl: null,
                title_fr: null,
                title_en: null,
                description_nl: null,
                description_fr: null,
                description_en: null,
                volunteers_only: false,
                members_only: false,
                registrations_close_at: null,
                ...BASE_EVENT,
                id: "event-bourse",
                title: "Solo bourse",
              },
            ],
          },
        ]);
      }),
    );

    renderOtherEvents();

    expect(await screen.findByText("Solo bourse")).toBeInTheDocument();
    expect(document.body.textContent).not.toContain("Co-organised with");
  });

  it("drops a co-organizer with an unsafe website instead of linking to it", async () => {
    // Rendered as an href, so anything that isn't plainly http(s) must not become
    // a link — and one bad record must not hide the edition.
    server.use(
      http.get("/api/editions/upcoming", ({ request }) => {
        const edition_type = new URL(request.url).searchParams.get("edition_type");
        if (edition_type !== "bourse")
          return jsonResponse<import("@/api-types").EditionPublicOut[]>([]);
        return jsonResponse<import("@/api-types").EditionPublicOut[]>([
          {
            year: 0,
            month: "march",
            dates: [],
            producers: [],
            sponsors: [],
            vendors: [],
            flyer_image: null,
            hero_image: null,
            share_image: null,
            is_current: false,
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
            id: "edition-bourse",
            edition_type: "bourse",
            co_organizer: {
              description_nl: null,
              description_fr: null,
              description_en: null,
              id: 0,
              image: "",
              type: "producer",
              sponsor_tier: null,
              name: "Champagne Comtesse",
              website: "javascript:alert(1)",
            },
            venue: {
              id: "",
              address: "",
              city: "",
              postal_code: "",
              country: "",
              lat: 0,
              lng: 0,
              archived_at: "2025-01-01T00:00:00Z",
              created_at: "2026-01-01T00:00:00Z",
              updated_at: "2026-01-01T00:00:00Z",
              name: "Staf Versluys",
            },
            events: [
              {
                title_nl: null,
                title_fr: null,
                title_en: null,
                description_nl: null,
                description_fr: null,
                description_en: null,
                volunteers_only: false,
                members_only: false,
                registrations_close_at: null,
                ...BASE_EVENT,
                id: "event-bourse",
                title: "Bourse De la Comtesse",
              },
            ],
          },
        ]);
      }),
    );

    renderOtherEvents();

    // Still credited, just not linked.
    expect(await screen.findByText(/Champagne Comtesse/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Champagne Comtesse" })).not.toBeInTheDocument();
    expect(screen.getByText("Bourse De la Comtesse")).toBeInTheDocument();
  });
});
