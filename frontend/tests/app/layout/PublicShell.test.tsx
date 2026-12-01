import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Outlet, RouterProvider } from "@tanstack/react-router";
import { render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { createAppRouter } from "@/app/router";
import { PublicPage } from "@/app/layout/PublicPage";
import { PublicShell, PublicShellFrame } from "@/app/layout/PublicShell";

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
});
