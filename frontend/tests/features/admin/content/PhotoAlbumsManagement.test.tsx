import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw/http";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import PhotoAlbumsManagement from "@/features/admin/content/PhotoAlbumsManagement";
import { PIXEL_WEBP } from "@/mocks/data/pixel";
import { jsonResponse } from "@/mocks/response";
import { server } from "@/mocks/server";
import { setLocale } from "@/paraglide/runtime";
import type {
  AlbumPhotoOut,
  AlbumPhotoUpdate,
  PhotoAlbumCreate,
  PhotoAlbumDetailOut,
  PhotoAlbumOut,
  PhotoAlbumUpdate,
  PhotoStorageOut,
} from "@/api-types";
import { selectAdminOption } from "../../../utils/adminSelect";
import { createTestQueryClientWrapper } from "../../../utils/queryClient";

const EDITION = "march-2027";

function photo(id: number, position: number, alt: string | null): AlbumPhotoOut {
  return {
    id: `photo-${id}`,
    album_id: "album-1",
    position,
    alt_nl: alt,
    alt_fr: null,
    alt_en: null,
    caption_nl: null,
    caption_fr: null,
    caption_en: null,
    width: 1920,
    height: 1280,
    size_bytes: 100_000,
    thumbnail_url: `/api/photo-albums/photos/photo-${id}/480.webp`,
    created_at: "2026-12-01T09:00:00Z",
  };
}

const opening: PhotoAlbumOut = {
  id: "album-1",
  edition_id: EDITION,
  title_nl: "Openingsavond",
  title_fr: null,
  title_en: "Opening night",
  description_nl: null,
  description_fr: null,
  description_en: null,
  published: true,
  edition_published: true,
  photo_count: 2,
  size_bytes: 200_000,
  created_at: "2026-12-01T09:00:00Z",
  updated_at: "2026-12-01T09:00:00Z",
};
const saturday: PhotoAlbumOut = {
  ...opening,
  id: "album-2",
  title_nl: "Zaterdag",
  title_en: null,
  published: false,
  photo_count: 0,
  size_bytes: 0,
};
const hidden: PhotoAlbumOut = {
  ...opening,
  id: "album-3",
  title_nl: "Verborgen",
  edition_published: false,
};

let albums: PhotoAlbumOut[];
let photos: AlbumPhotoOut[];
let calls: { method: string; path: string; body?: unknown }[];
let uploadOutcome: (name: string, attempt: number) => Response;
let attempts: Map<string, number>;

const detail = (album: PhotoAlbumOut): PhotoAlbumDetailOut => ({
  ...album,
  photos: album.id === "album-1" ? photos : [],
});

beforeEach(() => {
  setLocale("en", { reload: false });
  albums = [opening, saturday, hidden];
  photos = [photo(1, 0, "A glass"), photo(2, 1, null)];
  calls = [];
  attempts = new Map();
  uploadOutcome = (name) =>
    jsonResponse<AlbumPhotoOut>(photo(Number(name.replace(/\D/g, "")) || 9, 2, null), {
      status: 201,
    });
  const storage: PhotoStorageOut = {
    max_photo_bytes: 1024 * 1024,
    edition_budget_bytes: 1024 * 1024 * 1024,
    editions: [{ edition_id: EDITION, used_bytes: 200_000 }],
  };
  server.use(
    http.get("/api/photo-albums", () => jsonResponse<PhotoAlbumOut[]>(albums)),
    http.get("/api/photo-albums/storage", () => jsonResponse<PhotoStorageOut>(storage)),
    http.get(
      "/api/photo-albums/photos/:photo/:file",
      () => new HttpResponse(PIXEL_WEBP, { headers: { "Content-Type": "image/webp" } }),
    ),
    http.get("/api/photo-albums/:id", ({ params }) =>
      jsonResponse<PhotoAlbumDetailOut>(detail(albums.find((album) => album.id === params.id)!)),
    ),
    http.post("/api/photo-albums", async ({ request }) => {
      const body = (await request.json()) as PhotoAlbumCreate;
      calls.push({ method: "POST", path: "/api/photo-albums", body });
      const created: PhotoAlbumOut = {
        ...saturday,
        id: "album-4",
        ...body,
        title_fr: body.title_fr ?? null,
        title_en: body.title_en ?? null,
        description_nl: body.description_nl ?? null,
        description_fr: body.description_fr ?? null,
        description_en: body.description_en ?? null,
      };
      albums = [...albums, created];
      return jsonResponse<PhotoAlbumDetailOut>({ ...created, photos: [] }, { status: 201 });
    }),
    http.put("/api/photo-albums/:id", async ({ params, request }) => {
      const body = (await request.json()) as PhotoAlbumUpdate;
      calls.push({ method: "PUT", path: `/api/photo-albums/${String(params.id)}`, body });
      albums = albums.map((album) =>
        album.id === params.id ? ({ ...album, ...body } as PhotoAlbumOut) : album,
      );
      return jsonResponse<PhotoAlbumDetailOut>(detail(albums.find((a) => a.id === params.id)!));
    }),
    http.delete("/api/photo-albums/:id", ({ params }) => {
      calls.push({ method: "DELETE", path: `/api/photo-albums/${String(params.id)}` });
      albums = albums.filter((album) => album.id !== params.id);
      return new HttpResponse(null, { status: 204 });
    }),
    http.post("/api/photo-albums/:id/photos/reorder", async ({ request }) => {
      const body = (await request.json()) as { ordered_ids: string[] };
      calls.push({ method: "POST", path: "/api/photo-albums/album-1/photos/reorder", body });
      photos = body.ordered_ids.map(
        (id, position) => ({ ...photos.find((p) => p.id === id)!, position }) as AlbumPhotoOut,
      );
      return jsonResponse<PhotoAlbumDetailOut>(detail(opening));
    }),
    http.post("/api/photo-albums/:id/photos", async ({ params, request }) => {
      const file = (await request.formData()).get("file") as File;
      const attempt = (attempts.get(file.name) ?? 0) + 1;
      attempts.set(file.name, attempt);
      calls.push({
        method: "POST",
        path: `/api/photo-albums/${String(params.id)}/photos`,
        body: file.name,
      });
      return uploadOutcome(file.name, attempt);
    }),
    http.put("/api/photo-albums/:id/photos/:photo", async ({ params, request }) => {
      const body = (await request.json()) as AlbumPhotoUpdate;
      calls.push({
        method: "PUT",
        path: `/api/photo-albums/${String(params.id)}/photos/${String(params.photo)}`,
        body,
      });
      photos = photos.map((p) =>
        p.id === params.photo ? ({ ...p, ...body } as AlbumPhotoOut) : p,
      );
      return jsonResponse<AlbumPhotoOut>(photos.find((p) => p.id === params.photo)!);
    }),
    http.delete("/api/photo-albums/:id/photos/:photo", ({ params }) => {
      calls.push({
        method: "DELETE",
        path: `/api/photo-albums/${String(params.id)}/photos/${String(params.photo)}`,
      });
      photos = photos.filter((p) => p.id !== params.photo);
      return new HttpResponse(null, { status: 204 });
    }),
  );
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

/** The thumbnails load once their tile is near the viewport; here every tile is. */
class ImmediateObserver {
  private readonly callback: IntersectionObserverCallback;
  constructor(callback: IntersectionObserverCallback) {
    this.callback = callback;
  }
  observe(target: Element) {
    this.callback(
      [{ isIntersecting: true, target } as IntersectionObserverEntry],
      this as unknown as IntersectionObserver,
    );
  }
  disconnect() {}
  unobserve() {}
}

function mount() {
  render(<PhotoAlbumsManagement />, { wrapper: createTestQueryClientWrapper() });
}

async function openPhotos(name = "Openingsavond") {
  mount();
  await screen.findByText(name);
  fireEvent.click(screen.getByRole("button", { name: `Photos of ${name}` }));
  return await screen.findByRole("region", { name: `Photos of ${name}` });
}

describe("PhotoAlbumsManagement: the albums", () => {
  it("lists the albums with their edition, count, size, state and translations", async () => {
    mount();
    expect(await screen.findByText("Openingsavond")).toBeInTheDocument();
    const rows = screen.getAllByRole("row");
    expect(rows).toHaveLength(3);
    expect(
      within(rows[0]!).getByText(/Champagnefestival · March 2027 · 2 photos · 195\.3 KB/),
    ).toBeInTheDocument();
    expect(within(rows[0]!).queryByText("Unpublished")).not.toBeInTheDocument();
    expect(within(rows[0]!).getByText("EN")).toHaveAttribute("data-variant", "success");
    expect(within(rows[0]!).getByText("FR")).toHaveAttribute("data-variant", "outline");
    expect(within(rows[1]!).getByText("Unpublished")).toBeInTheDocument();
    expect(within(rows[1]!).getByText("No photos")).toBeInTheDocument();
    expect(within(rows[2]!).getByText("Edition not published")).toBeInTheDocument();
    // Unpublished rows are marked with a badge, not dimmed: dimmed text fails the colour contrast check.
    expect(rows[1]!.className).not.toMatch(/opacity-/);
  });

  it("publishes and unpublishes with the one control, sending only the flag, and cannot publish an empty album", async () => {
    mount();
    await screen.findByText("Zaterdag");
    expect(screen.getByRole("button", { name: "Publish: Zaterdag" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Unpublish: Openingsavond" }));
    await waitFor(() =>
      expect(calls).toEqual([
        { method: "PUT", path: "/api/photo-albums/album-1", body: { published: false } },
      ]),
    );
    fireEvent.click(await screen.findByRole("button", { name: "Publish: Openingsavond" }));
    await waitFor(() => expect(calls).toHaveLength(2));
    expect(calls[1]).toEqual({
      method: "PUT",
      path: "/api/photo-albums/album-1",
      body: { published: true },
    });
  });

  it("adds an album to an edition as a draft and opens its photos", async () => {
    mount();
    await screen.findByText("Zaterdag");
    fireEvent.click(screen.getByRole("button", { name: "Add album" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Title (Dutch)"), {
      target: { value: "  Zondag  " },
    });
    fireEvent.change(within(dialog).getByLabelText("Description (Dutch)"), {
      target: { value: "De laatste dag" },
    });
    // The edition is chosen from the list of editions.
    await selectAdminOption(within(dialog).getByRole("combobox", { name: "Edition" }), EDITION);
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toEqual({
      method: "POST",
      path: "/api/photo-albums",
      body: {
        edition_id: EDITION,
        title_nl: "Zondag",
        title_fr: null,
        title_en: null,
        description_nl: "De laatste dag",
        description_fr: null,
        description_en: null,
      },
    });
    expect(await screen.findByRole("region", { name: "Photos of Zondag" })).toBeInTheDocument();
  });

  it("needs a Dutch title and an edition before saving", async () => {
    mount();
    await screen.findByText("Zaterdag");
    fireEvent.click(screen.getByRole("button", { name: "Add album" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await within(dialog).findByText("Enter a Dutch title.")).toBeInTheDocument();
    fireEvent.change(within(dialog).getByLabelText("Title (Dutch)"), {
      target: { value: "Zondag" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await within(dialog).findByText("Choose an edition.")).toBeInTheDocument();
    expect(calls).toEqual([]);
  });

  it("edits an album, clears a blank translation and cannot change its edition", async () => {
    mount();
    await screen.findByText("Zaterdag");
    fireEvent.click(screen.getByRole("button", { name: "Edit Openingsavond" }));
    const dialog = await screen.findByRole("dialog");
    expect(
      within(dialog).getByText("The edition of an album can no longer be changed."),
    ).toBeInTheDocument();
    expect(within(dialog).getByRole("combobox", { name: "Edition" })).toBeDisabled();
    fireEvent.change(within(dialog).getByLabelText("Title (English)"), { target: { value: " " } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toMatchObject({
      method: "PUT",
      path: "/api/photo-albums/album-1",
      body: { title_en: null, title_nl: "Openingsavond" },
    });
    expect(calls[0]!.body).not.toHaveProperty("edition_id");
  });

  it("shows a translated reason when saving is refused, never the server's text", async () => {
    server.use(
      http.put("/api/photo-albums/:id", () =>
        HttpResponse.json(
          /* Fixture exception: a refused update. */ {
            detail: "Upload a photo before publishing this album.",
            code: "photo_album_empty",
          },
          { status: 400 },
        ),
      ),
    );
    mount();
    await screen.findByText("Zaterdag");
    fireEvent.click(screen.getByRole("button", { name: "Unpublish: Openingsavond" }));
    expect(
      await screen.findByText("Upload at least one photo before publishing this album."),
    ).toBeInTheDocument();
    expect(
      screen.queryByText("Upload a photo before publishing this album."),
    ).not.toBeInTheDocument();
  });

  it("deletes after confirming", async () => {
    mount();
    await screen.findByText("Zaterdag");
    fireEvent.click(screen.getByRole("button", { name: "Delete Zaterdag" }));
    const confirm = await screen.findByRole("alertdialog");
    expect(confirm).toHaveTextContent(
      'The album "Zaterdag" and all its photos will be deleted permanently.',
    );
    fireEvent.click(within(confirm).getByRole("button", { name: "Delete" }));
    await waitFor(() =>
      expect(calls).toEqual([{ method: "DELETE", path: "/api/photo-albums/album-2" }]),
    );
    await waitFor(() => expect(screen.queryByText("Zaterdag")).not.toBeInTheDocument());
  });

  it("shows the empty state and a translated load error", async () => {
    albums = [];
    mount();
    expect(await screen.findByText("No albums yet.")).toBeInTheDocument();
    cleanup();
    server.use(
      http.get("/api/photo-albums", () =>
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

describe("PhotoAlbumsManagement: the photos of an album", () => {
  it("shows the photos in order with the cover, the missing alt text and what the edition has used", async () => {
    vi.stubGlobal("IntersectionObserver", ImmediateObserver);
    const panel = await openPhotos();
    expect(await within(panel).findByText("Photo 1")).toBeInTheDocument();
    const tiles = within(panel).getAllByRole("listitem");
    expect(within(tiles[0]!).getByText("Cover")).toBeInTheDocument();
    expect(within(tiles[0]!).queryByText("No alt text")).not.toBeInTheDocument();
    expect(within(tiles[1]!).getByText("No alt text")).toBeInTheDocument();
    expect(
      within(panel).getByText(
        "195.3 KB of 1 GB used by this edition's photos. At most 1 MB per photo.",
      ),
    ).toBeInTheDocument();
    // The thumbnails come through the admin route with the session, so they show up as images.
    await waitFor(() => expect(panel.querySelectorAll("img")).toHaveLength(2));
    expect(panel.querySelector("img")!.getAttribute("src")).toMatch(/^data:image\/webp/);
  });

  it("uploads several photos one request each and reports a result per file", async () => {
    uploadOutcome = (name) =>
      name === "bad.png"
        ? HttpResponse.json(
            /* Fixture exception: a refused upload. */ { detail: "x", code: "photo_invalid" },
            { status: 400 },
          )
        : name === "again.jpg"
          ? jsonResponse<AlbumPhotoOut>(photo(7, 2, null), { status: 200 })
          : jsonResponse<AlbumPhotoOut>(photo(8, 2, null), { status: 201 });
    const panel = await openPhotos();
    await within(panel).findByText("Photo 1");
    fireEvent.change(within(panel).getByLabelText("Add photos"), {
      target: {
        files: [
          new File(["a"], "new.jpg", { type: "image/jpeg" }),
          new File(["b"], "bad.png", { type: "image/png" }),
          new File(["c"], "again.jpg", { type: "image/jpeg" }),
        ],
      },
    });
    const results = await within(panel).findByRole("region", { name: "Result per file" });
    await waitFor(() =>
      expect(within(results).getByRole("status")).toHaveTextContent("2 of 3 uploaded, 1 failed."),
    );
    const rows = within(results).getAllByRole("listitem");
    expect(within(rows[0]!).getByText("Uploaded")).toBeInTheDocument();
    expect(within(rows[1]!).getByText("Failed")).toBeInTheDocument();
    expect(
      within(rows[1]!).getByText(/damaged, empty or animated/), // the translated reason, not "x"
    ).toBeInTheDocument();
    expect(within(rows[2]!).getByText("Already in this album")).toBeInTheDocument();
    expect(
      calls
        .filter((call) => call.method === "POST")
        .map((call) => call.body)
        .sort(),
    ).toEqual(["again.jpg", "bad.png", "new.jpg"]);
  });

  it("tries a failed file again by itself, which is safe because the same bytes are the same photo", async () => {
    uploadOutcome = (_name, attempt) =>
      attempt === 1
        ? HttpResponse.json(
            /* Fixture exception: an upload that failed on the way. */ { detail: "boom" },
            { status: 503 },
          )
        : jsonResponse<AlbumPhotoOut>(photo(8, 2, null), { status: 200 });
    const panel = await openPhotos();
    await within(panel).findByText("Photo 1");
    fireEvent.change(within(panel).getByLabelText("Add photos"), {
      target: { files: [new File(["a"], "flaky.jpg", { type: "image/jpeg" })] },
    });
    const retry = await within(panel).findByRole("button", { name: "Try again: flaky.jpg" });
    expect(within(panel).getByText("Failed")).toBeInTheDocument();
    fireEvent.click(retry);
    expect(await within(panel).findByText("Already in this album")).toBeInTheDocument();
    expect(calls.filter((call) => call.method === "POST")).toHaveLength(2);
    fireEvent.click(within(panel).getByRole("button", { name: "Clear finished uploads" }));
    expect(within(panel).queryByText("flaky.jpg")).not.toBeInTheDocument();
  });

  it("does not send a file that is over the server's limit", async () => {
    const panel = await openPhotos();
    await within(panel).findByText("Photo 1");
    const big = new File(["x"], "huge.jpg", { type: "image/jpeg" });
    Object.defineProperty(big, "size", { value: 5 * 1024 * 1024 });
    fireEvent.change(within(panel).getByLabelText("Add photos"), { target: { files: [big] } });
    expect(await within(panel).findByText(/The photo is too large/)).toBeInTheDocument();
    expect(calls).toEqual([]);
  });

  it("explains a refusal because the edition's budget is used up", async () => {
    uploadOutcome = () =>
      HttpResponse.json(
        /* Fixture exception: an upload over the edition's budget. */ {
          detail: "budget",
          code: "photo_edition_budget_exceeded",
        },
        { status: 413 },
      );
    const panel = await openPhotos();
    await within(panel).findByText("Photo 1");
    fireEvent.change(within(panel).getByLabelText("Add photos"), {
      target: { files: [new File(["a"], "one.jpg", { type: "image/jpeg" })] },
    });
    expect(
      await within(panel).findByText(/already use all the space they are allowed/),
    ).toBeInTheDocument();
  });

  it("moves a photo by sending the complete new order in one request", async () => {
    const panel = await openPhotos();
    await within(panel).findByText("Photo 1");
    expect(within(panel).getByRole("button", { name: "Move photo 1 earlier" })).toHaveAttribute(
      "disabled",
    );
    fireEvent.click(within(panel).getByRole("button", { name: "Move photo 2 earlier" }));
    await waitFor(() =>
      expect(calls).toEqual([
        {
          method: "POST",
          path: "/api/photo-albums/album-1/photos/reorder",
          body: { ordered_ids: ["photo-2", "photo-1"] },
        },
      ]),
    );
  });

  it("edits the alt texts and captions per language and clears a blank one", async () => {
    const panel = await openPhotos();
    await within(panel).findByText("Photo 1");
    fireEvent.click(within(panel).getByRole("button", { name: "Edit the texts of photo 1" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByLabelText("Alt text (Dutch)")).toHaveValue("A glass");
    fireEvent.change(within(dialog).getByLabelText("Alt text (Dutch)"), {
      target: { value: "Een glas" },
    });
    fireEvent.change(within(dialog).getByLabelText("Alt text (English)"), {
      target: { value: "A glass" },
    });
    fireEvent.change(within(dialog).getByLabelText("Caption (French)"), {
      target: { value: "Santé" },
    });
    fireEvent.change(within(dialog).getByLabelText("Caption (Dutch)"), { target: { value: "  " } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0]).toEqual({
      method: "PUT",
      path: "/api/photo-albums/album-1/photos/photo-1",
      body: {
        alt_nl: "Een glas",
        alt_fr: null,
        alt_en: "A glass",
        caption_nl: null,
        caption_fr: "Santé",
        caption_en: null,
      },
    });
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("deletes a photo after confirming", async () => {
    const panel = await openPhotos();
    await within(panel).findByText("Photo 1");
    fireEvent.click(within(panel).getByRole("button", { name: "Delete photo 2" }));
    const confirm = await screen.findByRole("alertdialog");
    fireEvent.click(within(confirm).getByRole("button", { name: "Delete" }));
    await waitFor(() =>
      expect(calls).toEqual([
        { method: "DELETE", path: "/api/photo-albums/album-1/photos/photo-2" },
      ]),
    );
  });

  it("closes the panel", async () => {
    const panel = await openPhotos();
    fireEvent.click(within(panel).getByRole("button", { name: "Close photos" }));
    await waitFor(() =>
      expect(screen.queryByRole("region", { name: /Photos of/ })).not.toBeInTheDocument(),
    );
  });
});
