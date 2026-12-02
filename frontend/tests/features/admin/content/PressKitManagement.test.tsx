import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw/http";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import PressKitManagement from "@/features/admin/content/PressKitManagement";
import { jsonResponse } from "@/mocks/response";
import { server } from "@/mocks/server";
import { setLocale } from "@/paraglide/runtime";
import type { PressKitItemCreate, PressKitItemOut, PressKitItemUpdate } from "@/api-types";
import { createTestQueryClientWrapper } from "../../../utils/queryClient";

const logo: PressKitItemOut = {
  id: "press-1",
  title_nl: "Logo Champagnefestival",
  title_fr: null,
  title_en: "Champagnefestival logo",
  description_nl: "Het logo in kleur.",
  description_fr: null,
  description_en: null,
  file_type: "image/png",
  file_size: 1536,
  position: 0,
  published: true,
  created_at: "2026-12-01T09:00:00Z",
  updated_at: "2026-12-01T09:00:00Z",
};
const release: PressKitItemOut = {
  ...logo,
  id: "press-2",
  title_nl: "Persbericht",
  title_en: null,
  description_nl: null,
  file_type: null,
  file_size: null,
  position: 1,
  published: false,
};
const brochure: PressKitItemOut = {
  ...logo,
  id: "press-3",
  title_nl: "Brochure",
  title_en: null,
  file_type: "application/pdf",
  file_size: 3 * 1024 * 1024,
  position: 2,
  published: false,
};

let items: PressKitItemOut[];
let calls: { method: string; path: string; body?: unknown }[];

beforeEach(() => {
  setLocale("en", { reload: false });
  items = [logo, release, brochure];
  calls = [];
  server.use(
    http.get("/api/press-kit", () => jsonResponse<PressKitItemOut[]>(items)),
    http.post("/api/press-kit/reorder", async ({ request }) => {
      const body = (await request.json()) as { ordered_ids: string[] };
      calls.push({ method: "POST", path: "/api/press-kit/reorder", body });
      items = body.ordered_ids.map(
        (id, position) =>
          ({ ...items.find((item) => item.id === id)!, position }) as PressKitItemOut,
      );
      return jsonResponse<PressKitItemOut[]>(items);
    }),
    http.post("/api/press-kit", async ({ request }) => {
      const body = (await request.json()) as PressKitItemCreate;
      calls.push({ method: "POST", path: "/api/press-kit", body });
      const created: PressKitItemOut = {
        ...release,
        id: "press-4",
        ...body,
        title_fr: body.title_fr ?? null,
        title_en: body.title_en ?? null,
        description_nl: body.description_nl ?? null,
        description_fr: body.description_fr ?? null,
        description_en: body.description_en ?? null,
        position: 3,
      };
      items = [...items, created];
      return jsonResponse<PressKitItemOut>(created, { status: 201 });
    }),
    http.put("/api/press-kit/:id", async ({ params, request }) => {
      const body = (await request.json()) as PressKitItemUpdate;
      calls.push({ method: "PUT", path: `/api/press-kit/${String(params.id)}`, body });
      items = items.map((item) =>
        item.id === params.id ? ({ ...item, ...body } as PressKitItemOut) : item,
      );
      return jsonResponse<PressKitItemOut>(items.find((item) => item.id === params.id)!);
    }),
    http.post("/api/press-kit/:id/file", async ({ params, request }) => {
      const file = (await request.formData()).get("file");
      calls.push({
        method: "POST",
        path: `/api/press-kit/${String(params.id)}/file`,
        body: file instanceof File ? file.name : file,
      });
      items = items.map((item) =>
        item.id === params.id ? { ...item, file_type: "application/pdf", file_size: 2048 } : item,
      );
      return jsonResponse<PressKitItemOut>(items.find((item) => item.id === params.id)!);
    }),
    http.get("/api/press-kit/:id/file", ({ params }) => {
      calls.push({ method: "GET", path: `/api/press-kit/${String(params.id)}/file` });
      return new HttpResponse("data", {
        headers: {
          "Content-Type": "image/png",
          "Content-Disposition": 'attachment; filename="logo.png"',
        },
      });
    }),
    http.delete("/api/press-kit/:id", ({ params }) => {
      calls.push({ method: "DELETE", path: `/api/press-kit/${String(params.id)}` });
      items = items.filter((item) => item.id !== params.id);
      return new HttpResponse(null, { status: 204 });
    }),
  );
});

afterEach(() => cleanup());

function mount() {
  render(<PressKitManagement />, { wrapper: createTestQueryClientWrapper() });
}

describe("PressKitManagement", () => {
  it("lists the downloads in order with their state, file and translations", async () => {
    mount();
    expect(await screen.findByText("Logo Champagnefestival")).toBeInTheDocument();
    const rows = screen.getAllByRole("row");
    expect(
      rows.map((row) => row.querySelector(".font-semibold")?.textContent?.slice(0, 8)),
    ).toEqual(["Logo Cha", "Persberi", "Brochure"]);
    expect(within(rows[0]!).getByText("Image · 1.5 KB")).toBeInTheDocument();
    expect(within(rows[0]!).queryByText("Unpublished")).not.toBeInTheDocument();
    expect(within(rows[0]!).getByText("EN")).toHaveAttribute("data-variant", "success");
    expect(within(rows[1]!).getByText("Unpublished")).toBeInTheDocument();
    expect(within(rows[1]!).getByText("No file")).toBeInTheDocument();
    expect(within(rows[2]!).getByText("PDF · 3 MB")).toBeInTheDocument();
    // Unpublished rows are marked with a badge, not dimmed: dimmed text fails the colour contrast check.
    expect(rows[1]!.className).not.toMatch(/opacity-/);
  });

  it("publishes and unpublishes with the one control, sending only the flag, and cannot publish without a file", async () => {
    mount();
    await screen.findByText("Brochure");
    expect(screen.getByRole("button", { name: "Publish: Persbericht" })).toBeDisabled();

    fireEvent.click(screen.getByRole("button", { name: "Publish: Brochure" }));
    await waitFor(() =>
      expect(calls).toEqual([
        { method: "PUT", path: "/api/press-kit/press-3", body: { published: true } },
      ]),
    );
    fireEvent.click(await screen.findByRole("button", { name: "Unpublish: Brochure" }));
    await waitFor(() => expect(calls).toHaveLength(2));
    expect(calls[1]).toEqual({
      method: "PUT",
      path: "/api/press-kit/press-3",
      body: { published: false },
    });
  });

  it("moves a download with the arrows by sending the complete new order in one request", async () => {
    mount();
    await screen.findByText("Brochure");
    fireEvent.click(screen.getByRole("button", { name: "Move “Brochure” up" }));
    await waitFor(() =>
      expect(calls).toEqual([
        {
          method: "POST",
          path: "/api/press-kit/reorder",
          body: { ordered_ids: ["press-1", "press-3", "press-2"] },
        },
      ]),
    );
    await waitFor(() =>
      expect(
        screen
          .getAllByRole("row")
          .map((row) => row.querySelector(".font-semibold")?.textContent?.slice(0, 5)),
      ).toEqual(["Logo ", "Brochu", "Persb"].map((text) => text.slice(0, 5))),
    );
  });

  it("cannot move the first item up or the last item down", async () => {
    mount();
    await screen.findByText("Brochure");
    expect(screen.getByRole("button", { name: "Move “Logo Champagnefestival” up" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Move “Brochure” down" })).toBeDisabled();
  });

  it("adds a download as a draft with its file uploaded after it is saved", async () => {
    mount();
    await screen.findByText("Brochure");
    fireEvent.click(screen.getByRole("button", { name: "Add download" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Title (Dutch)"), {
      target: { value: "  Foto's  " },
    });
    fireEvent.change(within(dialog).getByLabelText("Description (Dutch, optional)"), {
      target: { value: "Hoge resolutie" },
    });
    fireEvent.change(within(dialog).getByLabelText("File"), {
      target: { files: [new File(["x"], "foto.zip", { type: "application/zip" })] },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() => expect(calls).toHaveLength(2));
    expect(calls[0]).toEqual({
      method: "POST",
      path: "/api/press-kit",
      body: {
        title_nl: "Foto's",
        title_fr: null,
        title_en: null,
        description_nl: "Hoge resolutie",
        description_fr: null,
        description_en: null,
      },
    });
    expect(calls[1]).toEqual({
      method: "POST",
      path: "/api/press-kit/press-4/file",
      body: "foto.zip",
    });
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("requires a Dutch title before saving", async () => {
    mount();
    await screen.findByText("Brochure");
    fireEvent.click(screen.getByRole("button", { name: "Add download" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await within(dialog).findByText("Enter a Dutch title.")).toBeInTheDocument();
    expect(calls).toEqual([]);
  });

  it("edits a download, clears a blank translation and replaces its file", async () => {
    mount();
    await screen.findByText("Brochure");
    fireEvent.click(screen.getByRole("button", { name: "Edit Logo Champagnefestival" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Current file: Image, 1.5 KB.")).toBeInTheDocument();
    expect(within(dialog).getByLabelText("Title (English)")).toHaveValue("Champagnefestival logo");
    fireEvent.change(within(dialog).getByLabelText("Title (English)"), { target: { value: " " } });
    fireEvent.change(within(dialog).getByLabelText("File"), {
      target: { files: [new File(["x"], "nieuw.pdf", { type: "application/pdf" })] },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() => expect(calls).toHaveLength(2));
    expect(calls[0]).toMatchObject({
      method: "PUT",
      path: "/api/press-kit/press-1",
      body: { title_en: null, title_nl: logo.title_nl },
    });
    expect(calls[1]).toEqual({
      method: "POST",
      path: "/api/press-kit/press-1/file",
      body: "nieuw.pdf",
    });
  });

  it("keeps the saved download when its file is refused and explains why in the current language", async () => {
    server.use(
      http.post("/api/press-kit/:id/file", () =>
        HttpResponse.json(
          /* Fixture exception: a rejected upload. */ {
            detail: "Upload a PNG, JPEG or WebP image, a PDF or a ZIP file.",
            code: "press_kit_file_unsupported_type",
          },
          { status: 415 },
        ),
      ),
    );
    mount();
    await screen.findByText("Brochure");
    fireEvent.click(screen.getByRole("button", { name: "Add download" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Title (Dutch)"), {
      target: { value: "Script" },
    });
    fireEvent.change(within(dialog).getByLabelText("File"), {
      target: { files: [new File(["x"], "evil.svg", { type: "image/svg+xml" })] },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));

    const alert = await within(dialog).findByText(/The download was saved, but its file/);
    expect(alert).toHaveTextContent("Use a PNG, JPEG or WebP image, a PDF or a ZIP file.");
    expect(screen.queryByText(/Upload a PNG, JPEG or WebP image, a PDF/)).not.toBeInTheDocument();
    // The dialog now edits the saved item: saving again updates it instead of adding a second one.
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.filter((call) => call.method === "PUT")).toHaveLength(1));
    expect(
      calls.filter((call) => call.method === "POST" && call.path === "/api/press-kit"),
    ).toHaveLength(1);
  });

  it("downloads the file of any item, published or not, to check it, and only offers it when there is one", async () => {
    // The browser would navigate to the blob: address; the test only checks what was requested.
    const spies = [
      vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:press-kit"),
      vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {}),
      vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {}),
    ];
    mount();
    await screen.findByText("Brochure");
    expect(
      screen.queryByRole("button", { name: "Download Persbericht to check it" }),
    ).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Download Brochure to check it" }));
    await waitFor(() =>
      expect(calls).toEqual([{ method: "GET", path: "/api/press-kit/press-3/file" }]),
    );
    for (const spy of spies) spy.mockRestore();
  });

  it("deletes after confirming", async () => {
    mount();
    await screen.findByText("Brochure");
    fireEvent.click(screen.getByRole("button", { name: "Delete Persbericht" }));
    const confirm = await screen.findByRole("alertdialog");
    expect(confirm).toHaveTextContent("Delete “Persbericht”?");
    fireEvent.click(within(confirm).getByRole("button", { name: "Delete" }));
    await waitFor(() =>
      expect(calls).toEqual([{ method: "DELETE", path: "/api/press-kit/press-2" }]),
    );
    await waitFor(() => expect(screen.queryByText("Persbericht")).not.toBeInTheDocument());
  });

  it("shows the empty state and a translated load error", async () => {
    items = [];
    mount();
    expect(await screen.findByText("No downloads yet.")).toBeInTheDocument();
    cleanup();
    server.use(
      http.get("/api/press-kit", () =>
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
