import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw/http";
import { beforeEach, describe, expect, it } from "vitest";
import ParticipantsPage from "@/features/participants/ParticipantsPage";
import { jsonResponse } from "@/mocks/response";
import { server } from "@/mocks/server";
import type { ParticipantsOut } from "@/api-types";
import { createTestQueryClient } from "../../utils/queryClient";

const overview: ParticipantsOut = {
  editions: [
    { id: "march-2025", year: 2025, month: "march", edition_type: "festival" },
    { id: "march-2024", year: 2024, month: "march", edition_type: "festival" },
  ],
  participants: [
    {
      id: 1,
      name: "Ayala",
      image: "/images/ayala.png",
      website: "https://ayala.example",
      description: "A house in Aÿ.",
      appearances: [
        { edition_id: "march-2025", role: "sponsor", sponsor_tier: "main" },
        { edition_id: "march-2024", role: "producer", sponsor_tier: null },
      ],
    },
    {
      id: 2,
      name: "Bollinger",
      image: "",
      website: "javascript:alert(1)",
      description: "",
      appearances: [{ edition_id: "march-2024", role: "producer", sponsor_tier: null }],
    },
    {
      id: 3,
      name: "Belga Spirits",
      image: "/images/belga.png",
      website: "",
      description: "",
      appearances: [{ edition_id: "march-2025", role: "sponsor", sponsor_tier: null }],
    },
  ],
};

function mount() {
  server.use(http.get("/api/editions/participants", () => jsonResponse<ParticipantsOut>(overview)));
  render(
    <QueryClientProvider client={createTestQueryClient()}>
      <ParticipantsPage />
    </QueryClientProvider>,
  );
}

async function choose(user: ReturnType<typeof userEvent.setup>, label: string, option: string) {
  await user.click(screen.getByRole("combobox", { name: label }));
  await user.click(await screen.findByRole("option", { name: option }));
}

function cards() {
  return screen.getAllByRole("heading", { level: 2 }).map((heading) => heading.textContent);
}

beforeEach(() => window.localStorage.setItem("PARAGLIDE_LOCALE", "en"));

describe("the producers and sponsors overview", () => {
  it("lists each organisation with the role of every lineup entry and links to the edition pages", async () => {
    mount();
    expect(await screen.findByRole("heading", { level: 2, name: "Ayala" })).toBeVisible();
    expect(cards()).toEqual(["Ayala", "Bollinger", "Belga Spirits"]);

    const ayala = screen.getByRole("heading", { name: "Ayala" }).closest("li")!;
    expect(within(ayala).getByText("A house in Aÿ.")).toBeVisible();
    expect(
      within(ayala).getByRole("link", { name: "Champagnefestival March 2025" }),
    ).toHaveAttribute("href", "/en/editions/march-2025");
    expect(within(ayala).getByText(/Main sponsor/)).toBeVisible();
    expect(within(ayala).getByText(/Producer/)).toBeVisible();
    expect(within(ayala).getByRole("link", { name: "Website of Ayala" })).toHaveAttribute(
      "href",
      "https://ayala.example",
    );
    expect(within(ayala).getByAltText("Ayala")).toBeVisible();

    // A sponsor without a level reads "Sponsor"; an address that is not a web address is not linked.
    const belga = screen.getByRole("heading", { name: "Belga Spirits" }).closest("li")!;
    expect(within(belga).getByText(/— Sponsor/)).toBeVisible();
    const bollinger = screen.getByRole("heading", { name: "Bollinger" }).closest("li")!;
    expect(within(bollinger).queryByRole("link", { name: /Website/ })).toBeNull();
    expect(screen.getByText("Organisations shown: 3")).toBeVisible();
  });

  it("filters by role and by edition with labelled controls, and clears the filters", async () => {
    const user = userEvent.setup();
    mount();
    await screen.findByRole("heading", { level: 2, name: "Ayala" });

    await choose(user, "Role", "Sponsors");
    expect(cards()).toEqual(["Ayala", "Belga Spirits"]);
    // Only the lines that match the filter are shown for an organisation.
    const ayala = screen.getByRole("heading", { name: "Ayala" }).closest("li")!;
    expect(within(ayala).queryByText(/Producer/)).toBeNull();
    expect(screen.getByText("Organisations shown: 2")).toBeVisible();

    await choose(user, "Edition", "Champagnefestival March 2024");
    expect(screen.getByText("No organisations match these filters.")).toBeVisible();

    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(cards()).toEqual(["Ayala", "Bollinger", "Belga Spirits"]);
    expect(screen.queryByRole("button", { name: "Clear filters" })).toBeNull();

    await choose(user, "Edition", "Champagnefestival March 2024");
    expect(cards()).toEqual(["Ayala", "Bollinger"]);
  });

  it("works from the keyboard", async () => {
    const user = userEvent.setup();
    mount();
    await screen.findByRole("heading", { level: 2, name: "Ayala" });
    const role = screen.getByRole("combobox", { name: "Role" });
    role.focus();
    await user.keyboard("{ArrowDown}{ArrowDown}{ArrowDown}{Enter}");
    expect(role).toHaveTextContent("Sponsors");
    expect(cards()).toEqual(["Ayala", "Belga Spirits"]);
  });

  it("offers no registration or booking anywhere", async () => {
    mount();
    await screen.findByRole("heading", { level: 2, name: "Ayala" });
    expect(screen.queryByText(/register|book now|reserve|tickets?/i)).not.toBeInTheDocument();
  });

  it("says so when nothing is listed and shows a translated message when it cannot load", async () => {
    server.use(
      http.get("/api/editions/participants", () =>
        jsonResponse<ParticipantsOut>({ editions: [], participants: [] }),
      ),
    );
    const { unmount } = render(
      <QueryClientProvider client={createTestQueryClient()}>
        <ParticipantsPage />
      </QueryClientProvider>,
    );
    expect(
      await screen.findByText("There are no producers or sponsors to show yet."),
    ).toBeVisible();
    unmount();

    server.use(
      http.get("/api/editions/participants", () =>
        HttpResponse.json(
          /* Fixture exception: a failing API response. */ { detail: "boom" },
          { status: 500 },
        ),
      ),
    );
    render(
      <QueryClientProvider client={createTestQueryClient()}>
        <ParticipantsPage />
      </QueryClientProvider>,
    );
    expect(
      await screen.findByText("The producers and sponsors could not be loaded."),
    ).toBeVisible();
    expect(screen.queryByText(/boom|500/)).not.toBeInTheDocument();
  });
});
