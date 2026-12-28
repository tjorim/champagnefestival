import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  Outlet,
  RouterProvider,
  createMemoryHistory,
  createRootRoute,
  createRoute,
  createRouter,
} from "@tanstack/react-router";
import { render, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type * as Api from "@/api-types";
import { PublicShellFrame } from "@/app/layout/PublicShell";
import { FALLBACK_APP_SETTINGS } from "@/hooks/useMaintenanceMode";
import { queryKeys } from "@/lib/query/queryKeys";
import { server } from "@/mocks/server";

const auth = vi.hoisted(() => ({
  isAuthenticated: false,
  isLoading: false,
  roles: [] as string[],
  renewSession: vi.fn(async () => false),
}));

vi.mock("@/app/providers/AuthContext", () => ({
  useAuth: () => ({ ...auth, hasRole: (role: string) => auth.roles.includes(role) }),
}));
vi.mock("@/app/layout/usePublishedPages", () => ({
  usePublishedPages: () => new Set<string>(),
}));

const NOTICE = /You see the website because you're signed in as an administrator/;

function maintenanceMode(enabled: boolean) {
  server.use(
    http.get("/api/settings", () =>
      HttpResponse.json<Api.AppSettingsOut>({
        ...FALLBACK_APP_SETTINGS,
        maintenance_mode: enabled,
      }),
    ),
  );
}

function renderShell({ isHome = true, openDuringMaintenance = false } = {}) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retryDelay: 0 } } });
  const rootRoute = createRootRoute({ component: Outlet });
  const pageRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: "$",
    component: () => (
      <PublicShellFrame isHome={isHome} openDuringMaintenance={openDuringMaintenance}>
        <h1>Page</h1>
      </PublicShellFrame>
    ),
  });
  const router = createRouter({
    routeTree: rootRoute.addChildren([pageRoute]),
    history: createMemoryHistory({ initialEntries: ["/en"] }),
  });
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return queryClient;
}

/** The shell renders before the settings arrive; wait for them before asserting an absence. */
async function settingsSettled(queryClient: QueryClient) {
  await screen.findByRole("heading", { name: "Page" });
  await vi.waitFor(() =>
    expect(queryClient.getQueryState(queryKeys.maintenanceMode)?.status).toMatch(/success|error/),
  );
}

describe("maintenance preview", () => {
  beforeEach(() => {
    window.localStorage.setItem("PARAGLIDE_LOCALE", "en");
    auth.isAuthenticated = false;
    auth.isLoading = false;
    auth.roles = [];
    auth.renewSession.mockClear();
  });

  it("shows a signed-in administrator the framed page with a notice", async () => {
    maintenanceMode(true);
    auth.isAuthenticated = true;
    auth.roles = ["admin"];
    renderShell();

    expect(await screen.findByText(NOTICE)).toBeInTheDocument();
    expect(screen.getByRole("contentinfo")).toBeInTheDocument();
    expect(auth.renewSession).not.toHaveBeenCalled();
  });

  it.each([
    ["a visitor", false, []],
    ["a volunteer", true, ["volunteer"]],
  ])("leaves %s with the unframed maintenance page", async (_who, signedIn, roles) => {
    maintenanceMode(true);
    auth.isAuthenticated = signedIn;
    auth.roles = roles;
    await settingsSettled(renderShell());

    await vi.waitFor(() => expect(screen.queryByRole("contentinfo")).not.toBeInTheDocument());
    expect(screen.queryByText(NOTICE)).not.toBeInTheDocument();
    expect(auth.renewSession).not.toHaveBeenCalled();
  });

  it("shows no notice while maintenance mode is off", async () => {
    maintenanceMode(false);
    auth.isAuthenticated = true;
    auth.roles = ["admin"];
    await settingsSettled(renderShell());

    expect(screen.getByRole("contentinfo")).toBeInTheDocument();
    expect(screen.queryByText(NOTICE)).not.toBeInTheDocument();
  });

  it("offers no preview when the settings cannot be loaded", async () => {
    let requests = 0;
    server.use(
      http.get("/api/settings", () => {
        requests += 1;
        return new HttpResponse(null, { status: 503 });
      }),
    );
    auth.isAuthenticated = true;
    auth.roles = ["admin"];
    await settingsSettled(renderShell());

    await vi.waitFor(() => expect(screen.queryByRole("contentinfo")).not.toBeInTheDocument());
    expect(screen.queryByText(NOTICE)).not.toBeInTheDocument();
    // The maintenance page reads the settings too; that must not keep requesting them.
    await new Promise((resolve) => setTimeout(resolve, 200));
    expect(requests).toBeLessThanOrEqual(6);
    expect(screen.queryByRole("contentinfo")).not.toBeInTheDocument();
  });

  it("keeps the site up, without a refetch loop, when a client error is retried", async () => {
    let requests = 0;
    server.use(
      http.get("/api/settings", () => {
        requests += 1;
        return new HttpResponse(null, { status: 404 });
      }),
    );
    const queryClient = renderShell();
    await settingsSettled(queryClient);

    await queryClient.refetchQueries({ queryKey: queryKeys.maintenanceMode });
    await new Promise((resolve) => setTimeout(resolve, 200));

    expect(requests).toBeLessThanOrEqual(4);
    expect(screen.getByRole("contentinfo")).toBeInTheDocument();
  });

  it("previews an inner page too", async () => {
    maintenanceMode(true);
    auth.isAuthenticated = true;
    auth.roles = ["admin"];
    renderShell({ isHome: false });

    expect(await screen.findByText(NOTICE)).toBeInTheDocument();
  });

  it("renews an administrator's expired session once", async () => {
    maintenanceMode(true);
    auth.roles = ["admin"];
    await settingsSettled(renderShell());

    await vi.waitFor(() => expect(auth.renewSession).toHaveBeenCalledTimes(1));
  });

  it("leaves a page that stays open alone", async () => {
    maintenanceMode(true);
    auth.roles = ["admin"];
    await settingsSettled(renderShell({ isHome: false, openDuringMaintenance: true }));

    expect(screen.getByRole("contentinfo")).toBeInTheDocument();

    expect(auth.renewSession).not.toHaveBeenCalled();
    expect(screen.queryByText(NOTICE)).not.toBeInTheDocument();
  });
});
