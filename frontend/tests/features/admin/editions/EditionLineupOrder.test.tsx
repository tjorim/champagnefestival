import { editionOut } from "@/mocks/data/builders";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { EditionLineupOrder, type LineupEntry } from "@/features/admin/editions/EditionLineupOrder";

vi.mock("@/paraglide/messages", () => ({
  m: new Proxy({} as Record<string, (...args: unknown[]) => string>, {
    get(_target, key: string) {
      return (...args: unknown[]) =>
        args.length ? `${key}:${(args[0] as { name?: string }).name ?? ""}` : key;
    },
  }),
}));

const entries: LineupEntry[] = [
  { id: 1, name: "Zeta", role: "sponsor", tier: "main" },
  { id: 2, name: "Bollinger", role: "producer", tier: null },
  { id: 3, name: "Alpha", role: "sponsor", tier: null },
];

const handlers = () => ({ onMove: vi.fn(), onRoleChange: vi.fn(), onTierChange: vi.fn() });

describe("EditionLineupOrder", () => {
  it("lists the lineup in order with each entry's role and a level only for sponsors", () => {
    render(<EditionLineupOrder entries={entries} {...handlers()} />);

    const rows = screen.getAllByRole("listitem");
    expect(rows.map((row) => row.textContent)).toEqual([
      expect.stringContaining("Zeta"),
      expect.stringContaining("Bollinger"),
      expect.stringContaining("Alpha"),
    ]);
    expect(
      screen.getByRole("combobox", { name: "admin_edition_sponsor_level:Zeta" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("combobox", { name: "admin_edition_sponsor_level:Bollinger" }),
    ).toBeNull();
    for (const name of ["Zeta", "Bollinger", "Alpha"]) {
      expect(
        screen.getByRole("combobox", { name: `admin_edition_lineup_role:${name}` }),
      ).toBeInTheDocument();
    }
    expect(
      screen.getByRole("combobox", { name: "admin_edition_lineup_role:Bollinger" }),
    ).toHaveTextContent("admin_item_producer");
  });

  it("moves an entry with the arrow buttons and stops at the ends", async () => {
    const onMove = vi.fn();
    render(<EditionLineupOrder entries={entries} {...handlers()} onMove={onMove} />);

    expect(
      screen.getByRole("button", { name: "admin_edition_lineup_move_up:Zeta" }),
    ).toBeDisabled();
    expect(
      screen.getByRole("button", { name: "admin_edition_lineup_move_down:Alpha" }),
    ).toBeDisabled();

    await userEvent.click(
      screen.getByRole("button", { name: "admin_edition_lineup_move_down:Zeta" }),
    );
    expect(onMove).toHaveBeenCalledWith(0, 1);
    await userEvent.click(
      screen.getByRole("button", { name: "admin_edition_lineup_move_up:Alpha" }),
    );
    expect(onMove).toHaveBeenCalledWith(2, 1);
  });

  it("reports a role change for the entry it was made on", async () => {
    const handlerSet = handlers();
    render(<EditionLineupOrder entries={entries} {...handlerSet} />);

    await userEvent.click(
      screen.getByRole("combobox", { name: "admin_edition_lineup_role:Bollinger" }),
    );
    await userEvent.click(await screen.findByRole("option", { name: "admin_item_sponsor" }));

    expect(handlerSet.onRoleChange).toHaveBeenCalledWith(2, "sponsor");
  });

  it("renders nothing for an empty lineup", () => {
    const { container } = render(<EditionLineupOrder entries={[]} {...handlers()} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("edition lineup wire shape", () => {
  it("reads the lineup entries, preserving generated sponsor levels", () => {
    const edition = editionOut({
      id: "e",
      lineup: [
        { organization_id: 5, role: "producer", sponsor_tier: null, position: 0 },
        { organization_id: 3, role: "sponsor", sponsor_tier: "partner", position: 1 },
      ],
    });

    expect(edition.lineup.map((entry) => entry.organization_id)).toEqual([5, 3]);
    expect(edition.lineup.map((entry) => entry.sponsor_tier)).toEqual([null, "partner"]);
  });
});
