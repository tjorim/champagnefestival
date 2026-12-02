import { QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw/http";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import PressKitPage from "@/features/press-kit/PressKitPage";
import { PressKitRoute } from "@/features/press-kit/PressKitRoute";
import { jsonResponse } from "@/mocks/response";
import { server } from "@/mocks/server";
import { setLocale } from "@/paraglide/runtime";
import type { ContentPagePublicOut, PressKitItemPublicOut } from "@/api-types";
import { createTestQueryClient } from "../../utils/queryClient";

const items: PressKitItemPublicOut[] = [
  {
    id: "press_1",
    title: "Champagnefestival logo",
    description: "The logo in colour.",
    file_type: "image/png",
    file_size: 1536,
    download_url: "/api/press-kit/press_1/download",
  },
  {
    id: "press_2",
    title: "Press release",
    description: "",
    file_type: "application/pdf",
    file_size: 3 * 1024 * 1024,
    download_url: "/api/press-kit/press_2/download",
  },
  {
    id: "press_3",
    title: "Unsafe",
    description: "",
    file_type: "application/zip",
    file_size: 10,
    download_url: "https://evil.example/download",
  },
];

const intro: ContentPagePublicOut = {
  key: "press",
  title: "Press kit",
  locale: "en",
  html: "<p>Welcome to the <strong>press kit</strong>.</p>",
  updated_at: "2026-12-01T09:00:00Z",
};

function mount(ui: React.ReactNode = <PressKitPage />) {
  render(<QueryClientProvider client={createTestQueryClient()}>{ui}</QueryClientProvider>);
}

function noIntro() {
  return http.get("/api/content-pages/published/press", () =>
    HttpResponse.json(
      /* Fixture exception: an unpublished page is a 404. */ {
        detail: "x",
        code: "content_page_not_found",
      },
      { status: 404 },
    ),
  );
}

beforeEach(() => {
  setLocale("en", { reload: false });
  server.use(
    http.get("/api/press-kit/published", () => jsonResponse<PressKitItemPublicOut[]>(items)),
    http.get("/api/content-pages/published/press", () => jsonResponse<ContentPagePublicOut>(intro)),
  );
});
afterEach(() => cleanup());

describe("the press kit page", () => {
  it("shows the managed introduction, then the downloads in order with their type and size", async () => {
    mount();
    expect(await screen.findByText("press kit", { selector: "strong" })).toBeInTheDocument();
    const list = await screen.findByRole("list");
    const rows = within(list).getAllByRole("listitem");
    expect(rows).toHaveLength(3);
    expect(within(rows[0]!).getByRole("heading", { level: 3 })).toHaveTextContent(
      "Champagnefestival logo",
    );
    expect(within(rows[0]!).getByText("The logo in colour.")).toBeInTheDocument();
    expect(within(rows[0]!).getByText("Image · 1.5 KB")).toBeInTheDocument();
    expect(within(rows[1]!).getByText("PDF · 3 MB")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Downloads" })).toBeInTheDocument();
  });

  it("links each file to the guarded download route, with a name that tells which file", async () => {
    mount();
    const link = await screen.findByRole("link", {
      name: "Download Champagnefestival logo (Image, 1.5 KB)",
    });
    expect(link).toHaveAttribute("href", "/api/press-kit/press_1/download");
    expect(link).toHaveAttribute("download");
    expect(link).not.toHaveAttribute("target");
  });

  it("never links a download address that is not the guarded route", async () => {
    mount();
    await screen.findByText("Unsafe");
    expect(screen.getAllByRole("link", { name: /^Download/ })).toHaveLength(2);
    expect(document.querySelector('a[href*="evil.example"]')).toBeNull();
  });

  it("has a contact link to the landing page's contact section and no registration action", async () => {
    mount();
    const contact = await screen.findByRole("link", { name: "Press enquiries? Get in touch." });
    expect(contact.getAttribute("href")).toMatch(/#contact$/);
    expect(
      screen.queryByRole("link", { name: /regist|book|ticket|reserv/i }),
    ).not.toBeInTheDocument();
  });

  it("shows the downloads alone while the introduction is not published", async () => {
    server.use(noIntro());
    mount();
    expect(await screen.findByText("Press release")).toBeInTheDocument();
    expect(screen.queryByText("press kit", { selector: "strong" })).not.toBeInTheDocument();
  });

  it("shows the introduction alone while no download is published", async () => {
    server.use(
      http.get("/api/press-kit/published", () => jsonResponse<PressKitItemPublicOut[]>([])),
    );
    mount();
    expect(await screen.findByText("press kit", { selector: "strong" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { level: 2 })).not.toBeInTheDocument();
  });

  it("marks an introduction that fell back to Dutch", async () => {
    server.use(
      http.get("/api/content-pages/published/press", () =>
        jsonResponse<ContentPagePublicOut>({ ...intro, locale: "nl", html: "<p>Welkom.</p>" }),
      ),
    );
    mount();
    expect((await screen.findByText("Welkom.")).closest("[lang]")).toHaveAttribute("lang", "nl");
  });

  it("says there is nothing to show when nothing is published", async () => {
    server.use(
      noIntro(),
      http.get("/api/press-kit/published", () => jsonResponse<PressKitItemPublicOut[]>([])),
    );
    mount();
    expect(await screen.findByText("There is nothing in the press kit yet.")).toBeInTheDocument();
  });

  it("asks for the current locale", async () => {
    setLocale("fr", { reload: false });
    const requests: string[] = [];
    server.use(
      http.get("/api/press-kit/published", ({ request }) => {
        requests.push(new URL(request.url).search);
        return jsonResponse<PressKitItemPublicOut[]>(items);
      }),
    );
    mount();
    await screen.findByText("Press release");
    expect(requests).toEqual(["?locale=fr"]);
    expect(screen.getByText("Image · 1,5 KB")).toBeInTheDocument();
  });

  it("shows a translated error, never the response text", async () => {
    server.use(
      http.get("/api/press-kit/published", () =>
        HttpResponse.json(
          /* Fixture exception: a failing API response. */ { detail: "boom" },
          { status: 500 },
        ),
      ),
    );
    mount();
    expect(await screen.findByText("The press kit could not be loaded.")).toBeInTheDocument();
    expect(screen.queryByText("boom")).not.toBeInTheDocument();
  });

  it("has the page header and a document title", async () => {
    mount(<PressKitRoute />);
    expect(await screen.findByRole("heading", { level: 1, name: "Press kit" })).toBeInTheDocument();
    await screen.findByText("Press release");
    expect(document.title).toBe("Press kit — Champagnefestival");
  });

  it("reads in Dutch", async () => {
    setLocale("nl", { reload: false });
    mount(<PressKitRoute />);
    expect(await screen.findByRole("heading", { level: 1, name: "Persmap" })).toBeInTheDocument();
    expect(await screen.findByText("Afbeelding · 1,5 KB")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /^Downloaden Champagnefestival logo/ }),
    ).toBeInTheDocument();
  });
});
