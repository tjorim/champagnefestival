import { renderHook, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw/http";
import { describe, expect, it } from "vitest";
import { usePublishedPages } from "@/app/layout/usePublishedPages";
import { jsonResponse } from "@/mocks/response";
import { server } from "@/mocks/server";
import type { PastEditionSummaryOut } from "@/api-types";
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
