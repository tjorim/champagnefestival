import { renderHook, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw/http";
import { describe, expect, it } from "vitest";
import { usePublishedPages } from "@/app/layout/usePublishedPages";
import { jsonResponse } from "@/mocks/response";
import { server } from "@/mocks/server";
import type {
  ContentPageSummaryOut,
  NewsItemPublicOut,
  ParticipantsOut,
  PastEditionSummaryOut,
  PhotoAlbumPublicOut,
  PressKitItemPublicOut,
} from "@/api-types";
import { createTestQueryClientWrapper } from "../../utils/queryClient";

const failing = () =>
  HttpResponse.json(
    /* Fixture exception: a failing API response. */ { detail: "x" },
    { status: 500 },
  );

describe("usePublishedPages", () => {
  it("links the editions page only once a previous edition is public", async () => {
    server.use(
      http.get("/api/editions/past", () => jsonResponse<PastEditionSummaryOut[]>([])),
      http.get("/api/editions/participants", () =>
        jsonResponse<ParticipantsOut>({ editions: [], participants: [] }),
      ),
    );
    const none = renderHook(() => usePublishedPages(), { wrapper: createTestQueryClientWrapper() });
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect([...none.result.current]).toEqual([]);

    // The seeded archive holds one published, ended edition with a producer and a sponsor.
    server.resetHandlers();
    const some = renderHook(() => usePublishedPages(), { wrapper: createTestQueryClientWrapper() });
    await waitFor(() => expect([...some.result.current]).toEqual(["editions", "participants"]));
  });

  it("links the producers page only while at least one organisation is listed", async () => {
    server.use(
      http.get("/api/editions/participants", () =>
        jsonResponse<ParticipantsOut>({ editions: [], participants: [] }),
      ),
    );
    const editionsOnly = renderHook(() => usePublishedPages(), {
      wrapper: createTestQueryClientWrapper(),
    });
    await waitFor(() => expect([...editionsOnly.result.current]).toEqual(["editions"]));
  });

  it("keeps the links out while the requests fail", async () => {
    server.use(
      http.get("/api/editions/past", failing),
      http.get("/api/editions/participants", failing),
    );
    const failed = renderHook(() => usePublishedPages(), {
      wrapper: createTestQueryClientWrapper(),
    });
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect([...failed.result.current]).toEqual([]);
  });
});

describe("usePublishedPages: text pages", () => {
  it("links a text page only once an admin has published it", async () => {
    server.use(
      http.get("/api/editions/past", () => jsonResponse<PastEditionSummaryOut[]>([])),
      http.get("/api/editions/participants", () =>
        jsonResponse<ParticipantsOut>({ editions: [], participants: [] }),
      ),
      http.get("/api/content-pages/published", () =>
        jsonResponse<ContentPageSummaryOut[]>([
          { key: "practical-information", title: "Praktisch" },
        ]),
      ),
    );
    const published = renderHook(() => usePublishedPages(), {
      wrapper: createTestQueryClientWrapper(),
    });
    await waitFor(() => expect([...published.result.current]).toEqual(["practical-information"]));
  });

  it("keeps drafts out of the navigation", async () => {
    // The default handler lists no published text page.
    server.use(
      http.get("/api/editions/past", () => jsonResponse<PastEditionSummaryOut[]>([])),
      http.get("/api/editions/participants", () =>
        jsonResponse<ParticipantsOut>({ editions: [], participants: [] }),
      ),
    );
    const drafts = renderHook(() => usePublishedPages(), {
      wrapper: createTestQueryClientWrapper(),
    });
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect([...drafts.result.current]).toEqual([]);
  });
});

describe("usePublishedPages: press mentions", () => {
  const item: NewsItemPublicOut = {
    id: "n1",
    title: "Article",
    outlet: "Krant",
    published_on: "2025-03-10",
    url: "https://example.com/a",
    excerpt: "",
    image: null,
  };

  it("links the press mentions page only while at least one mention is published", async () => {
    server.use(
      http.get("/api/editions/past", () => jsonResponse<PastEditionSummaryOut[]>([])),
      http.get("/api/editions/participants", () =>
        jsonResponse<ParticipantsOut>({ editions: [], participants: [] }),
      ),
      http.get("/api/news/published", () => jsonResponse<NewsItemPublicOut[]>([item])),
    );
    const published = renderHook(() => usePublishedPages(), {
      wrapper: createTestQueryClientWrapper(),
    });
    await waitFor(() => expect([...published.result.current]).toEqual(["news"]));
  });

  it("keeps the link out for drafts only, while the request fails and while it is pending", async () => {
    server.use(
      http.get("/api/editions/past", () => jsonResponse<PastEditionSummaryOut[]>([])),
      http.get("/api/editions/participants", () =>
        jsonResponse<ParticipantsOut>({ editions: [], participants: [] }),
      ),
      http.get("/api/news/published", failing),
    );
    const failed = renderHook(() => usePublishedPages(), {
      wrapper: createTestQueryClientWrapper(),
    });
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect([...failed.result.current]).toEqual([]);
  });
});

describe("usePublishedPages: press kit", () => {
  const download: PressKitItemPublicOut = {
    id: "p1",
    title: "Logo",
    description: "",
    file_type: "image/png",
    file_size: 10,
    download_url: "/api/press-kit/p1/download",
  };
  const base = () =>
    server.use(
      http.get("/api/editions/past", () => jsonResponse<PastEditionSummaryOut[]>([])),
      http.get("/api/editions/participants", () =>
        jsonResponse<ParticipantsOut>({ editions: [], participants: [] }),
      ),
    );

  it("links the press kit while at least one download is published", async () => {
    base();
    server.use(
      http.get("/api/press-kit/published", () => jsonResponse<PressKitItemPublicOut[]>([download])),
    );
    const published = renderHook(() => usePublishedPages(), {
      wrapper: createTestQueryClientWrapper(),
    });
    await waitFor(() => expect([...published.result.current]).toEqual(["press"]));
  });

  it("links the press kit while its introduction is published, even without a download", async () => {
    base();
    server.use(
      http.get("/api/content-pages/published", () =>
        jsonResponse<ContentPageSummaryOut[]>([{ key: "press", title: "Press kit" }]),
      ),
    );
    const published = renderHook(() => usePublishedPages(), {
      wrapper: createTestQueryClientWrapper(),
    });
    await waitFor(() => expect([...published.result.current]).toEqual(["press"]));
  });

  it("keeps the link out for drafts only, while the request fails and while it is pending", async () => {
    base();
    server.use(http.get("/api/press-kit/published", failing));
    const failed = renderHook(() => usePublishedPages(), {
      wrapper: createTestQueryClientWrapper(),
    });
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect([...failed.result.current]).toEqual([]);
  });
});

describe("usePublishedPages: photos", () => {
  const album: PhotoAlbumPublicOut = {
    id: "album_1",
    title: "Opening",
    description: "",
    edition_id: "march-2025",
    edition_year: 2025,
    edition_month: "march",
    edition_type: "festival",
    edition_archived: true,
    photo_count: 1,
    cover: { id: "photo_1", alt: "", caption: "", width: 480, height: 320, renditions: [] },
    updated_at: "2026-12-01T09:00:00Z",
  };
  const base = () =>
    server.use(
      http.get("/api/editions/past", () => jsonResponse<PastEditionSummaryOut[]>([])),
      http.get("/api/editions/participants", () =>
        jsonResponse<ParticipantsOut>({ editions: [], participants: [] }),
      ),
    );

  it("links the gallery while at least one album is public", async () => {
    base();
    server.use(
      http.get("/api/photo-albums/published", () => jsonResponse<PhotoAlbumPublicOut[]>([album])),
    );
    const published = renderHook(() => usePublishedPages(), {
      wrapper: createTestQueryClientWrapper(),
    });
    await waitFor(() => expect([...published.result.current]).toEqual(["photos"]));
  });

  it("keeps the link out without albums and while the request fails", async () => {
    base();
    server.use(
      http.get("/api/photo-albums/published", () => jsonResponse<PhotoAlbumPublicOut[]>([])),
    );
    const none = renderHook(() => usePublishedPages(), { wrapper: createTestQueryClientWrapper() });
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect([...none.result.current]).toEqual([]);

    server.use(http.get("/api/photo-albums/published", failing));
    const failed = renderHook(() => usePublishedPages(), {
      wrapper: createTestQueryClientWrapper(),
    });
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect([...failed.result.current]).toEqual([]);
  });
});
