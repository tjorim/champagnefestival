import type { PeopleCountParams, PeopleListParams } from "./adminPeopleQueries";

export const queryKeys = {
  activeEdition: ["active-edition"] as const,
  editionStands: (editionId: string) => ["active-edition", "stands", editionId] as const,
  editionPlan: (editionId: string) => ["active-edition", "plan", editionId] as const,
  eventCategories: ["event-categories"] as const,
  productCategories: ["product-categories"] as const,
  faq: (locale: string) => ["faq", locale] as const,
  pastEditions: ["past-editions"] as const,
  pastEdition: (editionId: string, locale: string) => ["past-editions", editionId, locale] as const,
  contentPages: ["content-pages"] as const,
  contentPage: (key: string, locale: string) => ["content-pages", key, locale] as const,
  newsAll: ["news"] as const,
  news: (locale: string) => ["news", locale] as const,
  pressKitAll: ["press-kit"] as const,
  pressKit: (locale: string) => ["press-kit", locale] as const,
  photoAlbumsAll: ["photo-albums"] as const,
  photoAlbums: (locale: string) => ["photo-albums", locale] as const,
  photoAlbum: (albumId: string, locale: string) => ["photo-albums", albumId, locale] as const,
  participantsAll: ["participants"] as const,
  participants: (locale: string) => ["participants", locale] as const,
  announcements: (locale: string) => ["announcements", locale] as const,
  policy: (policyKey: string, locale: string) => ["policy", policyKey, locale] as const,
  maintenanceMode: ["maintenance-mode"] as const,
  checkInRegistration: (registrationId: string, checkInToken: string) =>
    ["check-in", registrationId, checkInToken] as const,
  volunteerRegistrationSearch: (query: string) => ["volunteer", "registrations", query] as const,
  admin: {
    layoutRevisions: (layoutId: string) => ["admin", "layout-revisions", layoutId] as const,
    layoutRevisionDiff: (layoutId: string, from: string, to: string) =>
      ["admin", "layout-revision-diff", layoutId, from, to] as const,
    /** The admin dashboard's active edition — any type, unlike the public one. */
    activeEdition: ["admin", "active-edition"] as const,
    registrations: ["admin", "registrations"] as const,
    registrationsEdition: (editionId: string) =>
      ["admin", "registrations", "edition", editionId] as const,
    /**
     * Nested under `registrations` on purpose: these counts are derived from
     * registrations, so every invalidation of that key — mutations, live-stream
     * events, reconnect recovery — refreshes them without a separate wiring.
     */
    registrationCounts: ["admin", "registrations", "counts"] as const,
    eventCheckInStats: ["admin", "registrations", "checkin-stats"] as const,
    /** One server-paginated page of the admin registration table; see RegistrationList. */
    registrationsPage: (filters: {
      q: string;
      status: string;
      personId: string;
      editionId: string;
      eventDate: string;
      editionCategory: string;
      sort: string;
      sortDir: string;
      page: number;
      pageSize: number;
    }) =>
      [
        "admin",
        "registrations",
        "page",
        filters.q,
        filters.status,
        filters.personId,
        filters.editionId,
        filters.eventDate,
        filters.editionCategory,
        filters.sort,
        filters.sortDir,
        filters.page,
        filters.pageSize,
      ] as const,
    tables: ["admin", "tables"] as const,
    venues: ["admin", "venues"] as const,
    rooms: ["admin", "rooms"] as const,
    tableTypes: ["admin", "table-types"] as const,
    layouts: ["admin", "layouts"] as const,
    organizations: ["admin", "organizations"] as const,
    areas: ["admin", "areas"] as const,
    people: ["admin", "people"] as const,
    peopleCounts: (params: PeopleCountParams) => ["admin", "people", "counts", params] as const,
    peopleLists: ["admin", "people", "list"] as const,
    peopleList: (params: PeopleListParams) => ["admin", "people", "list", params] as const,
    activeEditionEvents: ["admin", "active-edition", "events"] as const,
    personOptions: (query: string) => ["admin", "person-options", query] as const,
    personOptionsRoot: ["admin", "person-options"] as const,
    editionEvents: (editionId: string) => ["admin", "edition-events", editionId] as const,
    eventProducts: (eventId: string) => ["admin", "event-products", eventId] as const,
    pollEventOptions: ["admin", "poll-event-options"] as const,
    editionPollQuestions: (editionId: string) =>
      ["admin", "edition-poll-questions", editionId] as const,
    editionPollOrders: (editionId: string) => ["admin", "edition-poll-orders", editionId] as const,
    itemModalPeople: (query: string) => ["admin", "item-modal", "people", query] as const,
    peopleRegistrations: (personId: string) =>
      ["admin", "people", personId, "registrations"] as const,
    /** One person's ledger-derived received/refunded totals (#1019). */
    peoplePaymentSummary: (personId: string) =>
      ["admin", "people", personId, "payment-summary"] as const,
    /** One booking's payment ledger (#1019); nested under `registrations` so
     * list-level invalidation also refreshes any open ledger view. */
    paymentTransactions: (registrationId: string) =>
      ["admin", "registrations", registrationId, "transactions"] as const,
    /** The edition/person ledger drill-down (#1019): the same filtered rows
     * as the CSV export, viewed in-app. Paginated and sortable (#1032):
     * `page`/`sort`/`sortDir` are part of the key so each combination is
     * cached and refetched independently. */
    paymentTransactionsLedger: (filters: {
      editionId?: string;
      personId?: string;
      sort?: string;
      sortDir?: string;
      page?: number;
    }) => ["admin", "registrations", "transactions", filters] as const,
    auditActors: ["admin", "audit", "actors"] as const,
    auditActions: ["admin", "audit", "actions"] as const,
    auditResourceTypes: ["admin", "audit", "resource-types"] as const,
    auditEntries: (filters: {
      resourceType: string;
      resourceId: string;
      actor: string;
      action: string;
      since: string;
      until: string;
      page: number;
    }) =>
      [
        "admin",
        "audit",
        "entries",
        filters.resourceType,
        filters.resourceId,
        filters.actor,
        filters.action,
        filters.since,
        filters.until,
        filters.page,
      ] as const,
    editionStats: ["admin", "edition-stats"] as const,
    faqItems: ["admin", "faq-items"] as const,
    contentPages: ["admin", "content-pages"] as const,
    newsItems: ["admin", "news-items"] as const,
    pressKitItems: ["admin", "press-kit-items"] as const,
    photoAlbums: ["admin", "photo-albums"] as const,
    photoAlbum: (albumId: string) => ["admin", "photo-albums", albumId] as const,
    photoStorage: ["admin", "photo-albums-storage"] as const,
    albumPhotoImage: (url: string) => ["admin", "album-photo-image", url] as const,
    announcements: ["admin", "announcements"] as const,
    composerMessages: ["admin", "composer-messages"] as const,
    policy: (policyKey: string) => ["admin", "policies", policyKey] as const,
    settings: ["admin", "settings"] as const,
    editionScratchpad: (editionId: string) => ["admin", "edition-scratchpad", editionId] as const,
    contactMessages: ["admin", "contact-messages"] as const,
    contactMessagesPage: (query: string) => ["admin", "contact-messages", "page", query] as const,
    waitlistEntries: ["admin", "waitlist-entries"] as const,
    waitlistEntriesPage: (query: string) => ["admin", "waitlist-entries", "page", query] as const,
    waitlistScopes: ["admin", "waitlist-entries", "scopes"] as const,
    /** Every edition, archived ones included (the editions section and the poll copy picker). */
    editions: ["admin", "editions"] as const,
    /** Pending organisation change proposals; a prefix of every review panel's own key. */
    organizationChanges: ["admin", "organization-changes"] as const,
  },
} as const;
