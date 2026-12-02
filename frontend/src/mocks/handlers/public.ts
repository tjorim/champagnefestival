import { jsonResponse } from "../response";
import { registrationOut, orderItemOut } from "../data/builders";
import type {
  EditionPublicOut,
  EventOut,
  EventPublicOut,
  ParticipantOut,
  ParticipantsOut,
  PastEditionOut,
  PastEditionSummaryOut,
  ProductPublicOut,
} from "@/api-types";
import { http, HttpResponse } from "msw/http";
import { editions, events, type SeedEdition } from "../data/editionStore";
import { sharedStore, resetSharedStore } from "../data/registrations";
import { PIXEL_WEBP } from "../data/pixel";
import { seedTables } from "../data/venue";

/**
 * Page-level state that specs cannot reach through the service worker (maintenance
 * mode, announcements) is seeded in localStorage before load: `msw:maintenance`
 * (`"true"`) and `msw:announcements` (a JSON array). Absent keys keep the defaults.
 */
function seededState<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(`msw:${key}`);
    return raw === null ? fallback : (JSON.parse(raw) as T);
  } catch {
    return fallback;
  }
}

/** Public fixtures mirror the API projection: no stock or hidden inclusion targets. */
function publicEvent(event: EventOut): EventPublicOut {
  const { edition: _edition, products, ...fields } = event;
  const visible = new Set(
    products.filter((product) => product.purchasable).map((product) => product.id),
  );
  const publicProducts: ProductPublicOut[] = products
    .filter((product) => product.purchasable)
    .map((product) => {
      const {
        event_id: _eventId,
        stock: _stock,
        reserved_quantity: _reserved,
        shortage: _shortage,
        created_at: _created,
        updated_at: _updated,
        ...fields
      } = product;
      return {
        ...fields,
        inclusions: product.inclusions.filter((edge) => visible.has(edge.product_id)),
      };
    });
  return { ...fields, products: publicProducts, members_only: seededState("members-only", false) };
}

function hydrateEditionEvents(edition: SeedEdition): EditionPublicOut {
  const editionEvents = [...events.filter((event) => event.edition_id === edition.id)].sort(
    (left, right) =>
      left.date.localeCompare(right.date) ||
      left.start_time.localeCompare(right.start_time) ||
      left.created_at.localeCompare(right.created_at),
  );
  const dates = [...new Set(editionEvents.map((event) => event.date))].sort();

  const { lineup: _lineup, ...publicFields } = edition;
  return {
    ...publicFields,
    dates,
    events: editionEvents.map(publicEvent),
  };
}

function isUpcomingEdition(edition: EditionPublicOut): boolean {
  const today = new Date().toISOString().slice(0, 10);
  const endDate = edition.dates.at(-1);
  return Boolean(endDate && endDate >= today);
}

/** The archive rule of `app.services.past_editions_service`: published, not current and ended. */
function isPublicPastEdition(edition: SeedEdition): boolean {
  const today = new Date().toISOString().slice(0, 10);
  const endDate = edition.dates.at(-1);
  return edition.published && !edition.is_current && Boolean(endDate && endDate < today);
}

function pastEditionSummary(edition: SeedEdition): PastEditionSummaryOut {
  return {
    id: edition.id,
    year: edition.year,
    month: edition.month,
    edition_type: edition.edition_type,
    start_date: edition.dates[0]!,
    end_date: edition.dates.at(-1)!,
    venue: {
      name: edition.venue.name,
      address: edition.venue.address,
      city: edition.venue.city,
      country: edition.venue.country,
    },
    flyer_image: edition.flyer_image,
    hero_image: edition.hero_image,
  };
}

function pastEdition(edition: SeedEdition, locale: string): PastEditionOut {
  const programme = events
    .filter((event) => event.edition_id === edition.id && event.published && !event.volunteers_only)
    .sort((left, right) => left.date.localeCompare(right.date));
  return {
    ...pastEditionSummary(edition),
    share_image: edition.share_image,
    dates: edition.dates,
    events: programme.map((event) => ({
      id: event.id,
      date: event.date,
      start_time: event.start_time,
      end_time: event.end_time,
      title:
        (locale === "fr" ? event.title_fr : locale === "en" ? event.title_en : null) ??
        event.title_nl ??
        event.title,
      description: event.description,
    })),
    producers: edition.producers,
    sponsors: edition.sponsors,
    co_organizer: edition.co_organizer,
  };
}

const publicFaqItemsByLocale = {
  en: [
    {
      id: "faq-champagnefestival",
      question: "What is the Champagnefestival?",
      answer: "An annual festival dedicated to champagne.",
    },
  ],
  fr: [
    {
      id: "faq-champagnefestival",
      question: "Qu’est-ce que le Champagnefestival ?",
      answer: "Un festival annuel consacré au champagne.",
    },
  ],
  nl: [
    {
      id: "faq-champagnefestival",
      question: "Wat is het Champagnefestival?",
      answer: "Een jaarlijks festival waar champagne centraal staat.",
    },
  ],
} as const;

function mockSettings(): import("@/api-types").AppSettingsOut {
  return {
    member_limit: null,
    member_inactivity_months: null,
    updated_at: "2026-01-01T00:00:00Z",
    stamp_card_type_id: seededState("stamp-card-type", null),
    maintenance_mode: seededState("maintenance", false),
    public_email: "",
    public_phone: "",
    facebook_url: "https://www.facebook.com/champagnefestival.kust",
  };
}

export const publicHandlers = [
  http.put("/api/settings", async ({ request }) => {
    const body = (await request.json()) as { stamp_card_type_id?: string | null };
    if (body.stamp_card_type_id !== undefined)
      localStorage.setItem("msw:stamp-card-type", JSON.stringify(body.stamp_card_type_id));
    return jsonResponse<import("@/api-types").AppSettingsOut>({ ...mockSettings(), ...body });
  }),
  /** GET /api/settings — site-wide settings; maintenance mode off by default. */
  http.get("/api/settings", () =>
    jsonResponse<import("@/api-types").AppSettingsOut>({
      member_limit: null,
      member_inactivity_months: null,
      updated_at: "2026-01-01T00:00:00Z",
      stamp_card_type_id: seededState("stamp-card-type", null),
      maintenance_mode: seededState("maintenance", false),
      public_email: "",
      public_phone: "",
      facebook_url: "https://www.facebook.com/champagnefestival.kust",
    }),
  ),

  /**
   * GET /api/announcements/active — no announcements by default. Without a handler the
   * banner's one-minute poll falls through to the dev proxy and logs ECONNREFUSED.
   */
  http.get("/api/announcements/active", () =>
    jsonResponse<import("@/api-types").AnnouncementPublicOut[]>(seededState("announcements", [])),
  ),

  /** GET /api/policies/:key/current — deterministic published policy for the visitor pages. */
  http.get("/api/policies/:key/current", ({ params, request }) => {
    const locale = new URL(request.url).searchParams.get("locale") ?? "nl";
    return jsonResponse<import("@/api-types").PolicyPublicOut>({
      key: String(params.key),
      title: "Privacy Policy",
      locale: locale === "fr" || locale === "en" ? locale : "nl",
      html: "<p>Your privacy matters.</p>",
      version_number: 1,
      published_at: "2026-09-30T00:00:00Z",
    });
  }),

  /** GET /api/faq/active — returns a deterministic localized public FAQ item. */
  http.get("/api/faq/active", ({ request }) => {
    const locale = new URL(request.url).searchParams.getAll("locale").at(-1) ?? "nl";
    if (!Object.hasOwn(publicFaqItemsByLocale, locale)) {
      return HttpResponse.json(
        {
          detail: [
            {
              type: "literal_error",
              loc: ["query", "locale"],
              msg: "Input should be 'nl', 'en' or 'fr'",
              input: locale,
              ctx: { expected: "'nl', 'en' or 'fr'" },
            },
          ],
        },
        { status: 422 },
      );
    }
    return jsonResponse<import("@/api-types").FaqItemPublicOut[]>([
      ...publicFaqItemsByLocale[locale as keyof typeof publicFaqItemsByLocale],
    ]);
  }),

  /** GET /api/editions/active — returns the active edition. */
  http.get("/api/editions/active", ({ request }) => {
    const edition_type = new URL(request.url).searchParams.get("edition_type");
    const matching = editions.filter(
      (e) => e.is_current && (!edition_type || e.edition_type === edition_type),
    );
    if (!matching[0]) return HttpResponse.json(null, { status: 404 });
    return jsonResponse<import("@/api-types").EditionPublicOut>(hydrateEditionEvents(matching[0]));
  }),

  /** GET /api/editions/upcoming — returns upcoming public editions, optionally by type. */
  http.get("/api/editions/upcoming", ({ request }) => {
    const edition_type = new URL(request.url).searchParams.get("edition_type");
    const result = editions
      .filter(
        (edition) => edition.is_current && (!edition_type || edition.edition_type === edition_type),
      )
      .map(hydrateEditionEvents)
      .filter(isUpcomingEdition);
    return jsonResponse<import("@/api-types").EditionPublicOut[]>(result);
  }),

  /** GET /api/editions/past — the archive list: published, ended editions that are not current. */
  http.get("/api/editions/past", () =>
    jsonResponse<PastEditionSummaryOut[]>(
      editions
        .filter(isPublicPastEdition)
        .map(pastEditionSummary)
        .sort((left, right) => right.end_date.localeCompare(left.end_date)),
    ),
  ),

  /** GET /api/editions/participants — producers and sponsors of the public previous editions (#1804). */
  http.get("/api/editions/participants", ({ request }) => {
    const locale = new URL(request.url).searchParams.get("locale") ?? "nl";
    const listed = editions
      .filter(isPublicPastEdition)
      .sort((left, right) => right.dates.at(-1)!.localeCompare(left.dates.at(-1)!));
    const byId = new Map<number, ParticipantOut>();
    for (const edition of listed) {
      for (const [role, items] of [
        ["producer", edition.producers],
        ["sponsor", edition.sponsors],
      ] as const) {
        for (const item of items) {
          const participant = byId.get(item.id) ?? {
            id: item.id,
            name: item.name,
            image: item.image,
            website: item.website,
            // A blank translation falls back to Dutch, as the API's `resolve_text` does.
            description:
              [
                locale === "fr"
                  ? item.description_fr
                  : locale === "en"
                    ? item.description_en
                    : null,
                item.description_nl,
              ].find((text) => text?.trim()) ?? "",
            appearances: [],
          };
          participant.appearances.push({
            edition_id: edition.id,
            role,
            sponsor_tier: role === "sponsor" ? (item.sponsor_tier ?? null) : null,
          });
          byId.set(item.id, participant);
        }
      }
    }
    const participants = [...byId.values()].sort((left, right) =>
      left.name.toLowerCase().localeCompare(right.name.toLowerCase()),
    );
    return jsonResponse<ParticipantsOut>({
      editions: listed
        .filter((edition) =>
          participants.some((p) => p.appearances.some((a) => a.edition_id === edition.id)),
        )
        .map(({ id, year, month, edition_type }) => ({ id, year, month, edition_type })),
      participants,
    });
  }),

  /** GET /api/editions/past/:id — one archived edition; anything not public is a 404. */
  http.get("/api/editions/past/:id", ({ params, request }) => {
    const edition = editions.find((candidate) => candidate.id === params.id);
    if (!edition || !isPublicPastEdition(edition)) {
      return HttpResponse.json(
        { detail: "Edition not found.", code: "not_found" },
        { status: 404 },
      );
    }
    const locale = new URL(request.url).searchParams.get("locale") ?? "nl";
    return jsonResponse<PastEditionOut>(pastEdition(edition, locale));
  }),

  /**
   * GET /api/content-pages/published — the managed text pages are drafts until an admin publishes them (#1802).
   * Specs seed `msw:content-pages` (a JSON object of `ContentPagePublicOut` by key) to publish some.
   */
  http.get("/api/content-pages/published", () =>
    jsonResponse<import("@/api-types").ContentPageSummaryOut[]>(
      Object.values(
        seededState<Record<string, import("@/api-types").ContentPagePublicOut>>(
          "content-pages",
          {},
        ),
      ).map((page) => ({ key: page.key, title: page.title })),
    ),
  ),

  /** GET /api/content-pages/published/:key — a draft is a 404. */
  http.get("/api/content-pages/published/:key", ({ params }) => {
    const page = seededState<Record<string, import("@/api-types").ContentPagePublicOut>>(
      "content-pages",
      {},
    )[String(params.key)];
    return page
      ? jsonResponse<import("@/api-types").ContentPagePublicOut>(page)
      : HttpResponse.json(
          { detail: "Content page not found.", code: "content_page_not_found" },
          { status: 404 },
        );
  }),

  /**
   * GET /api/news/published — the press mentions are unpublished until an admin publishes them (#1805),
   * so the default is none. Specs seed `msw:news` (a JSON array of `NewsItemPublicOut`) before load.
   */
  http.get("/api/news/published", () =>
    jsonResponse<import("@/api-types").NewsItemPublicOut[]>(seededState("news", [])),
  ),

  /**
   * GET /api/press-kit/published — the press kit downloads are unpublished until an admin publishes them
   * (#1806), so the default is none. Specs seed `msw:press-kit` (a JSON array of `PressKitItemPublicOut`)
   * before load.
   */
  http.get("/api/press-kit/published", () =>
    jsonResponse<import("@/api-types").PressKitItemPublicOut[]>(seededState("press-kit", [])),
  ),

  /**
   * GET /api/photo-albums/published — the photo albums are unpublished until an admin publishes them (#1807), so
   * the default is none. Specs seed `msw:photo-albums` (a JSON array of `PhotoAlbumPublicDetailOut`) before load.
   */
  http.get("/api/photo-albums/published", () =>
    jsonResponse<import("@/api-types").PhotoAlbumPublicOut[]>(
      seededState<import("@/api-types").PhotoAlbumPublicDetailOut[]>("photo-albums", []).map(
        ({ photos: _photos, ...album }) => album,
      ),
    ),
  ),

  /** GET /api/photo-albums/published/:id — an album that is not public is a 404. */
  http.get("/api/photo-albums/published/:id", ({ params }) => {
    const album = seededState<import("@/api-types").PhotoAlbumPublicDetailOut[]>(
      "photo-albums",
      [],
    ).find((candidate) => candidate.id === params.id);
    return album
      ? jsonResponse<import("@/api-types").PhotoAlbumPublicDetailOut>(album)
      : HttpResponse.json(
          { detail: "Photo album not found.", code: "photo_album_not_found" },
          { status: 404 },
        );
  }),

  /** GET /api/album-photos/:photo/:file — a one-pixel WebP stands in for every rendition. */
  http.get(
    "/api/album-photos/:photo/:file",
    () => new HttpResponse(PIXEL_WEBP, { headers: { "Content-Type": "image/webp" } }),
  ),

  /** GET /api/editions — returns all editions (also used by admin with include_not_current). */
  http.get("/api/editions", ({ request }) => {
    const url = new URL(request.url);
    const includeNotCurrent = url.searchParams.get("include_not_current") === "true";
    const result = includeNotCurrent ? editions : editions.filter((e) => e.is_current);
    return jsonResponse<import("@/api-types").EditionOut[]>(result);
  }),

  /** GET /api/events — supports ?registration_required and ?edition_id filters. */
  http.get("/api/events", ({ request }) => {
    const url = new URL(request.url);
    const registration_required = url.searchParams.get("registration_required");
    const editionId = url.searchParams.get("edition_id");

    let result = events.map((event) => ({
      ...event,
      members_only: seededState("members-only", false),
    }));
    if (registration_required === "true") {
      result = result.filter((e) => e.registration_required);
    }
    if (editionId) {
      result = result.filter((e) => e.edition_id === editionId);
    }
    return jsonResponse<import("@/api-types").EventOut[]>(result);
  }),

  /** POST /api/registrations — public registration submission. */
  http.post("/api/registrations", async ({ request }) => {
    let body: Record<string, unknown>;
    try {
      body = (await request.json()) as Record<string, unknown>;
    } catch {
      return HttpResponse.json({ error: "Malformed JSON payload" }, { status: 400 });
    }

    // Basic honeypot check
    if (typeof body.honeypot === "string" && body.honeypot.length > 0) {
      return HttpResponse.json(null, { status: 400 });
    }

    const ts = Date.now();
    const newReg = registrationOut({
      id: `reg-${ts}`,
      person_id: `person-new-${ts}`,
      person: {
        preferred_language: null,
        id: `person-new-${ts}`,
        name: String(body.name ?? ""),
        email: String(body.email ?? ""),
        phone: String(body.phone ?? ""),
      },
      event_id: String(body.event_id ?? ""),
      event: events.find((e) => e.id === body.event_id),
      guest_count: Number(body.guest_count ?? 1),
      order_items: Array.isArray(body.order_items)
        ? body.order_items.map((item) => orderItemOut(item))
        : [],
      notes: String(body.notes ?? ""),
      table_id: null,
      status: "pending",
      payment_status: "unpaid",
      checked_in: false,
      checked_in_at: null,
      strap_issued: false,
      check_in_token: `mock-token-${Date.now()}`,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    });
    sharedStore.registrations.push(newReg);
    return jsonResponse<import("@/api-types").RegistrationPublicOut>(newReg, { status: 201 });
  }),

  /** POST /api/visitor-sessions/request — request a passwordless magic link (#953). */
  http.post("/api/visitor-sessions/request", async ({ request }) => {
    let body: Record<string, unknown>;
    try {
      body = (await request.json()) as Record<string, unknown>;
    } catch {
      return HttpResponse.json({ error: "Malformed JSON payload" }, { status: 400 });
    }
    const email = String(body.email ?? "");

    if (!email.includes("@")) {
      return HttpResponse.json({ detail: "Invalid email address." }, { status: 422 });
    }

    return jsonResponse<import("@/api-types").RegistrationLookupRequestAccepted>({
      ok: true,
      delivery_mode: "email",
      expires_in_minutes: 30,
    });
  }),

  /** POST /api/visitor-sessions/redeem — redeem a magic link, establishing a session (#953). */
  http.post("/api/visitor-sessions/redeem", async ({ request }) => {
    let body: Record<string, unknown>;
    try {
      body = (await request.json()) as Record<string, unknown>;
    } catch {
      return HttpResponse.json({ error: "Malformed JSON payload" }, { status: 400 });
    }
    const token = String(body.token ?? "");

    if (!token) {
      return HttpResponse.json(null, { status: 401 });
    }

    const myRegs = sharedStore.registrations.map(
      (r): import("@/api-types").RegistrationGuestOut => ({
        name: r.person.name,
        event_id: r.event_id,
        amount_due: "0.00",
        amount_paid: r.amount_paid,
        refund_due: r.refund_due,
        order_answers: r.order_answers,
        id: r.id,
        event_title: r.event?.title ?? "",
        event_date: r.event?.date ?? null,
        check_in_token: r.check_in_token ?? `mock-token-${r.id}`,
        guest_count: r.guest_count,
        status: r.status,
        payment_status: r.payment_status,
        checked_in: r.checked_in,
        checked_in_at: r.checked_in_at ?? null,
        strap_issued: r.strap_issued,
        created_at: r.created_at,
        order_items: r.order_items,
      }),
    );

    return jsonResponse<import("@/api-types").RegistrationGuestOut[]>(myRegs);
  }),

  /** GET /api/visitor-sessions/status — no session by default in tests (#953). */
  http.get("/api/visitor-sessions/status", () =>
    jsonResponse<import("@/api-types").VisitorSessionStatus>({
      authenticated: false,
      expires_at: null,
    }),
  ),

  /** GET /api/me/registrations — no owned registrations by default in
   * tests; override with server.use for tests that exercise a signed-in
   * member/volunteer's direct-fetch path. */
  http.get("/api/me/registrations", () =>
    jsonResponse<import("@/api-types").RegistrationGuestOut[]>([]),
  ),

  /** GET /api/me/registrations/claimable — no claimable candidates by
   * default in tests (#1044); override with server.use for tests that
   * exercise the confirm-first claim card. */
  http.get("/api/me/registrations/claimable", () =>
    jsonResponse<import("@/api-types").RegistrationGuestOut[]>([]),
  ),

  /** GET /api/me/communication-preference — no saved preference by default;
   * override with server.use to exercise a stored language. */
  http.get("/api/me/communication-preference", () =>
    jsonResponse<import("@/api-types").CommunicationPreferenceOut>({ preferred_language: null }),
  ),

  /** GET /api/me/email-preferences — no categories by default; override with
   * server.use to exercise the per-category consent screen (#1408). */
  http.get("/api/me/email-preferences", () =>
    jsonResponse<import("@/api-types").EmailPreferencesOut>({
      email: "visitor@example.com",
      categories: [],
    }),
  ),

  /** GET /api/me/volunteer — no linked volunteer record by default; override
   * with server.use for tests that exercise the signed-in identity. */
  http.get("/api/me/volunteer", () =>
    jsonResponse<import("@/api-types").VolunteerIdentityOut>({
      linked: false,
      name: null,
      national_register_number: null,
      eid_document_number: null,
    }),
  ),

  /** GET /api/me/volunteer/poll — an edition with no poll questions by
   * default; override with server.use for tests that exercise the poll. */
  http.get("/api/me/volunteer/poll", () =>
    jsonResponse<import("@/api-types").VolunteerPollOut>({
      edition_id: null,
      questions: [],
      note: null,
    }),
  ),

  /** POST /api/visitor-sessions/sign-out — always succeeds (#953). */
  http.post("/api/visitor-sessions/sign-out", () => new HttpResponse(null, { status: 204 })),

  /** POST /api/check-in/:id/lookup — look up a registration for check-in. */
  http.post("/api/check-in/:id/lookup", async ({ params, request }) => {
    const { id } = params;
    let body: Record<string, unknown>;
    try {
      body = (await request.json()) as Record<string, unknown>;
    } catch {
      return HttpResponse.json({ error: "Malformed JSON payload" }, { status: 400 });
    }
    const token = String(body.token ?? "");

    const reg = sharedStore.registrations.find((r) => r.id === id);
    if (!reg) {
      return HttpResponse.json(null, { status: 404 });
    }

    if (token !== String(reg.check_in_token ?? "")) {
      return HttpResponse.json(null, { status: 401 });
    }

    const regPerson = reg.person;
    const regEvent = reg.event;
    const regTable = seedTables.find((table) => table.id === reg.table_id);
    return jsonResponse<import("@/api-types").CheckInGuestOut>({
      id: reg.id,
      edition_id: reg.event.edition_id,
      table_id: reg.table_id,
      name: regPerson?.name ?? "",
      event_id: reg.event_id,
      event_title: regEvent?.title ?? "",
      table_name: regTable?.name ?? null,
      guest_count: reg.guest_count,
      order_items: reg.order_items,
      notes: reg.notes,
      status: reg.status,
      checked_in: reg.checked_in,
      checked_in_at: reg.checked_in_at,
      strap_issued: reg.strap_issued,
    });
  }),

  /** POST /api/check-in/:id — perform the check-in. */
  http.post("/api/check-in/:id", async ({ params, request }) => {
    const { id } = params;
    let body: Record<string, unknown>;
    try {
      body = (await request.json()) as Record<string, unknown>;
    } catch {
      return HttpResponse.json({ error: "Malformed JSON payload" }, { status: 400 });
    }
    const token = String(body.token ?? "");

    const idx = sharedStore.registrations.findIndex((r) => r.id === id);
    if (idx === -1) {
      return HttpResponse.json(null, { status: 404 });
    }
    const reg = sharedStore.registrations[idx]!;

    if (token !== String(reg.check_in_token ?? "")) {
      return HttpResponse.json(null, { status: 401 });
    }

    const alreadyCheckedIn = Boolean(reg.checked_in);
    if (!alreadyCheckedIn) {
      sharedStore.registrations[idx] = {
        ...reg,
        checked_in: true,
        checked_in_at: new Date().toISOString(),
        strap_issued: body.issue_strap === true,
        updated_at: new Date().toISOString(),
      };
    }

    const updatedReg = sharedStore.registrations[idx]!;
    const regPerson2 = updatedReg.person;
    const regEvent2 = updatedReg.event;
    const regTable2 = seedTables.find((table) => table.id === updatedReg.table_id);
    return jsonResponse<import("@/api-types").CheckInOut>({
      stamp_progress: null,
      already_checked_in: alreadyCheckedIn,
      registration: {
        id: updatedReg.id,
        edition_id: updatedReg.event.edition_id,
        table_id: updatedReg.table_id,
        name: regPerson2?.name ?? "",
        event_id: updatedReg.event_id,
        event_title: regEvent2?.title ?? "",
        table_name: regTable2?.name ?? null,
        guest_count: updatedReg.guest_count,
        order_items: updatedReg.order_items,
        notes: updatedReg.notes,
        status: updatedReg.status,
        checked_in: updatedReg.checked_in,
        checked_in_at: updatedReg.checked_in_at,
        strap_issued: updatedReg.strap_issued,
      },
    });
  }),

  /** GET /api/push/vapid-public-key — Web Push foundation (#941). Enabled by
   * default so component tests exercising the opt-in card don't need their
   * own override; tests for the disabled/unsupported states use
   * `server.use(...)` to shadow this. */
  http.get("/api/push/vapid-public-key", () =>
    jsonResponse<import("@/api-types").VapidPublicKeyOut>({
      public_key: "BNJxw-mock-vapid-public-key-0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ",
      enabled: true,
    }),
  ),

  /** POST /api/push/subscriptions — natural-key upsert by endpoint (#941). */
  http.post("/api/push/subscriptions", () =>
    jsonResponse<import("@/api-types").PushSubscriptionOut>(
      { id: "mock-push-subscription-id" },
      { status: 201 },
    ),
  ),

  /** POST /api/push/subscriptions/unsubscribe — convergent delete (#941). */
  http.post("/api/push/subscriptions/unsubscribe", () => new HttpResponse(null, { status: 204 })),
];

/** Reset public mutable state (useful for tests). */
export function resetPublicStore(): void {
  resetSharedStore();
}
