import { render, screen, within } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import Header from "@/app/layout/Header";

vi.mock("@/paraglide/messages", () => ({
  m: {
    close: () => "Close",
    festival_name: () => "Champagnefestival",
    language_select: () => "Select language",
    header_logo_alt: () => "Champagnefestival logo",
    admin_title: () => "Administration",
    admin_toggle_navigation: () => "Toggle navigation",
    nav_schedule: () => "Schedule",
    nav_other_events: () => "Other events",
    nav_faq: () => "FAQ",
    nav_location: () => "Location",
    nav_contact: () => "Contact",
    nav_main_label: () => "Main navigation",
    nav_this_edition: () => "This edition",
  },
}));

vi.mock("@/paraglide/runtime", () => ({
  getLocale: vi.fn().mockReturnValue("nl"),
  setLocale: vi.fn(),
  isLocale: vi.fn().mockReturnValue(true),
}));

vi.mock("@/app/layout/LanguageSwitcher", () => ({
  default: () => <div data-testid="language-switcher" />,
}));

vi.mock("@tanstack/react-router", () => ({
  Link: ({ to, ...props }: { to: string } & import("react").ComponentProps<"a">) => (
    <a href={to} {...props} />
  ),
}));

const otherEventsState = vi.hoisted(() => ({ items: [] as unknown[] }));

vi.mock("@/app/layout/usePublishedPages", () => ({ usePublishedPages: () => new Set<string>() }));

vi.mock("@/hooks/useOtherEvents", () => ({
  useOtherEventItems: () => ({
    items: otherEventsState.items,
    isLoading: false,
    isError: false,
  }),
}));

describe("Header component", () => {
  it("opens an accessible mobile dialog, closes with Escape and returns focus", async () => {
    const user = userEvent.setup();
    render(<Header />);
    const trigger = screen.getByRole("button", { name: "Toggle navigation" });
    await user.click(trigger);
    const dialog = await screen.findByRole("dialog");
    expect((await axe(dialog)).violations).toEqual([]);
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });

  it("renders the festival name", () => {
    render(<Header />);
    expect(screen.getByText("Champagnefestival")).toBeInTheDocument();
  });

  it("renders the wordmark, with the full festival name for assistive tech", () => {
    render(<Header />);
    const brand = screen.getByText("Champagnefestival").closest("a");
    expect(brand).toHaveTextContent(/Champagne\s*festival/);
    expect(brand?.querySelectorAll('[aria-hidden="true"]')).toHaveLength(2);
  });

  it("only links to other events once there are upcoming ones", () => {
    otherEventsState.items = [];
    const { unmount } = render(<Header />);
    expect(screen.queryByRole("link", { name: "Other events" })).not.toBeInTheDocument();
    unmount();

    otherEventsState.items = [{ id: "event-1" }];
    render(<Header />);
    expect(screen.getAllByRole("link", { name: "Other events" }).length).toBeGreaterThan(0);
    otherEventsState.items = [];
  });

  it("renders the language switcher", () => {
    render(<Header />);
    expect(screen.getByTestId("language-switcher")).toBeInTheDocument();
  });

  it("logo links to #welcome", () => {
    render(<Header />);
    const brand = screen.getByText("Champagnefestival").closest("a");
    expect(brand).toHaveAttribute("href", "#welcome");
  });

  it("keeps the administration link out of the header bar", () => {
    render(<Header />);
    const header = screen.getByRole("banner");
    // The only admin entry in the header is inside the mobile menu, which starts closed.
    expect(within(header).queryByRole("link", { name: "Administration" })).not.toBeInTheDocument();
  });
});
