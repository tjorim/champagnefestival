import { QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw/http";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  HistoryRoute,
  PracticalInformationRoute,
} from "@/features/content-pages/ContentPageRoutes";
import { jsonResponse } from "@/mocks/response";
import { server } from "@/mocks/server";
import { setLocale } from "@/paraglide/runtime";
import type { ContentPagePublicOut } from "@/api-types";
import { createTestQueryClient } from "../../utils/queryClient";

const history: ContentPagePublicOut = {
  key: "history",
  title: "History",
  locale: "en",
  html: '<h2>How it began</h2><p>In <a href="https://example.com" rel="noopener noreferrer nofollow">2019</a>.</p>',
  updated_at: "2026-12-01T09:00:00Z",
};

function mount(ui: React.ReactNode) {
  render(<QueryClientProvider client={createTestQueryClient()}>{ui}</QueryClientProvider>);
}

beforeEach(() => setLocale("en", { reload: false }));
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("text pages", () => {
  it("renders the title and the sanitised text of a published page in the requested locale", async () => {
    const requests: string[] = [];
    server.use(
      http.get("/api/content-pages/published/:key", ({ params, request }) => {
        requests.push(`${String(params.key)}?${new URL(request.url).searchParams}`);
        return jsonResponse<ContentPagePublicOut>(history);
      }),
    );
    mount(<HistoryRoute />);

    expect(await screen.findByRole("heading", { level: 1, name: "History" })).toBeInTheDocument();
    expect(
      await screen.findByRole("heading", { level: 2, name: "How it began" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "2019" })).toHaveAttribute(
      "href",
      "https://example.com",
    );
    expect(requests).toEqual(["history?locale=en"]);
    expect(document.title).toBe("History — Champagnefestival");
    // No registration call-to-action on a text page.
    expect(screen.queryByRole("link", { name: /regist|book|ticket/i })).not.toBeInTheDocument();
  });

  it("marks a page that fell back to Dutch with the language it is written in", async () => {
    server.use(
      http.get("/api/content-pages/published/:key", () =>
        jsonResponse<ContentPagePublicOut>({
          ...history,
          title: "Geschiedenis",
          locale: "nl",
          html: "<p>Een lange geschiedenis.</p>",
        }),
      ),
    );
    mount(<HistoryRoute />);
    expect((await screen.findByText("Een lange geschiedenis.")).parentElement).toHaveAttribute(
      "lang",
      "nl",
    );
  });

  it("says the page is not available when it is not published (404), without the server's text", async () => {
    mount(<PracticalInformationRoute />);
    expect(
      await screen.findByText("This page does not exist or has not been published yet."),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Practical information");
  });

  it("shows a translated error when the request fails", async () => {
    server.use(
      http.get("/api/content-pages/published/:key", () =>
        HttpResponse.json(
          /* Fixture exception: a failing API response. */ { detail: "boom" },
          { status: 500 },
        ),
      ),
    );
    mount(<HistoryRoute />);
    expect(await screen.findByText("The page could not be loaded.")).toBeInTheDocument();
    expect(screen.queryByText("boom")).not.toBeInTheDocument();
  });

  it("says the page needs a connection when offline and it was never saved on this device", async () => {
    vi.spyOn(window.navigator, "onLine", "get").mockReturnValue(false);
    server.use(http.get("/api/content-pages/published/:key", () => HttpResponse.error()));
    mount(<HistoryRoute />);

    expect(
      await screen.findByText(/this page hasn't been saved on this device/),
    ).toBeInTheDocument();
    expect(screen.queryByText("The page could not be loaded.")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to the home page" })).toBeInTheDocument();
  });

  it("shows the saved page offline when the service worker answers the request", async () => {
    vi.spyOn(window.navigator, "onLine", "get").mockReturnValue(false);
    server.use(
      http.get("/api/content-pages/published/:key", () =>
        jsonResponse<ContentPagePublicOut>(history),
      ),
    );
    mount(<HistoryRoute />);

    expect(
      await screen.findByRole("heading", { level: 2, name: "How it began" }),
    ).toBeInTheDocument();
    expect(screen.queryByText(/saved on this device/)).not.toBeInTheDocument();
  });
});
