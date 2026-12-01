import { renderHook, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw/http";
import { describe, expect, it } from "vitest";
import { usePublishedPages } from "@/app/layout/usePublishedPages";
import { jsonResponse } from "@/mocks/response";
import { server } from "@/mocks/server";
import type { ContentPageSummaryOut, PastEditionSummaryOut } from "@/api-types";
import { createTestQueryClientWrapper } from "../../utils/queryClient";

describe("usePublishedPages", () => {
  it("links the editions page only once a previous edition is public", async () => {
    server.use(http.get("/api/editions/past", () => jsonResponse<PastEditionSummaryOut[]>([])));
    const none = renderHook(() => usePublishedPages(), { wrapper: createTestQueryClientWrapper() });
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect([...none.result.current]).toEqual([]);

    // The seeded archive holds one published, ended edition.
    server.resetHandlers();
    const some = renderHook(() => usePublishedPages(), { wrapper: createTestQueryClientWrapper() });
    await waitFor(() => expect([...some.result.current]).toEqual(["editions"]));
  });

  it("keeps the link out while the request fails", async () => {
    server.use(
      http.get("/api/editions/past", () =>
        HttpResponse.json(
          /* Fixture exception: a failing API response. */ { detail: "x" },
          { status: 500 },
        ),
      ),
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
    server.use(http.get("/api/editions/past", () => jsonResponse<PastEditionSummaryOut[]>([])));
    const drafts = renderHook(() => usePublishedPages(), {
      wrapper: createTestQueryClientWrapper(),
    });
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect([...drafts.result.current]).toEqual([]);
  });
});
