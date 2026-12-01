import { renderHook, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw/http";
import { describe, expect, it } from "vitest";
import { usePublishedPages } from "@/app/layout/usePublishedPages";
import { jsonResponse } from "@/mocks/response";
import { server } from "@/mocks/server";
import type { ParticipantsOut, PastEditionSummaryOut } from "@/api-types";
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
