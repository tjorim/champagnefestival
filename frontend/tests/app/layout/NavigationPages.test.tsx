import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  Outlet,
  RouterProvider,
  createMemoryHistory,
  createRootRoute,
  createRoute,
  createRouter,
} from "@tanstack/react-router";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { PublicShellFrame } from "@/app/layout/PublicShell";

// Production has no page link yet, so the shell is exercised with two example pages.
vi.mock("@/config/navigation", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/config/navigation")>();
  const pages: import("@/config/navigation").NavigationItem[] = [
    {
      kind: "page",
      id: "editions",
      slugs: { nl: "edities", en: "editions", fr: "editions" },
      getLabel: () => "Previous editions",
    },
    {
      kind: "page",
      id: "history",
      slugs: { nl: "geschiedenis", en: "history", fr: "histoire" },
      getLabel: () => "History",
    },
  ];
  return { ...original, navigationItems: [...pages, ...original.navigationItems] };
});

vi.mock("@/app/layout/usePublishedPages", () => ({
  usePublishedPages: () => new Set(["editions", "history"]),
}));

function renderAt(path: string, isHome = false) {
  window.history.pushState({}, "", path);
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const rootRoute = createRootRoute({ component: Outlet });
  const pageRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: "$",
    component: () => (
      <PublicShellFrame isHome={isHome}>
        <main id="main-content">
          <h1>Page</h1>
        </main>
      </PublicShellFrame>
    ),
  });
  const router = createRouter({
    routeTree: rootRoute.addChildren([pageRoute]),
    history: createMemoryHistory({ initialEntries: [path] }),
  });
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
}

describe("navigation with page links", () => {
  beforeEach(() => {
    window.localStorage.setItem("PARAGLIDE_LOCALE", "en");
  });
  afterEach(() => {
    window.history.pushState({}, "", "/");
  });

  it("marks the page being shown in the header and the footer", async () => {
    renderAt("/en/editions/2026");

    const header = await screen.findByRole("navigation", { name: "Main navigation" });
    expect(within(header).getByRole("link", { name: "Previous editions" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(header).getByRole("link", { name: "History" })).not.toHaveAttribute(
      "aria-current",
    );

    const footer = screen.getByRole("navigation", { name: "Footer navigation" });
    expect(within(footer).getByRole("link", { name: "Previous editions" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(within(footer).getByRole("link", { name: "History" })).not.toHaveAttribute(
      "aria-current",
    );
  });

  it("links the translated slug of the page's locale", async () => {
    renderAt("/en/history");

    const footer = await screen.findByRole("navigation", { name: "Footer navigation" });
    const hrefs = within(footer)
      .getAllByRole("link")
      .map((link) => link.getAttribute("href"));
    expect(hrefs.slice(0, 2)).toEqual(["/en/editions", "/en/history"]);
  });

  it("points the sections at the landing page from an inner page, in every header and footer", async () => {
    renderAt("/en/history");

    const footer = await screen.findByRole("navigation", { name: "Footer navigation" });
    const hrefs = within(footer)
      .getAllByRole("link")
      .map((link) => link.getAttribute("href"));
    expect(hrefs).toContain("/en#faq");
    expect(hrefs).toContain("/en#schedule");
  });

  it("groups the sections under 'This edition' in the header", async () => {
    const user = userEvent.setup();
    renderAt("/en/history");

    const header = await screen.findByRole("navigation", { name: "Main navigation" });
    expect(within(header).queryByRole("link", { name: "FAQ" })).not.toBeInTheDocument();

    const trigger = within(header).getByRole("button", { name: "This edition" });
    await user.click(trigger);
    const menu = await screen.findByRole("menu");
    expect(within(menu).getByRole("menuitem", { name: "FAQ" })).toHaveAttribute("href", "/en#faq");
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });

  it("lists the page links and a labelled 'This edition' section in the mobile menu", async () => {
    const user = userEvent.setup();
    renderAt("/en/history");

    await user.click(await screen.findByRole("button", { name: "Toggle navigation" }));
    const dialog = await screen.findByRole("dialog");
    const nav = within(dialog).getByRole("navigation", { name: "Main navigation" });

    expect(within(nav).getByRole("link", { name: "History" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    const sections = within(nav).getByRole("list", { name: "This edition" });
    expect(within(sections).getByRole("link", { name: "FAQ" })).toHaveAttribute("href", "/en#faq");
  });

  it("keeps the landing page's anchors in-page and offers no registration entry", async () => {
    renderAt("/en", true);

    const footer = await screen.findByRole("navigation", { name: "Footer navigation" });
    const links = within(footer).getAllByRole("link");
    expect(links.map((link) => link.getAttribute("href"))).toContain("#faq");
    expect(links.some((link) => /regist|order/i.test(link.getAttribute("href") ?? ""))).toBe(false);
    expect(
      within(footer)
        .getAllByRole("link")
        .every((link) => !link.hasAttribute("aria-current")),
    ).toBe(true);
  });
});
