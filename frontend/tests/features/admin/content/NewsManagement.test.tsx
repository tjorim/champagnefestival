import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw/http";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import NewsManagement from "@/features/admin/content/NewsManagement";
import { jsonResponse } from "@/mocks/response";
import { server } from "@/mocks/server";
import { setLocale } from "@/paraglide/runtime";
import type { NewsItemCreate, NewsItemOut, NewsItemUpdate } from "@/api-types";
import { createTestQueryClientWrapper } from "../../../utils/queryClient";

const IMAGE = `/uploads/news/${"a".repeat(32)}-${"b".repeat(64)}.jpg`;

const published: NewsItemOut = {
  id: "news-1",
  title_nl: "Champagnefestival lokt duizenden bezoekers",
  title_fr: null,
  title_en: "Champagne festival draws thousands",
  outlet: "Het Nieuwsblad",
  published_on: "2025-03-10",
  url: "https://www.nieuwsblad.example/a",
  excerpt_nl: "Een weekend vol bubbels.",
  excerpt_fr: null,
  excerpt_en: null,
  image: IMAGE,
  published: true,
  created_at: "2025-03-11T09:00:00Z",
  updated_at: "2025-03-11T09:00:00Z",
};
const draft: NewsItemOut = {
  ...published,
  id: "news-2",
  title_nl: "Kleine producenten schitteren",
  title_en: null,
  outlet: "De Standaard",
  published_on: "2024-03-12",
  excerpt_nl: null,
  image: null,
  published: false,
};

let items: NewsItemOut[];
let calls: { method: string; path: string; body?: unknown }[];

beforeEach(() => {
  setLocale("en", { reload: false });
  items = [published, draft];
  calls = [];
  server.use(
    http.get("/api/news", () => jsonResponse<NewsItemOut[]>(items)),
    http.post("/api/news", async ({ request }) => {
      const body = (await request.json()) as NewsItemCreate;
      calls.push({ method: "POST", path: "/api/news", body });
      const created: NewsItemOut = {
        ...draft,
        id: "news-3",
        ...body,
        title_fr: body.title_fr ?? null,
        title_en: body.title_en ?? null,
        excerpt_nl: body.excerpt_nl ?? null,
        excerpt_fr: body.excerpt_fr ?? null,
        excerpt_en: body.excerpt_en ?? null,
        image: null,
        published: false,
      };
      items = [created, ...items];
      return jsonResponse<NewsItemOut>(created, { status: 201 });
    }),
    http.put("/api/news/:id", async ({ params, request }) => {
      const body = (await request.json()) as NewsItemUpdate;
      calls.push({ method: "PUT", path: `/api/news/${String(params.id)}`, body });
      items = items.map((item) =>
        item.id === params.id ? ({ ...item, ...body } as NewsItemOut) : item,
      );
      return jsonResponse<NewsItemOut>(items.find((item) => item.id === params.id)!);
    }),
    http.post("/api/news/:id/image", async ({ params, request }) => {
      const file = (await request.formData()).get("file");
      calls.push({
        method: "POST",
        path: `/api/news/${String(params.id)}/image`,
        body: file instanceof File ? file.name : file,
      });
      items = items.map((item) => (item.id === params.id ? { ...item, image: IMAGE } : item));
      return jsonResponse<NewsItemOut>(items.find((item) => item.id === params.id)!);
    }),
    http.delete("/api/news/:id/image", ({ params }) => {
      calls.push({ method: "DELETE", path: `/api/news/${String(params.id)}/image` });
      items = items.map((item) => (item.id === params.id ? { ...item, image: null } : item));
      return jsonResponse<NewsItemOut>(items.find((item) => item.id === params.id)!);
    }),
    http.delete("/api/news/:id", ({ params }) => {
      calls.push({ method: "DELETE", path: `/api/news/${String(params.id)}` });
      items = items.filter((item) => item.id !== params.id);
      return new HttpResponse(null, { status: 204 });
    }),
  );
});

afterEach(() => cleanup());

function mount() {
  render(<NewsManagement />, { wrapper: createTestQueryClientWrapper() });
}

async function fillRequired(dialog: HTMLElement) {
  fireEvent.change(within(dialog).getByLabelText("Title (Dutch)"), {
    target: { value: "Nieuw artikel" },
  });
  fireEvent.change(within(dialog).getByLabelText("Outlet (newspaper or website)"), {
    target: { value: "Knack" },
  });
  fireEvent.change(within(dialog).getByLabelText("Date of the article"), {
    target: { value: "2025-06-01" },
  });
  fireEvent.change(within(dialog).getByLabelText("Link to the article"), {
    target: { value: "https://www.knack.example/artikel" },
  });
}

describe("NewsManagement", () => {
  it("lists the mentions newest first with their state, outlet, date and translations", async () => {
    mount();
    expect(
      await screen.findByText("Champagnefestival lokt duizenden bezoekers"),
    ).toBeInTheDocument();
    const rows = screen.getAllByRole("row");
    expect(rows).toHaveLength(2);
    expect(within(rows[0]!).queryByText("Unpublished")).not.toBeInTheDocument();
    expect(within(rows[0]!).getByText(/Het Nieuwsblad/)).toBeInTheDocument();
    expect(within(rows[0]!).getByText("EN")).toHaveAttribute("data-variant", "success");
    expect(within(rows[0]!).getByText("FR")).toHaveAttribute("data-variant", "outline");
    expect(within(rows[1]!).getByText("Unpublished")).toBeInTheDocument();
    // A thumbnail only for the item that has an image.
    expect(rows[0]!.querySelector("img")).toHaveAttribute("src", IMAGE);
    expect(rows[1]!.querySelector("img")).toBeNull();
    // Unpublished rows are marked with a badge, not dimmed: dimmed text fails the colour contrast check.
    expect(rows[1]!.className).not.toMatch(/opacity-/);
  });

  it("publishes and unpublishes with the one Publish / Unpublish control, sending only the flag", async () => {
    mount();
    await screen.findByText("Kleine producenten schitteren");

    fireEvent.click(screen.getByRole("button", { name: "Publish: Kleine producenten schitteren" }));
    await waitFor(() =>
      expect(calls).toEqual([
        { method: "PUT", path: "/api/news/news-2", body: { published: true } },
      ]),
    );
    fireEvent.click(
      await screen.findByRole("button", { name: "Unpublish: Kleine producenten schitteren" }),
    );
    await waitFor(() => expect(calls).toHaveLength(2));
    expect(calls[1]).toEqual({
      method: "PUT",
      path: "/api/news/news-2",
      body: { published: false },
    });
  });

  it("adds a mention as a draft with its image uploaded after it is saved", async () => {
    mount();
    await screen.findByText("Kleine producenten schitteren");
    fireEvent.click(screen.getByRole("button", { name: "Add press mention" }));
    const dialog = await screen.findByRole("dialog");
    await fillRequired(dialog);
    fireEvent.change(within(dialog).getByLabelText("Excerpt (Dutch, optional)"), {
      target: { value: "  Een citaat  " },
    });
    fireEvent.change(within(dialog).getByLabelText("Image (optional)"), {
      target: { files: [new File(["x"], "clipping.png", { type: "image/png" })] },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() => expect(calls).toHaveLength(2));
    expect(calls[0]).toEqual({
      method: "POST",
      path: "/api/news",
      body: {
        title_nl: "Nieuw artikel",
        title_fr: null,
        title_en: null,
        outlet: "Knack",
        published_on: "2025-06-01",
        url: "https://www.knack.example/artikel",
        excerpt_nl: "Een citaat",
        excerpt_fr: null,
        excerpt_en: null,
      },
    });
    expect(calls[1]).toEqual({
      method: "POST",
      path: "/api/news/news-3/image",
      body: "clipping.png",
    });
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it.each([
    ["Title (Dutch)", "Enter a Dutch title."],
    ["Outlet (newspaper or website)", "Enter the outlet."],
    ["Date of the article", "Choose the date of the article."],
    ["Link to the article", "Enter the link to the article."],
  ])("requires %s before saving", async (label, message) => {
    mount();
    await screen.findByText("Kleine producenten schitteren");
    fireEvent.click(screen.getByRole("button", { name: "Add press mention" }));
    const dialog = await screen.findByRole("dialog");
    await fillRequired(dialog);
    fireEvent.change(within(dialog).getByLabelText(label), { target: { value: "" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await within(dialog).findByText(message)).toBeInTheDocument();
    expect(calls).toEqual([]);
  });

  it.each(["javascript:alert(1)", "data:text/html,x", "ftp://example.com/a", "example.com"])(
    "does not send %s as the address",
    async (address) => {
      mount();
      await screen.findByText("Kleine producenten schitteren");
      fireEvent.click(screen.getByRole("button", { name: "Add press mention" }));
      const dialog = await screen.findByRole("dialog");
      await fillRequired(dialog);
      fireEvent.change(within(dialog).getByLabelText("Link to the article"), {
        target: { value: address },
      });
      fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
      expect(
        await within(dialog).findByText(
          "Enter a valid web address that starts with http:// or https://.",
        ),
      ).toBeInTheDocument();
      expect(calls).toEqual([]);
    },
  );

  it("edits a mention, clears a blank translation and changes the date", async () => {
    mount();
    await screen.findByText("Kleine producenten schitteren");
    fireEvent.click(
      screen.getByRole("button", { name: "Edit Champagnefestival lokt duizenden bezoekers" }),
    );
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByLabelText("Title (English)")).toHaveValue(
      "Champagne festival draws thousands",
    );
    fireEvent.change(within(dialog).getByLabelText("Title (English)"), { target: { value: " " } });
    fireEvent.change(within(dialog).getByLabelText("Date of the article"), {
      target: { value: "2026-01-02" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toMatchObject({
      method: "PUT",
      path: "/api/news/news-1",
      body: { title_en: null, published_on: "2026-01-02", title_nl: published.title_nl },
    });
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("removes a stored image only when the form is saved", async () => {
    mount();
    await screen.findByText("Kleine producenten schitteren");
    fireEvent.click(
      screen.getByRole("button", { name: "Edit Champagnefestival lokt duizenden bezoekers" }),
    );
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Remove image" }));
    expect(within(dialog).getByText("The image is removed when you save.")).toBeInTheDocument();
    expect(calls).toEqual([]);
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls).toHaveLength(2));
    expect(calls[1]).toEqual({ method: "DELETE", path: "/api/news/news-1/image" });
  });

  it("keeps the saved mention when its image is refused and explains why in the current language", async () => {
    server.use(
      http.post("/api/news/:id/image", () =>
        HttpResponse.json(
          /* Fixture exception: a rejected upload. */ {
            detail: "The image must be at least 240 x 120 pixels.",
            code: "news_image_shape",
          },
          { status: 422 },
        ),
      ),
    );
    mount();
    await screen.findByText("Kleine producenten schitteren");
    fireEvent.click(screen.getByRole("button", { name: "Add press mention" }));
    const dialog = await screen.findByRole("dialog");
    await fillRequired(dialog);
    fireEvent.change(within(dialog).getByLabelText("Image (optional)"), {
      target: { files: [new File(["x"], "tiny.png", { type: "image/png" })] },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));

    const alert = await within(dialog).findByText(/The press mention was saved, but its image/);
    expect(alert).toHaveTextContent("at least 240 × 120 pixels");
    expect(screen.queryByText(/must be at least 240 x 120/)).not.toBeInTheDocument();
    // The dialog now edits the saved mention: saving again updates it instead of adding a second one.
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.filter((call) => call.method === "PUT")).toHaveLength(1));
    expect(
      calls.filter((call) => call.method === "POST" && call.path === "/api/news"),
    ).toHaveLength(1);
  });

  it("deletes after confirming", async () => {
    mount();
    await screen.findByText("Kleine producenten schitteren");
    fireEvent.click(screen.getByRole("button", { name: "Delete Kleine producenten schitteren" }));
    const confirm = await screen.findByRole("alertdialog");
    expect(confirm).toHaveTextContent("Delete “Kleine producenten schitteren”?");
    fireEvent.click(within(confirm).getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(calls).toEqual([{ method: "DELETE", path: "/api/news/news-2" }]));
    await waitFor(() =>
      expect(screen.queryByText("Kleine producenten schitteren")).not.toBeInTheDocument(),
    );
  });

  it("shows the empty state and a translated load error", async () => {
    items = [];
    mount();
    expect(await screen.findByText("No press mentions yet.")).toBeInTheDocument();
    cleanup();
    server.use(
      http.get("/api/news", () =>
        HttpResponse.json(
          /* Fixture exception: a failing API response. */ { detail: "boom" },
          { status: 500 },
        ),
      ),
    );
    mount();
    expect(await screen.findByText(/Loading failed|Failed to load|could not/i)).toBeInTheDocument();
    expect(screen.queryByText("boom")).not.toBeInTheDocument();
  });
});
