import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw/http";
import { beforeEach, describe, expect, it } from "vitest";
import PastEditionsPage from "@/features/past-editions/PastEditionsPage";
import { PastEditionContent } from "@/features/past-editions/PastEditionPage";
import { jsonResponse } from "@/mocks/response";
import { server } from "@/mocks/server";
import type {
  EditionItemOut,
  PastEditionOut,
  PastEditionSummaryOut,
  PhotoAlbumPublicOut,
} from "@/api-types";
import { createTestQueryClient } from "../../utils/queryClient";

const hero = `/uploads/editions/${"a".repeat(32)}-${"b".repeat(64)}.jpg`;

const summary: PastEditionSummaryOut = {
  id: "march-2025",
  year: 2025,
  month: "march",
  edition_type: "festival",
  start_date: "2025-03-07",
  end_date: "2025-03-09",
  venue: { name: "Casino", address: "Zeedijk 1", city: "Bredene", country: "Belgium" },
  flyer_image: null,
  hero_image: hero,
};

function organization(id: number, name: string, tier: EditionItemOut["sponsor_tier"]) {
  return {
    id,
    name,
    image: `/images/${id}.png`,
    website: id === 2 ? "javascript:alert(1)" : `https://example.test/${id}`,
    type: tier ? "sponsor" : "producer",
    sponsor_tier: tier,
    description_nl: null,
    description_fr: null,
    description_en: null,
  } satisfies EditionItemOut;
}

const detail: PastEditionOut = {
  ...summary,
  share_image: null,
  dates: ["2025-03-07", "2025-03-08"],
  events: [
    {
      id: "e1",
      date: "2025-03-07",
      start_time: "18:00",
      end_time: "22:00",
      title: "Opening tasting",
      description: "An evening of champagne.",
    },
    {
      id: "e2",
      date: "2025-03-08",
      start_time: "10:00",
      end_time: null,
      title: "Masterclass",
      description: "",
    },
  ],
  producers: [organization(1, "Ayala", null), organization(2, "Unsafe link", null)],
  sponsors: [organization(3, "Main Sponsor", "main"), organization(4, "Friend", null)],
  co_organizer: { ...organization(5, "Partner vzw", null), type: "producer" },
};

function mount(node: React.ReactNode) {
  render(<QueryClientProvider client={createTestQueryClient()}>{node}</QueryClientProvider>);
}

beforeEach(() => window.localStorage.setItem("PARAGLIDE_LOCALE", "en"));

describe("the archive list", () => {
  it("links each edition by its translated name with dates and venue, and no registration", async () => {
    server.use(
      http.get("/api/editions/past", () => jsonResponse<PastEditionSummaryOut[]>([summary])),
    );
    mount(<PastEditionsPage />);

    const link = await screen.findByRole("link", { name: /Champagnefestival March 2025/ });
    expect(link).toHaveAttribute("href", "/en/editions/march-2025");
    expect(within(link).getByText("Casino, Bredene")).toBeVisible();
    expect(within(link).getByText(/7.+9 March 2025/)).toBeVisible();
    expect(screen.queryByText(/register|book|ticket/i)).not.toBeInTheDocument();
  });

  it("says so when nothing is public and when the list cannot be loaded", async () => {
    server.use(http.get("/api/editions/past", () => jsonResponse<PastEditionSummaryOut[]>([])));
    mount(<PastEditionsPage />);
    expect(await screen.findByText("There are no previous editions to show yet.")).toBeVisible();
  });

  it("shows a translated message, never the error's own text", async () => {
    server.use(
      http.get("/api/editions/past", () =>
        HttpResponse.json(
          /* Fixture exception: a failing API response. */ { detail: "boom" },
          { status: 500 },
        ),
      ),
    );
    mount(<PastEditionsPage />);
    expect(await screen.findByText("The previous editions could not be loaded.")).toBeVisible();
    expect(screen.queryByText(/boom|500/)).not.toBeInTheDocument();
  });
});

describe("one archived edition", () => {
  it("shows the venue, the programme by day, the producers and the sponsors by level", () => {
    mount(<PastEditionContent edition={detail} />);

    expect(screen.getByText(/Zeedijk 1/)).toBeVisible();
    expect(screen.getByRole("heading", { level: 2, name: "Schedule" })).toBeVisible();
    expect(screen.getByRole("heading", { level: 3, name: /Friday 7 March/ })).toBeVisible();
    expect(screen.getByText("Opening tasting")).toBeVisible();
    expect(screen.getByText("An evening of champagne.")).toBeVisible();
    expect(screen.getByText("Masterclass")).toBeVisible();

    expect(screen.getByRole("heading", { level: 2, name: "Champagne Producers" })).toBeVisible();
    expect(screen.getByAltText("Ayala").closest("a")).toHaveAttribute(
      "href",
      "https://example.test/1",
    );
    // A website that is not a web address is shown as a logo, never as a link.
    expect(screen.getByAltText("Unsafe link").closest("a")).toBeNull();

    expect(screen.getByRole("heading", { level: 3, name: "Main sponsors" })).toBeVisible();
    expect(screen.getByAltText("Main Sponsor")).toBeVisible();
    expect(screen.getByAltText("Friend")).toBeVisible();
    expect(screen.getByText("In collaboration with Partner vzw")).toBeVisible();
    expect(screen.getByRole("link", { name: "All previous editions" })).toHaveAttribute(
      "href",
      "/en/editions",
    );
  });

  it("offers no registration or booking anywhere", () => {
    mount(<PastEditionContent edition={detail} />);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(screen.queryByText(/register|book now|reserve|tickets?/i)).not.toBeInTheDocument();
  });
});

describe("the photo albums of an archived edition", () => {
  const album = (id: string, edition_id: string, title: string, photo_count: number) =>
    ({
      id,
      title,
      description: "",
      edition_id,
      edition_year: 2025,
      edition_month: "march",
      edition_type: "festival",
      edition_archived: true,
      photo_count,
      cover: { id: "p", alt: "", caption: "", width: 480, height: 320, renditions: [] },
      updated_at: "2026-12-01T09:00:00Z",
    }) satisfies PhotoAlbumPublicOut;

  it("links the public albums of this edition, and only those", async () => {
    server.use(
      http.get("/api/photo-albums/published", () =>
        jsonResponse<PhotoAlbumPublicOut[]>([
          album("album_1", "march-2025", "Opening night", 12),
          album("album_2", "march-2025", "Saturday", 1),
          album("album_3", "march-2024", "Another year", 5),
        ]),
      ),
    );
    mount(<PastEditionContent edition={detail} />);
    const heading = await screen.findByRole("heading", { level: 2, name: "Photos" });
    const section = heading.closest("section")!;
    const links = within(section).getAllByRole("link");
    expect(links.map((link) => link.textContent)).toEqual(["Opening night", "Saturday"]);
    expect(links[0]).toHaveAttribute("href", "/en/photos/album_1");
    expect(within(section).getByText("(12 photos)")).toBeVisible();
    expect(within(section).getByText("(1 photo)")).toBeVisible();
    expect(screen.queryByText("Another year")).not.toBeInTheDocument();
  });

  it("shows no photos section while the edition has no public album", async () => {
    server.use(
      http.get("/api/photo-albums/published", () =>
        jsonResponse<PhotoAlbumPublicOut[]>([album("album_3", "march-2024", "Another year", 5)]),
      ),
    );
    mount(<PastEditionContent edition={detail} />);
    await screen.findByText("Opening tasting");
    expect(screen.queryByRole("heading", { name: "Photos" })).not.toBeInTheDocument();
  });
});
