/** Deterministic seed data for the read-only admin queue and content screens. */
import type {
  AuditEntryOut,
  FaqItemOut,
  NewsItemOut,
  PhotoAlbumDetailOut,
  PhotoAlbumOut,
  PhotoStorageOut,
  PressKitItemOut,
} from "@/api-types";

export const seedWaitlistEntries: import("@/api-types").WaitlistEntryAdminOut[] = [
  {
    id: "waitlist-1",
    product_id: "product-1",
    product_name: "Tasting menu",
    event_id: "event-1",
    event_title: "Champagne dinner",
    name: "Tom Peeters",
    email: "tom@example.com",
    phone: null,
    guest_count: 2,
    notes: "",
    created_at: "2026-10-01T09:00:00Z",
    handled_at: null,
  },
];

export const seedContactMessages: import("@/api-types").ContactMessageOut[] = [
  {
    id: "contact-1",
    name: "Eva Janssens",
    email: "eva@example.com",
    message: "Is the festival accessible by wheelchair?",
    created_at: "2026-10-02T10:30:00Z",
    handled_at: null,
  },
];

export const seedFaqItems: FaqItemOut[] = [
  {
    id: "faq-1",
    question_nl: "Waar vindt het festival plaats?",
    question_fr: null,
    question_en: "Where does the festival take place?",
    answer_nl: "In de feestzaal van het dorp.",
    answer_fr: null,
    answer_en: "In the village hall.",
    sort_order: 0,
    published: true,
    created_at: "2026-09-01T09:00:00Z",
    updated_at: "2026-09-01T09:00:00Z",
  },
];

export const seedNewsItems: NewsItemOut[] = [
  {
    id: "news-1",
    title_nl: "Champagnefestival lokt duizenden bezoekers",
    title_fr: null,
    title_en: "Champagne festival draws thousands of visitors",
    outlet: "Het Nieuwsblad",
    published_on: "2025-03-10",
    url: "https://www.nieuwsblad.example/champagnefestival",
    excerpt_nl: "Een weekend vol bubbels.",
    excerpt_fr: null,
    excerpt_en: null,
    image: null,
    published: true,
    created_at: "2025-03-11T09:00:00Z",
    updated_at: "2025-03-11T09:00:00Z",
  },
  {
    id: "news-2",
    title_nl: "Kleine producenten schitteren in Bredene",
    title_fr: null,
    title_en: null,
    outlet: "De Standaard",
    published_on: "2024-03-12",
    url: "https://www.standaard.example/bredene",
    excerpt_nl: null,
    excerpt_fr: null,
    excerpt_en: null,
    image: null,
    published: false,
    created_at: "2024-03-13T09:00:00Z",
    updated_at: "2024-03-13T09:00:00Z",
  },
];

export const seedPressKitItems: PressKitItemOut[] = [
  {
    id: "press-1",
    title_nl: "Logo Champagnefestival",
    title_fr: null,
    title_en: "Champagnefestival logo",
    description_nl: "Het logo in kleur, op een transparante achtergrond.",
    description_fr: null,
    description_en: null,
    file_type: "image/png",
    file_size: 184320,
    position: 0,
    published: true,
    created_at: "2026-12-01T09:00:00Z",
    updated_at: "2026-12-01T09:00:00Z",
  },
  {
    id: "press-2",
    title_nl: "Persbericht",
    title_fr: null,
    title_en: null,
    description_nl: null,
    description_fr: null,
    description_en: null,
    file_type: null,
    file_size: null,
    position: 1,
    published: false,
    created_at: "2026-12-01T09:00:00Z",
    updated_at: "2026-12-01T09:00:00Z",
  },
];

const photo = (id: number, position: number, alt: string | null) => ({
  id: `photo-${id}`,
  album_id: "album-1",
  position,
  alt_nl: alt,
  alt_fr: null,
  alt_en: null,
  caption_nl: null,
  caption_fr: null,
  caption_en: null,
  width: 1920,
  height: 1280,
  size_bytes: 220_000,
  thumbnail_url: `/api/photo-albums/photos/photo-${id}/480.webp`,
  created_at: "2026-12-01T09:00:00Z",
});

/** The edition ids are those of `seedEditions`; the second album is a draft without photos. */
export const seedPhotoAlbums: PhotoAlbumOut[] = [
  {
    id: "album-1",
    edition_id: "march-2027",
    title_nl: "Openingsavond",
    title_fr: null,
    title_en: "Opening night",
    description_nl: null,
    description_fr: null,
    description_en: null,
    published: true,
    edition_published: true,
    photo_count: 2,
    size_bytes: 440_000,
    created_at: "2026-12-01T09:00:00Z",
    updated_at: "2026-12-01T09:00:00Z",
  },
  {
    id: "album-2",
    edition_id: "march-2027",
    title_nl: "Zaterdag",
    title_fr: null,
    title_en: null,
    description_nl: null,
    description_fr: null,
    description_en: null,
    published: false,
    edition_published: true,
    photo_count: 0,
    size_bytes: 0,
    created_at: "2026-12-01T09:00:00Z",
    updated_at: "2026-12-01T09:00:00Z",
  },
];

export const seedPhotoAlbumDetails: PhotoAlbumDetailOut[] = [
  { ...seedPhotoAlbums[0]!, photos: [photo(1, 0, "Een glas champagne"), photo(2, 1, null)] },
  { ...seedPhotoAlbums[1]!, photos: [] },
];

export const seedPhotoStorage: PhotoStorageOut = {
  max_photo_bytes: 20 * 1024 * 1024,
  edition_budget_bytes: 1024 * 1024 * 1024,
  editions: [{ edition_id: "march-2027", used_bytes: 440_000 }],
};

export const seedEmailCategories: import("@/api-types").EmailCategoryOut[] = [
  {
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    key: "newsletter",
    name: "Newsletter",
    description: "News about upcoming editions",
    name_nl: "Nieuwsbrief",
    name_fr: null,
    name_en: "Newsletter",
    description_nl: "Nieuws over komende edities",
    description_fr: null,
    description_en: "News about upcoming editions",
    allowed_roles: [],
    automatic: false,
    sort_order: 0,
  },
];

export const seedPrivacyPolicy: import("@/api-types").PolicyOut = {
  key: "privacy",
  title_nl: "Privacybeleid",
  title_en: "Privacy policy",
  title_fr: null,
  versions: [
    {
      id: "policy-version-1",
      policy_key: "privacy",
      version_number: 1,
      status: "published",
      content_nl: "Uw privacy is belangrijk.",
      content_en: "Your privacy matters.",
      content_fr: null,
      change_summary: null,
      created_at: "2026-09-30T00:00:00Z",
      created_by: "admin",
      created_by_label: { kind: "person", name: "Alex Martin" },
      updated_at: "2026-09-30T00:00:00Z",
      published_at: "2026-09-30T00:00:00Z",
      published_by: "admin",
      published_by_label: { kind: "person", name: "Alex Martin" },
    },
  ],
};

export const seedAuditEntries: AuditEntryOut[] = [
  {
    id: "audit-1",
    timestamp: "2026-10-03T12:00:00Z",
    actor: "admin",
    actor_label: { kind: "person", name: "Alex Martin" },
    auth_source: "keycloak",
    subject: null,
    integration_client_id: null,
    action: "update",
    resource_type: "event",
    resource_id: "event-01",
    resource_name: "Grote opening",
    resource_exists: true,
    request_id: null,
    details: {},
  },
];

/** The two text pages migration 025 seeds: unpublished drafts with a title in every language (#1802). */
export const seedContentPages: import("@/api-types").ContentPageOut[] = [
  {
    key: "history",
    title_nl: "Geschiedenis",
    title_fr: "Histoire",
    title_en: "History",
    body_nl: "",
    body_fr: null,
    body_en: null,
    published: false,
    created_at: "2026-12-01T09:00:00Z",
    updated_at: "2026-12-01T09:00:00Z",
  },
  {
    key: "practical-information",
    title_nl: "Praktische informatie",
    title_fr: "Informations pratiques",
    title_en: "Practical information",
    body_nl: "",
    body_fr: null,
    body_en: null,
    published: false,
    created_at: "2026-12-01T09:00:00Z",
    updated_at: "2026-12-01T09:00:00Z",
  },
  {
    key: "press",
    title_nl: "Persmap",
    title_fr: "Dossier de presse",
    title_en: "Press kit",
    body_nl: "",
    body_fr: null,
    body_en: null,
    published: false,
    created_at: "2026-12-01T09:00:00Z",
    updated_at: "2026-12-01T09:00:00Z",
  },
];
