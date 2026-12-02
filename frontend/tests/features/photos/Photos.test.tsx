import { QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { http, HttpResponse } from "msw/http";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import PhotosPage from "@/features/photos/PhotosPage";
import { PhotoAlbumContent, PhotoAlbumStatus } from "@/features/photos/PhotoAlbumPage";
import { PhotosRoute } from "@/features/photos/PhotosRoutes";
import { jsonResponse } from "@/mocks/response";
import { server } from "@/mocks/server";
import { setLocale } from "@/paraglide/runtime";
import type { PhotoAlbumPublicDetailOut, PhotoAlbumPublicOut, PhotoPublicOut } from "@/api-types";
import { createTestQueryClient } from "../../utils/queryClient";

function photo(id: number, alt: string, caption = ""): PhotoPublicOut {
  return {
    id: `photo_${id}`,
    alt,
    caption,
    width: 1920,
    height: 1280,
    renditions: [
      { width: 480, height: 320, url: `/api/album-photos/photo_${id}/480.webp` },
      { width: 1920, height: 1280, url: `/api/album-photos/photo_${id}/1920.webp` },
    ],
  };
}

const photos = [
  photo(1, "A glass of champagne", "Cheers"),
  photo(2, ""),
  photo(3, "Producers at their stand"),
];

const album: PhotoAlbumPublicDetailOut = {
  id: "album_1",
  title: "Opening night",
  description: "The first evening.",
  edition_id: "march-2025",
  edition_year: 2025,
  edition_month: "march",
  edition_type: "festival",
  edition_archived: true,
  photo_count: 3,
  cover: photos[0]!,
  updated_at: "2026-12-01T09:00:00Z",
  photos,
};

const { photos: _photos, ...summary } = album;

function mount(ui: React.ReactNode) {
  return render(<QueryClientProvider client={createTestQueryClient()}>{ui}</QueryClientProvider>);
}

beforeEach(() => {
  setLocale("en", { reload: false });
  server.use(
    http.get("/api/photo-albums/published", () =>
      jsonResponse<PhotoAlbumPublicOut[]>([
        summary,
        { ...summary, id: "album_2", title: "Closing", photo_count: 1 },
      ]),
    ),
    http.get("/api/photo-albums/published/:id", ({ params }) =>
      params.id === album.id
        ? jsonResponse<PhotoAlbumPublicDetailOut>(album)
        : HttpResponse.json(
            /* Fixture exception: an album that is not public is a 404. */ {
              detail: "x",
              code: "photo_album_not_found",
            },
            { status: 404 },
          ),
    ),
  );
});
afterEach(() => cleanup());

describe("the gallery page", () => {
  it("lists the albums with their cover, edition and photo count, each linking to its page", async () => {
    mount(<PhotosPage />);
    const list = await screen.findByRole("list");
    const cards = within(list).getAllByRole("listitem");
    expect(cards).toHaveLength(2);
    const link = within(cards[0]!).getByRole("link", { name: /Opening night/ });
    expect(link).toHaveAttribute("href", "/en/photos/album_1");
    expect(link).toHaveTextContent("Champagnefestival March 2025 · 3 photos");
    expect(within(cards[1]!).getByRole("link")).toHaveTextContent("1 photo");
    const cover = cards[0]!.querySelector("img")!;
    // The first cover is what the visitor sees first (the LCP candidate); the cards below it are lazy.
    expect(cover).toHaveAttribute("loading", "eager");
    expect(cover).toHaveAttribute("fetchpriority", "high");
    expect(cards[1]!.querySelector("img")).toHaveAttribute("loading", "lazy");
    expect(cover.getAttribute("srcset")).toContain("/api/album-photos/photo_1/480.webp 480w");
    expect(cover).toHaveAttribute("alt", ""); // decorative: the title names the link
  });

  it("says so while there are no albums and when the request fails", async () => {
    server.use(
      http.get("/api/photo-albums/published", () => jsonResponse<PhotoAlbumPublicOut[]>([])),
    );
    mount(<PhotosPage />);
    expect(await screen.findByText("There are no photos to show yet.")).toBeInTheDocument();
    cleanup();
    server.use(
      http.get("/api/photo-albums/published", () =>
        HttpResponse.json(
          /* Fixture exception: a failing response. */ { detail: "x" },
          { status: 500 },
        ),
      ),
    );
    mount(<PhotosPage />);
    expect(await screen.findByText("The photos could not be loaded.")).toBeInTheDocument();
  });

  it("is in the visitor's language", async () => {
    setLocale("nl", { reload: false });
    mount(<PhotosPage />);
    expect(await screen.findByText(/Champagnefestival maart 2025 · 3 foto's/)).toBeInTheDocument();
  });

  it("has no accessibility violations", async () => {
    const { container } = mount(<PhotosRoute />);
    await screen.findAllByRole("link", { name: /Opening night/ });
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe("an album page", () => {
  it("shows the description, every photo with its alt text or a numbered fallback, and the captions", async () => {
    mount(<PhotoAlbumContent album={album} />);
    expect(screen.getByText("The first evening.")).toBeInTheDocument();
    expect(screen.getAllByRole("listitem")).toHaveLength(3);
    expect(screen.getByAltText("A glass of champagne")).toBeInTheDocument();
    expect(screen.getByAltText("Photo 2 of Opening night")).toBeInTheDocument();
    expect(screen.getByText("Cheers", { selector: "figcaption" })).toBeInTheDocument();
    // The first row is above the fold on a phone (two columns), so it loads eagerly; the rest is lazy.
    expect(
      [...document.querySelectorAll("img")].map((image) => image.getAttribute("loading")),
    ).toEqual(["eager", "eager", "lazy"]);
    for (const image of document.querySelectorAll("img")) {
      expect(image.getAttribute("srcset")).toMatch(/480w, .* 1920w$/);
      expect(image.getAttribute("sizes")).toBeTruthy();
    }
  });

  it("carries the privacy note, the request-removal link and the way back on every album", async () => {
    mount(<PhotoAlbumContent album={album} />);
    expect(screen.getByText(/These photos were taken at the festival\./)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Privacy policy" })).toHaveAttribute(
      "href",
      "/en/privacy",
    );
    const removal = screen.getByRole("link", {
      name: "Are you in a photo and would you like us to remove it? Get in touch.",
    });
    expect(removal.getAttribute("href")).toMatch(/#contact$/);
    expect(screen.getByRole("link", { name: "View the edition" })).toHaveAttribute(
      "href",
      "/en/editions/march-2025",
    );
    expect(screen.getByRole("link", { name: "All albums" })).toHaveAttribute("href", "/en/photos");
  });

  it("does not link an edition that has no page of its own", async () => {
    mount(<PhotoAlbumContent album={{ ...album, edition_archived: false }} />);
    expect(screen.queryByRole("link", { name: "View the edition" })).toBeNull();
    expect(screen.getByRole("link", { name: "All albums" })).toBeInTheDocument();
  });

  it("never puts an address that is not a guarded photo route into an image", async () => {
    const hostile: PhotoPublicOut = {
      ...photo(9, "Hostile"),
      renditions: [{ width: 480, height: 320, url: "https://evil.example/480.webp" }],
    };
    mount(<PhotoAlbumContent album={{ ...album, photos: [hostile, photos[0]!] }} />);
    expect(document.querySelector('img[src*="evil.example"]')).toBeNull();
    expect(screen.getAllByRole("listitem")).toHaveLength(1);
  });

  it("says when the album is not public, is still loading or could not be loaded", async () => {
    const { rerender } = render(<PhotoAlbumStatus state="not-found" />);
    expect(screen.getByText("This album does not exist (any more).")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "All albums" })).toHaveAttribute("href", "/en/photos");
    rerender(<PhotoAlbumStatus state="error" />);
    expect(screen.getByText("The album could not be loaded.")).toBeInTheDocument();
    rerender(<PhotoAlbumStatus state="pending" />);
    expect(screen.getByRole("status")).toBeInTheDocument();
  });

  it("has no accessibility violations, with the viewer open as well", async () => {
    const user = userEvent.setup();
    const { container } = mount(<PhotoAlbumContent album={album} />);
    expect(await axe(container)).toHaveNoViolations();
    await user.click(screen.getByRole("button", { name: /A glass of champagne/ }));
    const dialog = await screen.findByRole("dialog");
    expect(await axe(dialog)).toHaveNoViolations();
  });
});

describe("the photo viewer", () => {
  async function open(index = 0) {
    const user = userEvent.setup();
    mount(<PhotoAlbumContent album={album} />);
    const tile = screen.getAllByRole("button", { name: /enlarge/ })[index]!;
    await user.click(tile);
    const dialog = await screen.findByRole("dialog", { name: "Photos of Opening night" });
    return { user, dialog, tile };
  }

  const shown = (dialog: HTMLElement) =>
    within(dialog).getByRole("img").getAttribute("alt") as string;

  it("opens a modal dialog on the clicked photo with its caption and its position", async () => {
    const { dialog } = await open(0);
    expect(shown(dialog)).toBe("A glass of champagne");
    expect(within(dialog).getByText("Cheers")).toBeInTheDocument();
    expect(within(dialog).getByText("Photo 1 of 3")).toBeInTheDocument();
    expect(dialog).toHaveAccessibleDescription(/arrow keys or swipe/);
    const image = within(dialog).getByRole("img");
    expect(image).toHaveAttribute("src", "/api/album-photos/photo_1/1920.webp");
    expect(image).toHaveAttribute("draggable", "false");
  });

  it("moves with the arrow keys, Home and End and stops at both ends", async () => {
    const { user, dialog } = await open(0);
    await user.keyboard("{ArrowRight}");
    expect(shown(dialog)).toBe("Photo 2 of Opening night");
    expect(within(dialog).getByText("Photo 2 of 3")).toBeInTheDocument();
    await user.keyboard("{ArrowRight}");
    expect(shown(dialog)).toBe("Producers at their stand");
    await user.keyboard("{ArrowRight}");
    expect(shown(dialog)).toBe("Producers at their stand"); // the last one: nothing further
    await user.keyboard("{Home}");
    expect(shown(dialog)).toBe("A glass of champagne");
    await user.keyboard("{ArrowLeft}");
    expect(shown(dialog)).toBe("A glass of champagne");
    await user.keyboard("{End}");
    expect(within(dialog).getByText("Photo 3 of 3")).toBeInTheDocument();
  });

  it("has previous and next buttons that are disabled at the ends", async () => {
    const { user, dialog } = await open(0);
    const previous = within(dialog).getByRole("button", { name: "Previous photo" });
    const next = within(dialog).getByRole("button", { name: "Next photo" });
    expect(previous).toHaveAttribute("aria-disabled", "true");
    await user.click(previous); // nothing before the first photo
    expect(shown(dialog)).toBe("A glass of champagne");
    await user.click(next);
    expect(previous).toHaveAttribute("aria-disabled", "false");
    await user.click(next);
    expect(next).toHaveAttribute("aria-disabled", "true");
    await user.click(next);
    expect(shown(dialog)).toBe("Producers at their stand");
    expect(next).toHaveFocus(); // the keys keep working: focus is never dropped at the end
  });

  it("moves with a horizontal swipe and ignores a mostly vertical one or a short one", async () => {
    const { dialog } = await open(1);
    const area = within(dialog).getByRole("img").parentElement!;
    const swipe = (from: [number, number], to: [number, number]) => {
      fireEvent.pointerDown(area, { clientX: from[0], clientY: from[1] });
      fireEvent.pointerUp(area, { clientX: to[0], clientY: to[1] });
    };
    swipe([300, 100], [100, 110]); // left: next
    await waitFor(() => expect(shown(dialog)).toBe("Producers at their stand"));
    swipe([100, 100], [300, 105]); // right: previous
    await waitFor(() => expect(shown(dialog)).toBe("Photo 2 of Opening night"));
    swipe([100, 100], [110, 100]); // too short
    swipe([100, 100], [220, 400]); // mostly vertical: a scroll, not a swipe
    expect(shown(dialog)).toBe("Photo 2 of Opening night");
  });

  it("traps focus inside, closes on Escape and gives focus back to the thumbnail", async () => {
    const { user, dialog, tile } = await open(2);
    expect(dialog.contains(document.activeElement)).toBe(true);
    for (let press = 0; press < 8; press++) {
      await user.tab();
      expect(dialog.contains(document.activeElement), `tab ${press}`).toBe(true);
    }
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(tile).toHaveFocus();
  });

  it("closes with the close button", async () => {
    const { user, dialog } = await open(0);
    await user.click(within(dialog).getByRole("button", { name: "Close" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("changes photos in place, without a slide or a fade, and drops its colour transitions for reduced motion", async () => {
    const { dialog } = await open(0);
    const classes = [dialog, ...dialog.querySelectorAll("*")]
      .map((element) => element.getAttribute("class") ?? "")
      .join(" ");
    expect(classes).not.toMatch(
      /(^|\s)(animate-|duration-|transition-(opacity|transform)|transform)/,
    );
    for (const name of ["Previous photo", "Next photo"]) {
      expect(within(dialog).getByRole("button", { name }).className).toContain(
        "motion-reduce:transition-none",
      );
    }
  });
});
