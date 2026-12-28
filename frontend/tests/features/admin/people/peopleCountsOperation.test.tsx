import type { PeopleCountsOut } from "@/api-types";
import { OIDC_USER_STORAGE_KEY } from "@/config/oidc";
import { usePeopleCountsQuery } from "@/features/admin/people/usePeopleListQuery";
import { useAdminSessionRecovery } from "@/features/admin/shell/useAdminSessionRecovery";
import { jsonResponse } from "@/mocks/response";
import { server } from "@/mocks/server";
import { renderHook, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw/http";
import { useCallback, useMemo } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { createTestQueryClientHarness } from "../../../utils/queryClient";

// The people counts are the first read through a generated operation. These tests hold the whole path together:
// the query, the generated function, the admin transport and the dashboard's session recovery.
const counts: PeopleCountsOut = { total: 3, active: 2, inactive: 1, by_role: {} };

beforeEach(() => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
});

afterEach(() => {
  vi.restoreAllMocks();
});

/** Accepts only `validToken` and records the token of every request. */
function serveCounts(validToken: string) {
  const tokens: (string | null)[] = [];
  server.use(
    http.get("/api/people/counts", ({ request }) => {
      const token = request.headers.get("Authorization");
      tokens.push(token);
      return token === `Bearer ${validToken}`
        ? jsonResponse<PeopleCountsOut>(counts)
        : new HttpResponse(null, { status: 401 });
    }),
  );
  return tokens;
}

/** Reads the counts the way the dashboard does: recovery watches the query and refetches it. */
function renderWatchedCounts() {
  const renewSession = vi.fn(async () => {
    localStorage.setItem(OIDC_USER_STORAGE_KEY, JSON.stringify({ access_token: "renewed-token" }));
    return true;
  });
  const onSignOut = vi.fn();
  const { Wrapper } = createTestQueryClientHarness();
  const view = renderHook(
    () => {
      const { data, error, refetch } = usePeopleCountsQuery({});
      const errors = useMemo(() => [error], [error]);
      const refresh = useCallback(async () => {
        await refetch();
      }, [refetch]);
      const recovery = useAdminSessionRecovery({ errors, renewSession, refresh, onSignOut });
      return { data, recovery };
    },
    { wrapper: Wrapper },
  );
  return { ...view, renewSession, onSignOut };
}

function renderCounts() {
  const { Wrapper } = createTestQueryClientHarness();
  return renderHook(() => usePeopleCountsQuery({}), { wrapper: Wrapper });
}

it("renews the session once after a 401 and reads again with the new token", async () => {
  const tokens = serveCounts("renewed-token");
  const { result, renewSession, onSignOut } = renderWatchedCounts();

  await waitFor(() => expect(result.current.data).toEqual(counts));
  await waitFor(() => expect(result.current.recovery.isRenewingSession).toBe(false));
  expect(tokens).toEqual(["Bearer mock-access-token", "Bearer renewed-token"]);
  expect(renewSession).toHaveBeenCalledTimes(1);
  expect(onSignOut).not.toHaveBeenCalled();
});

it("signs out when the renewed token is refused as well", async () => {
  const tokens = serveCounts("another-token");
  const { renewSession, onSignOut } = renderWatchedCounts();

  await waitFor(() => expect(onSignOut).toHaveBeenCalled());
  expect(tokens).toHaveLength(2);
  expect(renewSession).toHaveBeenCalledTimes(1);
});

it("cancels the request when the screen closes", async () => {
  let signal: AbortSignal | null | undefined;
  vi.spyOn(globalThis, "fetch").mockImplementation((_url, init) => {
    signal = init?.signal;
    return new Promise((_resolve, reject) => {
      signal?.addEventListener("abort", () => reject(signal?.reason));
    });
  });
  const { unmount } = renderCounts();
  await waitFor(() => expect(signal).toBeInstanceOf(AbortSignal));
  expect(signal?.aborted).toBe(false);

  unmount();

  await waitFor(() => expect(signal?.aborted).toBe(true));
  // A cancelled read is not a network failure, so nothing is logged.
  expect(console.error).not.toHaveBeenCalled();
});

it("keeps the status and code of a server error", async () => {
  server.use(
    http.get("/api/people/counts", () =>
      jsonResponse<{ detail: string; code: string }>(
        { detail: "diagnostic", code: "maintenance" },
        { status: 503 },
      ),
    ),
  );
  const { result } = renderCounts();
  await waitFor(() =>
    expect(result.current.error).toMatchObject({ status: 503, code: "maintenance" }),
  );
});

it("reports a lost connection as a network error", async () => {
  server.use(http.get("/api/people/counts", () => HttpResponse.error()));
  const { result } = renderCounts();
  await waitFor(() =>
    expect(result.current.error).toMatchObject({ status: 0, code: "network_error" }),
  );
});
