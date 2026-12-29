import { listVenues } from "@/api-client/venues";
import { getVenuePlan } from "@/api-client/venue-plan";
import { listPublishedNews } from "@/api-client/news";
import { getPublishedContentPage } from "@/api-client/content-pages";
import { getMyMembership } from "@/api-client/me";
import { adminListTransport, adminTransport } from "@/lib/api/adminApi";
import {
  bearer,
  failedToLoad,
  nullWhenMissing,
  publicTransport,
  ResponseError,
} from "@/lib/api/publicTransport";
import { fetchPeoplePage } from "@/lib/query/adminPeopleQueries";
import { server } from "@/mocks/server";
import { http, HttpResponse } from "msw/http";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

beforeEach(() => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
});

afterEach(() => {
  vi.restoreAllMocks();
});

/** Refuses every read of `path` with `status` and records the Authorization headers. */
function refuse(path: string, status: number) {
  const authorization: (string | null)[] = [];
  server.use(
    http.get(path, ({ request }) => {
      authorization.push(request.headers.get("Authorization"));
      return new HttpResponse(null, { status });
    }),
  );
  return authorization;
}

describe("publicTransport", () => {
  it("never sends the stored token on its own", async () => {
    const authorization = refuse("/api/news/published", 500);
    const read = listPublishedNews(
      { locale: "nl" },
      { request: publicTransport(failedToLoad("the press mentions")) },
    );
    await expect(read).rejects.toEqual(
      new ResponseError("Failed to load the press mentions: 500", 500),
    );
    // tests/setup.ts stores a token, as for a signed-in administrator who visits a public page.
    expect(authorization).toEqual([null]);
  });

  it("sends the token it is given, and none without one", async () => {
    const authorization = refuse("/api/me/membership", 401);
    for (const token of ["portal-token", null]) {
      await getMyMembership({
        request: publicTransport(failedToLoad("the membership"), bearer(token)),
      }).catch(() => undefined);
    }
    expect(authorization).toEqual(["Bearer portal-token", null]);
  });

  it("reads a missing record as null and keeps every other failure", async () => {
    const read = () =>
      nullWhenMissing(
        getPublishedContentPage(
          "history",
          { locale: "nl" },
          { request: publicTransport(failedToLoad("the page")) },
        ),
      );
    refuse("/api/content-pages/published/history", 404);
    await expect(read()).resolves.toBeNull();
    refuse("/api/content-pages/published/history", 503);
    await expect(read()).rejects.toMatchObject({ status: 503 });
    server.use(http.get("/api/content-pages/published/history", () => HttpResponse.error()));
    await expect(read()).rejects.not.toBeInstanceOf(ResponseError);
  });
});

describe("admin transports", () => {
  it("lets a volunteer screen's own token replace the stored one", async () => {
    const authorization = refuse("/api/venue-plan/2026", 401);
    await expect(
      getVenuePlan("2026", { request: adminTransport("failed", bearer("volunteer-token")) }),
    ).rejects.toThrow("session_expired");
    expect(authorization).toEqual(["Bearer volunteer-token"]);
  });

  it("reads an answer that is not a list as an empty list", async () => {
    server.use(
      http.get("/api/venues", () =>
        HttpResponse.json(
          /* Deliberately malformed: an envelope instead of a list. */ { items: [] },
        ),
      ),
    );
    await expect(listVenues({}, { request: adminListTransport("failed") })).resolves.toEqual([]);
  });

  it("does not hide a refused list behind an empty one", async () => {
    refuse("/api/venues", 403);
    await expect(listVenues({}, { request: adminListTransport("failed") })).rejects.toThrow(
      "unauthorized",
    );
  });
});

it("refuses a sort the volunteer list does not have before sending it", async () => {
  const requests = refuse("/api/volunteers", 422);
  await expect(
    fetchPeoplePage(
      { page: 1, limit: 50, role: "volunteer", sort: "last_attended" },
      new AbortController().signal,
    ),
  ).rejects.toThrow("Unsupported volunteer sort: last_attended");
  expect(requests).toEqual([]);
});
