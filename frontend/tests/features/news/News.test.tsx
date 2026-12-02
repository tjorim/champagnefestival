import { QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw/http";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import NewsPage, { groupByYear } from "@/features/news/NewsPage";
import { NewsRoute } from "@/features/news/NewsRoute";
import { jsonResponse } from "@/mocks/response";
import { server } from "@/mocks/server";
import { setLocale } from "@/paraglide/runtime";
import type { NewsItemPublicOut } from "@/api-types";
import { createTestQueryClient } from "../../utils/queryClient";

const IMAGE = `/uploads/news/${"a".repeat(32)}-${"b".repeat(64)}.jpg`;

const items: NewsItemPublicOut[] = [
  {
    id: "n3",
    title: "Champagne festival draws thousands",
    outlet: "Het Nieuwsblad",
    published_on: "2025-03-10",
    url: "https://www.nieuwsblad.example/a?x=1&y=2",
    excerpt: "A weekend full of bubbles.",
    image: IMAGE,
  },
  {
    id: "n2",
    title: "Small producers shine",
    outlet: "De Standaard",
    published_on: "2025-01-02",
    url: "https://www.standaard.example/b",
    excerpt: "",
    image: null,
  },
  {
    id: "n1",
    title: "A first review",
    outlet: "Krant van West-Vlaanderen",
    published_on: "2024-11-30",
    url: "https://www.kvw.example/c",
    excerpt: "",
    image: "https://evil.example/tracker.jpg",
  },
];

function mount(ui: React.ReactNode = <NewsPage />) {
  render(<QueryClientProvider client={createTestQueryClient()}>{ui}</QueryClientProvider>);
}

beforeEach(() => {
  setLocale("en", { reload: false });
  server.use(http.get("/api/news/published", () => jsonResponse<NewsItemPublicOut[]>(items)));
});
afterEach(() => cleanup());

describe("groupByYear", () => {
  it("keeps the order it is given and starts a group at every new year", () => {
    expect(groupByYear(items).map((group) => [group.year, group.items.map((i) => i.id)])).toEqual([
      ["2025", ["n3", "n2"]],
      ["2024", ["n1"]],
    ]);
    expect(groupByYear([])).toEqual([]);
  });
});

describe("the In the news page", () => {
  it("lists the mentions newest first, grouped under a heading per year", async () => {
    mount();
    expect(await screen.findByRole("heading", { level: 2, name: "2025" })).toBeInTheDocument();
    const headings = screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);
    expect(headings).toEqual(["2025", "2024"]);

    const first = screen.getByRole("link", { name: /Champagne festival draws thousands/ });
    const row = first.closest("li")!;
    expect(within(row).getByText(/Het Nieuwsblad/)).toBeInTheDocument();
    expect(within(row).getByText("10 March 2025", { exact: false })).toBeInTheDocument();
    expect(within(row).getByText("A weekend full of bubbles.")).toBeInTheDocument();
    expect(row.querySelector("time")).toHaveAttribute("datetime", "2025-03-10");
    const order = screen.getAllByRole("link").map((link) => link.textContent);
    expect(order[0]).toMatch(/Champagne festival/);
    expect(order[1]).toMatch(/Small producers/);
    expect(order[2]).toMatch(/A first review/);
  });

  it("opens each article on the publisher's site in a new tab with a safe rel", async () => {
    mount();
    const link = await screen.findByRole("link", { name: /Champagne festival draws thousands/ });
    expect(link).toHaveAttribute("href", "https://www.nieuwsblad.example/a?x=1&y=2");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(link).toHaveAccessibleName("Champagne festival draws thousands (opens in a new tab)");
    for (const anchor of screen.getAllByRole("link")) {
      expect(anchor).toHaveAttribute("rel", "noopener noreferrer");
    }
  });

  it("shows only a managed image, as decoration, and ignores any other address", async () => {
    mount();
    await screen.findByRole("heading", { level: 2, name: "2025" });
    const images = document.querySelectorAll("img");
    expect(images).toHaveLength(1);
    expect(images[0]).toHaveAttribute("src", IMAGE);
    expect(images[0]).toHaveAttribute("alt", "");
    // The first entry's image is the page's LCP candidate: eager, with a reserved box.
    expect(images[0]).toHaveAttribute("loading", "eager");
  });

  it("never links an address that is not http(s), whatever the API sent", async () => {
    server.use(
      http.get("/api/news/published", () =>
        jsonResponse<NewsItemPublicOut[]>([
          { ...items[1]!, id: "bad", title: "Unsafe", url: "javascript:alert(1)" },
        ]),
      ),
    );
    mount();
    expect(await screen.findByText("Unsafe")).toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("asks for the current locale", async () => {
    setLocale("fr", { reload: false });
    const requests: string[] = [];
    server.use(
      http.get("/api/news/published", ({ request }) => {
        requests.push(new URL(request.url).search);
        return jsonResponse<NewsItemPublicOut[]>(items);
      }),
    );
    mount();
    await screen.findByRole("heading", { level: 2, name: "2025" });
    expect(requests).toEqual(["?locale=fr"]);
  });

  it("says there is nothing to show while nothing is published", async () => {
    server.use(http.get("/api/news/published", () => jsonResponse<NewsItemPublicOut[]>([])));
    mount();
    expect(await screen.findByText("There are no press mentions yet.")).toBeInTheDocument();
  });

  it("shows a translated error, never the response text", async () => {
    server.use(
      http.get("/api/news/published", () =>
        HttpResponse.json(
          /* Fixture exception: a failing API response. */ { detail: "boom" },
          { status: 500 },
        ),
      ),
    );
    mount();
    expect(await screen.findByText("The press mentions could not be loaded.")).toBeInTheDocument();
    expect(screen.queryByText("boom")).not.toBeInTheDocument();
  });

  it("has the page header, a document title and no registration action", async () => {
    mount(<NewsRoute />);
    expect(
      await screen.findByRole("heading", { level: 1, name: "In the news" }),
    ).toBeInTheDocument();
    await screen.findByRole("heading", { level: 2, name: "2025" });
    expect(document.title).toBe("In the news — Champagnefestival");
    expect(
      screen.queryByRole("link", { name: /regist|book|ticket|reserv/i }),
    ).not.toBeInTheDocument();
  });

  it("reads in Dutch", async () => {
    setLocale("nl", { reload: false });
    mount(<NewsRoute />);
    expect(
      await screen.findByRole("heading", { level: 1, name: "In de pers" }),
    ).toBeInTheDocument();
    expect(await screen.findByText("10 maart 2025", { exact: false })).toBeInTheDocument();
  });
});
