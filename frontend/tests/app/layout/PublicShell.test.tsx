import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Outlet, RouterProvider } from "@tanstack/react-router";
import { render, screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type * as Api from "@/api-types";
import { FALLBACK_APP_SETTINGS } from "@/hooks/useMaintenanceMode";
import { server } from "@/mocks/server";
import { setLocale } from "@/paraglide/runtime";
import { createAppRouter } from "@/app/router";
import { PublicPage } from "@/app/layout/PublicPage";
import { PublicShell, PublicShellFrame } from "@/app/layout/PublicShell";

vi.mock("@/app/providers/AuthContext", () => ({
  useAuth: () => ({
    isAuthenticated: false,
    isLoading: false,
    hasRole: () => false,
    renewSession: vi.fn(),
  }),
}));

function Home() {
  return (
    <main id="main-content">
      <h1>Home page</h1>
    </main>
  );
}

function Inner() {
  return (
    <PublicPage title="Inner page" lead="A short lead." errorFallbackText="Could not load">
      <p>Inner content</p>
    </PublicPage>
  );
}

function stub() {
  return <Outlet />;
}

function renderAt(path: string) {
  window.history.pushState({}, "", path);
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const router = createAppRouter({
    App: Home,
    PublicShell,
    NotFound: () => (
      <PublicShellFrame isHome>
        <Home />
      </PublicShellFrame>
    ),
    AdminPage: stub,
    CheckInRoute: stub,
    PrivacyPolicyRoute: Inner,
    PebblePairRoute: stub,
    MyAccountRoute: stub,
    EmailConsentRoute: stub,
    EmailUnsubscribeRoute: stub,
    VenuePlanRoute: stub,
    queryClient,
  });
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
}

describe("PublicShell", () => {
  beforeEach(() => {
    window.localStorage.setItem("PARAGLIDE_LOCALE", "en");
  });
  afterEach(() => {
    window.history.pushState({}, "", "/");
  });

  it("frames the landing page with the header, footer and theme switcher", async () => {
    renderAt("/");

    expect(await screen.findByRole("heading", { name: "Home page" })).toBeInTheDocument();
    expect(document.querySelector(".site-header")).toBeInTheDocument();
    expect(screen.getByRole("contentinfo")).toBeInTheDocument();
    expect(screen.getByLabelText("Visual design preview")).toBeInTheDocument();
    // On the landing page the anchors stay in-page.
    const nav = screen.getByRole("navigation", { name: "Footer navigation" });
    expect(within(nav).getAllByRole("link")[0]).toHaveAttribute("href", "#schedule");
    expect(document.querySelector(".App")).not.toHaveClass("standalone-app");
  });

  it("frames an inner page in the same shell with a compact page header", async () => {
    renderAt("/privacy");

    expect(
      await screen.findByRole("heading", { level: 1, name: "Inner page" }),
    ).toBeInTheDocument();
    expect(document.querySelector(".site-header")).toBeInTheDocument();
    expect(screen.getByRole("contentinfo")).toBeInTheDocument();
    expect(screen.getByLabelText("Visual design preview")).toBeInTheDocument();
    expect(await screen.findByText("Inner content")).toBeInTheDocument();
    expect(screen.getByText("A short lead.")).toBeInTheDocument();
    expect(document.querySelector(".App")).toHaveClass("standalone-app");
  });

  it("links the page header's breadcrumb back to the landing page", async () => {
    renderAt("/en/privacy");

    const crumbs = await screen.findByRole("navigation", { name: "Breadcrumb" });
    expect(within(crumbs).getByRole("link", { name: "Champagnefestival" })).toHaveAttribute(
      "href",
      "/en",
    );
    expect(within(crumbs).getByText("Inner page")).toHaveAttribute("aria-current", "page");
  });

  it("points the shell's anchors at the landing page from an inner page", async () => {
    renderAt("/en/privacy");

    const nav = await screen.findByRole("navigation", { name: "Footer navigation" });
    expect(within(nav).getAllByRole("link")[0]).toHaveAttribute("href", "/en#schedule");
  });

  it("marks the privacy policy link as the current page in the footer", async () => {
    renderAt("/en/privacy");

    const footer = await screen.findByRole("contentinfo");
    expect(within(footer).getByRole("link", { name: "Privacy Policy" })).toHaveAttribute(
      "aria-current",
      "page",
    );
  });

  it("does not mark the privacy policy link on the landing page", async () => {
    renderAt("/en");

    const footer = await screen.findByRole("contentinfo");
    expect(within(footer).getByRole("link", { name: "Privacy Policy" })).not.toHaveAttribute(
      "aria-current",
    );
  });

  it("offers no registration call to action in the page header", async () => {
    renderAt("/privacy");

    const header = (await screen.findByRole("heading", { level: 1 })).closest("header");
    expect(header).not.toBeNull();
    expect(within(header!).queryByRole("button")).not.toBeInTheDocument();
    expect(header!.querySelector('a[href*="regist"]')).toBeNull();
  });

  it("keeps the shell around an unknown path", async () => {
    renderAt("/no-such-page");

    expect(await screen.findByRole("heading", { name: "Home page" })).toBeInTheDocument();
    expect(screen.getByRole("contentinfo")).toBeInTheDocument();
  });

  describe("maintenance mode", () => {
    beforeEach(() => {
      setLocale("en", { reload: false });
      server.use(
        http.get("/api/settings", () =>
          HttpResponse.json<Api.AppSettingsOut>({
            ...FALLBACK_APP_SETTINGS,
            maintenance_mode: true,
          }),
        ),
      );
    });

    it.each(["/en", "/en/photos", "/en/history", "/en/editions/edition-1", "/no-such-page"])(
      "replaces %s with the maintenance page",
      async (path) => {
        renderAt(path);

        expect(
          await screen.findByRole("heading", { level: 1, name: "We'll be back soon" }),
        ).toBeInTheDocument();
        expect(screen.queryByRole("contentinfo")).not.toBeInTheDocument();
      },
    );

    it.each(["/privacy", "/en/privacy", "/fr/privacy"])("keeps %s open", async (path) => {
      renderAt(path);

      expect(await screen.findByText("Inner content")).toBeInTheDocument();
      await new Promise((resolve) => setTimeout(resolve, 50));
      expect(screen.getByRole("contentinfo")).toBeInTheDocument();
      expect(screen.getByText("Inner content")).toBeInTheDocument();
    });
  });

  describe("offline", () => {
    afterEach(() => vi.restoreAllMocks());

    function goOffline() {
      vi.spyOn(window.navigator, "onLine", "get").mockReturnValue(false);
    }

    it.each([
      ["/en/photos", "en", "This page isn't available offline"],
      ["/en/photos/album-1", "en", "This page isn't available offline"],
      ["/en/in-the-news", "en", "This page isn't available offline"],
      ["/en/press", "en", "This page isn't available offline"],
      ["/en/editions", "en", "This page isn't available offline"],
      ["/fr/presse", "fr", "Cette page n’est pas disponible hors ligne"],
      ["/in-de-pers", "nl", "Deze pagina is offline niet beschikbaar"],
    ])(
      "tells the visitor that %s needs a connection instead of a broken view",
      async (path, locale, title) => {
        window.localStorage.setItem("PARAGLIDE_LOCALE", locale);
        setLocale(locale as "en" | "fr" | "nl", { reload: false });
        goOffline();
        renderAt(path);

        expect(await screen.findByRole("heading", { level: 1, name: title })).toBeInTheDocument();
        // The shell stays around it, with the way back to the page that is saved.
        expect(screen.getByRole("contentinfo")).toBeInTheDocument();
        const home = screen.getAllByRole("link", {
          name: /home page|page d’accueil|startpagina/i,
        })[0]!;
        expect(home).toHaveAttribute("href", locale === "nl" ? "/" : `/${locale}`);
      },
    );

    it("keeps the landing page and the text pages as they are", async () => {
      goOffline();
      renderAt("/en");
      expect(await screen.findByRole("heading", { name: "Home page" })).toBeInTheDocument();
      expect(
        screen.queryByRole("heading", { name: "This page isn't available offline" }),
      ).not.toBeInTheDocument();
    });

    it("shows the page itself while online", async () => {
      renderAt("/en/privacy");
      expect(
        await screen.findByRole("heading", { level: 1, name: "Inner page" }),
      ).toBeInTheDocument();
      expect(
        screen.queryByRole("heading", { name: "This page isn't available offline" }),
      ).not.toBeInTheDocument();
    });
  });
});
