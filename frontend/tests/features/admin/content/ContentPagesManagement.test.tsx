import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw/http";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import ContentPagesManagement from "@/features/admin/content/ContentPagesManagement";
import { jsonResponse } from "@/mocks/response";
import { server } from "@/mocks/server";
import { setLocale } from "@/paraglide/runtime";
import type { ContentPageOut, ContentPageUpdate, PolicyRenderOut } from "@/api-types";
import { createTestQueryClientWrapper } from "../../../utils/queryClient";

const history: ContentPageOut = {
  key: "history",
  title_nl: "Geschiedenis",
  title_fr: "Histoire",
  title_en: "History",
  body_nl: "",
  body_fr: null,
  body_en: null,
  published: false,
  created_at: "2026-12-01T09:00:00Z",
  updated_at: "2026-12-01T09:00:00Z",
};
const practical: ContentPageOut = {
  ...history,
  key: "practical-information",
  title_nl: "Praktische informatie",
  title_fr: null,
  title_en: "Practical information",
  body_nl: "Zo kom je er.",
  body_en: "How to get here.",
  published: true,
};

let pages: ContentPageOut[];
let updates: { key: string; body: ContentPageUpdate }[];

beforeEach(() => {
  setLocale("en", { reload: false });
  pages = [history, practical];
  updates = [];
  server.use(
    http.get("/api/content-pages", () => jsonResponse<ContentPageOut[]>(pages)),
    http.put("/api/content-pages/:key", async ({ params, request }) => {
      const body = (await request.json()) as ContentPageUpdate;
      updates.push({ key: String(params.key), body });
      const patch = Object.fromEntries(
        Object.entries(body).filter(([, value]) => value !== undefined),
      ) as Partial<ContentPageOut>;
      pages = pages.map((page) => (page.key === params.key ? { ...page, ...patch } : page));
      return jsonResponse<ContentPageOut>(pages.find((page) => page.key === params.key)!);
    }),
    http.post("/api/policies/render", async ({ request }) => {
      const { markdown } = (await request.json()) as { markdown: string };
      return jsonResponse<PolicyRenderOut>({ html: `<p>rendered: ${markdown}</p>` });
    }),
  );
});

afterEach(() => cleanup());

function mount() {
  render(<ContentPagesManagement />, { wrapper: createTestQueryClientWrapper() });
}

describe("ContentPagesManagement", () => {
  it("lists the pages with their state, translations and path", async () => {
    mount();

    expect(await screen.findByText("Geschiedenis")).toBeInTheDocument();
    const rows = screen.getAllByRole("row");
    // The draft is marked Unpublished and its path is not a link; the published page links to its path.
    expect(within(rows[0]!).getByText("Unpublished")).toBeInTheDocument();
    expect(within(rows[0]!).getByText("/geschiedenis").closest("a")).toBeNull();
    expect(within(rows[1]!).queryByText("Unpublished")).not.toBeInTheDocument();
    expect(within(rows[1]!).getByRole("link", { name: "/praktisch" })).toBeInTheDocument();
    expect(within(rows[1]!).getByText("NL")).toHaveAttribute("data-variant", "success");
    expect(within(rows[1]!).getByText("FR")).toHaveAttribute("data-variant", "outline");
    expect(within(rows[1]!).getByText("EN")).toHaveAttribute("data-variant", "success");
  });

  it("publishes and unpublishes with the one Publish / Unpublish control, sending only the flag", async () => {
    mount();
    await screen.findByText("Geschiedenis");

    fireEvent.click(screen.getByRole("button", { name: "Unpublish: Praktische informatie" }));
    await waitFor(() =>
      expect(updates).toEqual([{ key: "practical-information", body: { published: false } }]),
    );
    expect(
      await screen.findByRole("button", { name: "Publish: Praktische informatie" }),
    ).toBeInTheDocument();
  });

  it("explains in the current language why a page without Dutch text cannot be published", async () => {
    server.use(
      http.put("/api/content-pages/:key", () =>
        HttpResponse.json(
          /* Fixture exception: a failing API response. */ {
            detail: "A published page requires Dutch text.",
            code: "content_page_body_required",
          },
          { status: 400 },
        ),
      ),
    );
    mount();
    await screen.findByText("Geschiedenis");

    fireEvent.click(screen.getByRole("button", { name: "Publish: Geschiedenis" }));

    expect(
      await screen.findByText(
        "A published page needs Dutch text. Add the text or unpublish the page.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText(/requires Dutch text/)).not.toBeInTheDocument();
  });

  it("edits the text per language, previews it with the public renderer and clears a blank translation", async () => {
    mount();
    await screen.findByText("Geschiedenis");

    fireEvent.click(screen.getByRole("button", { name: "Edit Geschiedenis" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Text (Dutch)"), {
      target: { value: "Het begon in 2019." },
    });
    expect(await within(dialog).findByText("rendered: Het begon in 2019.")).toBeInTheDocument();

    fireEvent.click(within(dialog).getByRole("button", { name: "FR" }));
    expect(within(dialog).getByLabelText("Title (French)")).toHaveValue("Histoire");
    fireEvent.change(within(dialog).getByLabelText("Title (French)"), { target: { value: " " } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() => expect(updates).toHaveLength(1));
    expect(updates[0]).toEqual({
      key: "history",
      body: {
        title_nl: "Geschiedenis",
        title_fr: null,
        title_en: "History",
        body_nl: "Het begon in 2019.",
        body_fr: null,
        body_en: null,
      },
    });
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("never shows the rendering of another language while the new one loads", async () => {
    pages = [{ ...history, body_nl: "Nederlands", body_fr: "Français" }, practical];
    mount();
    await screen.findByText("Geschiedenis");
    fireEvent.click(screen.getByRole("button", { name: "Edit Geschiedenis" }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText("rendered: Nederlands")).toBeInTheDocument();

    fireEvent.click(within(dialog).getByRole("button", { name: "FR" }));

    expect(within(dialog).queryByText("rendered: Nederlands")).not.toBeInTheDocument();
    expect(await within(dialog).findByText("rendered: Français")).toBeInTheDocument();
  });

  it("keeps the first line's indentation and drops the blank lines around the text", async () => {
    mount();
    await screen.findByText("Geschiedenis");
    fireEvent.click(screen.getByRole("button", { name: "Edit Geschiedenis" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Text (Dutch)"), {
      target: { value: "\n\n    code\n\nmore\n\n" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(updates).toHaveLength(1));
    expect(updates[0]!.body.body_nl).toBe("    code\n\nmore");
  });

  it("requires a Dutch title before saving", async () => {
    mount();
    await screen.findByText("Geschiedenis");
    fireEvent.click(screen.getByRole("button", { name: "Edit Geschiedenis" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Title (Dutch)"), { target: { value: " " } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));

    expect(await within(dialog).findByText("Enter a Dutch title.")).toBeInTheDocument();
    expect(updates).toEqual([]);
  });
});
