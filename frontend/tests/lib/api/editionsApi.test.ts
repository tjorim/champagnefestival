import { jsonResponse } from "@/mocks/response";
import type { EditionOut, EventOut } from "@/api-types";
import { editionOut, eventOut } from "@/mocks/data/builders";
import { http, HttpResponse } from "msw/http";
import { afterEach, describe, expect, it, vi } from "vitest";
import { server } from "@/mocks/server";
import { saveEdition } from "@/lib/api/editionsApi";
import { saveEditionEvent } from "@/lib/api/eventsApi";

/** Answers every API write with `body` and returns the JSON bodies it received, in order. */
function serveJson(body: EditionOut | EventOut): Record<string, unknown>[] {
  const sent: Record<string, unknown>[] = [];
  server.use(
    http.all("/api/*", async ({ request }) => {
      sent.push((await request.json()) as Record<string, unknown>);
      return jsonResponse<EditionOut | EventOut>(body);
    }),
  );
  return sent;
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("saveEdition", () => {
  const basePayload = {
    id: "2026-march",
    year: 2026,
    month: "march" as const,
    venueId: "venue-1",
    isCurrent: true,
  };

  it("sends the lineup entries for a festival edition", async () => {
    const fetchMock = serveJson(editionOut({ id: "2026-march" }));

    await saveEdition(
      {
        ...basePayload,
        edition_type: "festival",
        lineup: [
          { organization_id: 1, role: "producer" },
          { organization_id: 2, role: "sponsor", sponsor_tier: "main" },
        ],
      },

      "2026-march",
    );

    const body = fetchMock[0]!;
    expect(body.lineup).toEqual([
      { organization_id: 1, role: "producer" },
      { organization_id: 2, role: "sponsor", sponsor_tier: "main" },
    ]);
    expect(body).not.toHaveProperty("organizations");
    expect(body).not.toHaveProperty("sponsor_tiers");
  });

  it.each(["bourse", "capsule_exchange"] as const)(
    "explicitly sends an empty lineup when converting to %s",
    async (edition_type) => {
      const fetchMock = serveJson(editionOut({ id: "2026-march" }));

      await saveEdition(
        {
          ...basePayload,
          edition_type,
          lineup: [{ organization_id: 1, role: "sponsor", sponsor_tier: "main" }],
        },

        "2026-march",
      );

      const body = fetchMock[0]!;
      expect(body).toHaveProperty("lineup");
      expect(body.lineup).toEqual([]);
    },
  );
});

describe("saveEditionEvent", () => {
  it("converts datetime-local registration bounds to ISO datetimes", async () => {
    const fetchMock = serveJson(eventOut({ id: "event-1", products: [] }));

    await saveEditionEvent({
      editionId: "2026-march",
      formData: {
        edition_id: "2026-march",
        title_nl: "Proeverij",
        title_fr: "",
        title_en: "",
        description_nl: "",
        description_fr: "",
        description_en: "",
        date: "2026-03-21",
        start_time: "18:00",
        end_time: "20:00",
        category: "tasting",
        registration_required: true,
        registrations_open_from: "2026-03-20T18:00",
        registrations_close_at: "2026-03-21T17:00",

        published: true,
      },
    });

    const body = fetchMock[0]!;
    expect(body.registrations_open_from).toBe(new Date("2026-03-20T18:00").toISOString());
    expect(body.registrations_close_at).toBe(new Date("2026-03-21T17:00").toISOString());
  });

  it("sends the per-language text, with blank translations cleared", async () => {
    const fetchMock = serveJson(eventOut({ id: "event-1", products: [] }));
    const formData = {
      edition_id: "2026-march",
      title_nl: "Degustatie",
      title_fr: " Dégustation ",
      title_en: "Tasting",
      description_nl: "",
      description_fr: "",
      description_en: "",
      date: "2026-03-21",
      start_time: "18:00",
      end_time: "",
      category: "tasting",
      registration_required: false,
      registrations_open_from: "",
      registrations_close_at: "",

      active: true,
    };

    await saveEditionEvent({ editionId: "2026-march", editingEventId: "event-1", formData });

    expect(fetchMock[0]!).toMatchObject({
      title_nl: "Degustatie",
      title_fr: "Dégustation",
      title_en: "Tasting",
      description_nl: null,
      description_fr: null,
      description_en: null,
      category: "tasting",
    });
    expect(fetchMock[0]!).not.toHaveProperty("title");
    expect(fetchMock[0]!).not.toHaveProperty("title_language");

    const withDescription = serveJson(eventOut({ id: "event-1", products: [] }));
    await saveEditionEvent({
      editionId: "2026-march",
      formData: { ...formData, description_nl: "Een avond", description_en: "An evening" },
    });
    expect(withDescription[0]!).toMatchObject({
      description_nl: "Een avond",
      description_en: "An evening",
    });
  });
});

describe("error handling", () => {
  function serveError(body: string) {
    server.use(
      http.all(
        "/api/*",
        () =>
          new HttpResponse(body, { status: 404, headers: { "Content-Type": "application/json" } }),
      ),
    );
  }

  it("surfaces the server's detail message", async () => {
    serveError(JSON.stringify({ detail: "Edition not found." }));

    await expect(
      saveEdition(
        {
          id: "2026-march",
          year: 2026,
          month: "march",
          edition_type: "festival",
          venueId: "venue-1",
          isCurrent: true,
          lineup: [],
        },

        "2026-march",
      ),
    ).rejects.toThrow("Edition not found.");
  });

  it("falls back to the operation message when the error body is JSON null", async () => {
    // `null` parses successfully, so reading `.detail` off it used to throw a
    // TypeError that replaced the real failure in the admin's error alert.
    serveError("null");

    await expect(
      saveEdition(
        {
          id: "2026-march",
          year: 2026,
          month: "march",
          edition_type: "festival",
          venueId: "venue-1",
          isCurrent: true,
          lineup: [],
        },

        "2026-march",
      ),
    ).rejects.toThrow("Failed to update edition");
  });
});
