import userEvent from "@testing-library/user-event";
import { readAdminOptions } from "../../../utils/adminSelect";
import { selectAdminOption } from "../../../utils/adminSelect";
import { fireEvent, render as renderUI, screen, waitFor, within } from "@testing-library/react";
import { QueryClientProvider } from "@tanstack/react-query";
import { registrationRow } from "../../../utils/registrationFixtures";
import { createTestQueryClient } from "../../../utils/queryClient";
import type { ReactElement } from "react";

const render = (ui: ReactElement) =>
  renderUI(<QueryClientProvider client={createTestQueryClient()}>{ui}</QueryClientProvider>);

import { fetchAllRegistrationPages } from "@/lib/api/adminFetch";
import { axe } from "jest-axe";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LayoutEditorView as LayoutEditor } from "@/features/admin/venue/LayoutEditor";
import { getDayLabel } from "@/features/admin/venue/layout/layoutDays";
import type { FloorArea, FloorTable, Layout, Room, TableType } from "@/api-types";
import type { Registration } from "@/types/registration";

vi.mock("@/paraglide/runtime", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/paraglide/runtime")>()),
  getLocale: () => "en",
}));

vi.mock("@/paraglide/messages", () => ({
  m: new Proxy({} as Record<string, (...args: unknown[]) => string>, {
    get(_target, key: string) {
      return (...args: unknown[]) => (args.length ? `${key}(${JSON.stringify(args[0])})` : key);
    },
  }),
}));

const { fetchLayoutRevisions, compareLayoutRevisions, previewLayoutRestore } = vi.hoisted(() => ({
  fetchLayoutRevisions: vi.fn(),
  compareLayoutRevisions: vi.fn(),
  previewLayoutRestore: vi.fn(),
}));

vi.mock("@/lib/api/adminFetch", () => ({
  fetchLayoutRevisions,
  compareLayoutRevisions,
  previewLayoutRestore,
  fetchAllRegistrationPages: vi.fn().mockResolvedValue([]),
}));

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

function makeRoom(overrides: Partial<Room> = {}): Room {
  return {
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    id: "room-1",
    venue_id: "venue-1",
    name: "Main Hall",
    width_m: 10,
    length_m: 8,
    color: "#ff0000",
    archived_at: null,
    dimensions_placeholder: false,
    ...overrides,
  };
}

function makeRoom2(): Room {
  return makeRoom({ id: "room-2", name: "Garden Room", width_m: 8, length_m: 6, color: "#00ff00" });
}

function makeTableType(overrides: Partial<TableType> = {}): TableType {
  return {
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    id: "tt-1",
    name: "Round 8",
    venue_id: "venue-1",
    shape: "round",
    width_m: 1.5,
    length_m: 1.5,
    height_type: "low",
    capacity: 8,
    archived_at: null,
    ...overrides,
  };
}

function makeLayout(overrides: Partial<Layout> = {}): Layout {
  return {
    updated_at: "2026-01-01T00:00:00Z",
    id: "layout-1",
    event_id: "event-1",
    event_title: "Saturday",
    edition_id: "edition-1",
    room_id: "room-1",
    date: "2026-08-01",
    label: "",
    created_at: "2026-01-01T00:00:00Z",
    ...overrides,
  };
}

function makeLayout2(): Layout {
  return makeLayout({
    id: "layout-2",
    room_id: "room-2",
    date: "2026-08-02",
  });
}

function makeTable(overrides: Partial<FloorTable> = {}): FloorTable {
  return {
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    event_id: "event-1",
    id: "table-1",
    name: "Table A",
    capacity: 8,
    x: 10,
    y: 10,
    table_type_id: "tt-1",
    rotation: 0,
    layout_id: "layout-1",
    registration_ids: [],
    ...overrides,
  };
}

function makeArea(overrides: Partial<FloorArea> = {}): FloorArea {
  return {
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    id: "area-1",
    layout_id: "layout-1",
    icon: "bi-shop",
    organization_id: null,
    label: "Stand 1",
    x: 60,
    y: 60,
    rotation: 0,
    width_m: 1.5,
    length_m: 1.0,
    ...overrides,
  };
}

function makeRegistration(overrides: Partial<Registration> = {}): Registration {
  return {
    ...registrationRow(),
    id: "reg-1",
    person_id: "person-1",
    person: {
      id: "person-1",
      name: "Jane Doe",
      email: "jane@example.com",
      phone: "+32000",
      preferred_language: null,
    },
    event_id: "event-1",
    guest_count: 2,
    order_items: [],
    notes: "",
    status: "confirmed",
    payment_status: "paid",
    checked_in: false,
    strap_issued: false,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    ...overrides,
  };
}

interface RenderOverrides {
  dayOptions?: { eventId: string; date: string; label: string }[];
  tables?: FloorTable[];
  tableTypes?: TableType[];
  layouts?: Layout[];
  registrations?: Registration[];
  rooms?: Room[];
  organizations?: { id: number; name: string; archived_at: string | null }[];
  areas?: FloorArea[];
}

function renderLayoutEditor(overrides: RenderOverrides = {}) {
  const callbacks = {
    onAddTable: vi.fn().mockResolvedValue(undefined),
    onMoveTable: vi.fn(),
    onDeleteTable: vi.fn().mockResolvedValue(undefined),
    onRotateTable: vi.fn(),
    onAddLayout: vi.fn().mockResolvedValue(undefined),
    onDeleteLayout: vi.fn().mockResolvedValue(undefined),
    onAddArea: vi.fn().mockResolvedValue(undefined),
    onMoveArea: vi.fn(),
    onDeleteArea: vi.fn().mockResolvedValue(undefined),
    onRotateArea: vi.fn(),
    onAssignAreaToItem: vi.fn().mockResolvedValue(undefined),
    onUpdateAreaLabel: vi.fn(),
    onChangeTableType: vi.fn().mockResolvedValue(undefined),
    onUpdateTable: vi.fn().mockResolvedValue(undefined),
    onResizeArea: vi.fn().mockResolvedValue(undefined),
    onSaveAllocations: vi.fn().mockResolvedValue(undefined),

    onSaveRevision: vi.fn().mockResolvedValue({
      id: "layrev-1",
      layout_id: "layout-1",
      revision_number: 1,
      label: "Revision",
      change_note: null,
      created_by: "admin",
      actor_label: { kind: "unknown", name: null },
      created_at: "2026-01-01T00:00:00Z",
      snapshot: {
        tables: [],
        areas: [],
        room: {
          close: () => "Close",
          width_m: 10,
          length_m: 8,
        },
      },
    }),
    onRestoreRevision: vi.fn().mockResolvedValue(undefined),
  };

  const utils = render(
    <LayoutEditor
      dayOptions={overrides.dayOptions ?? []}
      tables={overrides.tables ?? []}
      tableTypes={overrides.tableTypes ?? []}
      layouts={overrides.layouts ?? []}
      registrations={overrides.registrations ?? []}
      rooms={overrides.rooms ?? []}
      organizations={overrides.organizations ?? []}
      areas={overrides.areas ?? []}
      {...callbacks}
    />,
  );

  return { ...utils, callbacks };
}

function realisticFixture(): Required<
  Pick<
    RenderOverrides,
    | "dayOptions"
    | "tables"
    | "tableTypes"
    | "layouts"
    | "registrations"
    | "rooms"
    | "organizations"
    | "areas"
  >
> {
  return {
    dayOptions: [
      { eventId: "event-1", date: "2026-08-01", label: "Saturday" },
      { eventId: "event-2", date: "2026-08-02", label: "Sunday" },
    ],
    tables: [makeTable(), makeTable({ id: "table-2", name: "Table B", capacity: 6, x: 40, y: 40 })],
    tableTypes: [makeTableType()],
    layouts: [makeLayout()],
    registrations: [makeRegistration()],
    rooms: [makeRoom()],
    organizations: [{ id: 1, name: "Champagne House", archived_at: null }],
    areas: [makeArea()],
  };
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("getDayLabel", () => {
  const dayOptions = [{ eventId: "event-1", date: "2026-08-01", label: "Saturday — 08:00" }];

  it("prefers the active edition's day-option label when the event is found", async () => {
    expect(getDayLabel(makeLayout({ event_id: "event-1" }), dayOptions)).toBe("Saturday — 08:00");
  });

  it("falls back to the layout's own event title and date when the event belongs to a different edition", async () => {
    const lastYear = makeLayout({
      event_id: "event-old",
      event_title: "Breakfast tasting",
      date: "2025-08-01",
    });
    expect(getDayLabel(lastYear, dayOptions)).toBe("Breakfast tasting — 1 Aug 2025");
  });

  it("falls back to the layout's own label when neither the day option nor an event title is available", async () => {
    const noTitle = makeLayout({
      event_id: "event-old",
      event_title: "",
      date: null,
      label: "pre-event",
    });
    expect(getDayLabel(noTitle, dayOptions)).toBe("pre-event");
  });
});

describe("LayoutEditor", () => {
  it("loads historical event occupancy on demand and blocks deleting its occupied table", async () => {
    const fixture = realisticFixture();
    fixture.registrations = [
      makeRegistration({
        allocations: [{ table_id: fixture.tables[0]!.id, guest_count: 2, exclusive: false }],
      }),
    ];
    vi.mocked(fetchAllRegistrationPages).mockResolvedValueOnce(fixture.registrations);
    renderLayoutEditor({ ...fixture, dayOptions: [] });
    await waitFor(() =>
      expect(fetchAllRegistrationPages).toHaveBeenCalledWith(
        expect.objectContaining({ eventId: "event-1" }),
      ),
    );
    await waitFor(() =>
      expect(screen.getAllByText(fixture.tables[0]!.name)[0]!).toBeInTheDocument(),
    );
    fireEvent.click(screen.getByRole("button", { name: /^Table A \d+\/8$/ }));
    const card = screen
      .getByText("admin_table_label: Table A")
      .closest('[data-slot="card"]') as HTMLElement;
    expect(
      within(card).getByRole("button", { name: 'admin_delete_item({"name":"Table A"})' }),
    ).toBeDisabled();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    fetchLayoutRevisions.mockReset().mockResolvedValue([]);
    compareLayoutRevisions.mockReset();
    previewLayoutRestore.mockReset();
  });

  it("renders the empty state when there are no rooms", async () => {
    renderLayoutEditor();
    // Points the organiser to where rooms are created, not just that none exist.
    expect(
      screen.getByText('admin_floor_plan_no_rooms({"section":"admin_venues_rooms_tab"})'),
    ).toBeInTheDocument();
  });

  it("renders the selected room and its table names", async () => {
    renderLayoutEditor(realisticFixture());
    expect(screen.getByRole("combobox", { name: "admin_rooms_tab" })).toHaveTextContent(
      "Main Hall",
    );
    expect(screen.getAllByText("Table A")[0]!).toBeInTheDocument();
    expect(screen.getAllByText("Table B")[0]!).toBeInTheDocument();
  });

  it("assigns an unallocated booking from the selected table on the plan", async () => {
    const fixture = realisticFixture();
    const { callbacks } = renderLayoutEditor(fixture);
    fireEvent.click(screen.getByRole("button", { name: /^Table A \d+\/8$/ }));
    await selectAdminOption(
      screen.getByRole("combobox", { name: "admin_layout_assign_booking" }),
      "reg-1",
    );
    fireEvent.click(screen.getByRole("button", { name: "admin_layout_assign_booking" }));
    await waitFor(() =>
      expect(callbacks.onSaveAllocations).toHaveBeenCalledWith("reg-1", [
        { table_id: "table-1", guest_count: 2, exclusive: false },
      ]),
    );
  });

  it("moves or removes an existing allocation from the selected table", async () => {
    const fixture = realisticFixture();
    fixture.tables[0] = makeTable({ registration_ids: ["reg-1"] });
    fixture.registrations[0] = makeRegistration({
      allocations: [{ table_id: "table-1", guest_count: 2, exclusive: false }],
    });
    const { callbacks } = renderLayoutEditor(fixture);
    fireEvent.click(screen.getByRole("button", { name: /^Table A \d+\/8$/ }));
    await selectAdminOption(
      screen.getByRole("combobox", { name: "admin_layout_move_booking Jane Doe" }),
      "table-2",
    );
    await waitFor(() =>
      expect(callbacks.onSaveAllocations).toHaveBeenCalledWith("reg-1", [
        { table_id: "table-2", guest_count: 2, exclusive: false },
      ]),
    );

    fireEvent.click(screen.getByRole("button", { name: "admin_layout_remove_booking" }));
    await waitFor(() => expect(callbacks.onSaveAllocations).toHaveBeenLastCalledWith("reg-1", []));
  });

  it("switches rooms through the room selector", async () => {
    const fixture = realisticFixture();
    fixture.rooms = [makeRoom(), makeRoom2()];
    fixture.layouts = [makeLayout(), makeLayout2()];
    fixture.tables = [
      makeTable({ id: "table-1", name: "Table A", layout_id: "layout-1" }),
      makeTable({ id: "table-3", name: "Garden Table", layout_id: "layout-2" }),
    ];
    fixture.areas = [];

    renderLayoutEditor(fixture);

    // Room 1 (auto-selected) shows Table A, not Garden Table.
    expect(screen.getAllByText("Table A")[0]!).toBeInTheDocument();
    expect(screen.queryByText("Garden Table")).not.toBeInTheDocument();

    const user = userEvent.setup();
    await user.click(screen.getByRole("combobox", { name: "admin_rooms_tab" }));
    await user.click(screen.getByRole("option", { name: /^Garden Room ·/ }));

    expect(screen.getAllByText("Garden Table")[0]!).toBeInTheDocument();
    expect(screen.queryByText("Table A")).not.toBeInTheDocument();
  });

  it("add-table modal derives capacity from the selected type", async () => {
    const fixture = realisticFixture();
    fixture.tableTypes = [makeTableType({ id: "tt-1", name: "Round 8", capacity: 8 })];
    const { callbacks } = renderLayoutEditor(fixture);

    fireEvent.click(screen.getByRole("button", { name: "admin_add_table" }));

    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("admin_add_table")).toBeInTheDocument();

    const saveButton = within(dialog).getByRole("button", { name: "admin_save" });
    expect(saveButton).toBeDisabled();

    fireEvent.change(within(dialog).getByLabelText("admin_table_name"), {
      target: { value: "New Table" },
    });
    await selectAdminOption(within(dialog).getByLabelText("admin_table_type_select"), "tt-1");
    expect(saveButton).not.toBeDisabled();

    fireEvent.click(saveButton);

    expect(callbacks.onAddTable).toHaveBeenCalledWith("New Table", "layout-1", "tt-1");
  });

  it("add-table modal: filters the table type select to the active room's venue", async () => {
    const fixture = realisticFixture();
    fixture.tableTypes = [
      makeTableType({ id: "tt-1", name: "Round 8" }),
      makeTableType({ id: "tt-2", name: "Other Venue Type", venue_id: "venue-2" }),
    ];
    renderLayoutEditor(fixture);

    fireEvent.click(screen.getByRole("button", { name: "admin_add_table" }));

    const dialog = screen.getByRole("dialog");
    const select = within(dialog).getByLabelText("admin_table_type_select") as HTMLSelectElement;
    const optionValues = (await readAdminOptions(select)).map((o) => o.value);
    expect(optionValues).toContain("tt-1");
    expect(optionValues).not.toContain("tt-2");
  });

  it("selected-table detail: filters the change-type select to the active room's venue", async () => {
    const fixture = realisticFixture();
    fixture.tableTypes = [
      makeTableType({ id: "tt-1", name: "Round 8" }),
      makeTableType({ id: "tt-2", name: "Other Venue Type", venue_id: "venue-2" }),
    ];
    renderLayoutEditor(fixture);

    fireEvent.click(screen.getByRole("button", { name: /^Table A \d+\/8$/ }));

    const select = screen.getByLabelText("admin_layout_table_type_label") as HTMLSelectElement;
    const optionValues = (await readAdminOptions(select)).map((o) => o.value);
    expect(optionValues).toContain("tt-1");
    expect(optionValues).not.toContain("tt-2");
  });

  it("add-area modal: Save disabled until label filled, then calls onAddArea", async () => {
    const fixture = realisticFixture();
    const { callbacks } = renderLayoutEditor(fixture);

    // Add-area button only shows on the "areas" layer.
    fireEvent.click(screen.getByRole("button", { name: "admin_layout_areas" }));
    fireEvent.click(screen.getByRole("button", { name: "admin_layout_add_area" }));

    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("admin_layout_add_area")).toBeInTheDocument();

    const saveButton = within(dialog).getByRole("button", { name: "admin_save" });
    expect(saveButton).toBeDisabled();

    fireEvent.change(within(dialog).getByLabelText("admin_layout_area_form_label"), {
      target: { value: "New Area" },
    });

    expect(saveButton).not.toBeDisabled();

    fireEvent.click(saveButton);

    expect(callbacks.onAddArea).toHaveBeenCalledWith(
      "New Area",
      "bi-shop",
      "layout-1",
      1.5,
      1.0,
      undefined,
    );
  });

  it("deletes a table only after the confirm dialog is accepted", async () => {
    const fixture = realisticFixture();
    const { callbacks } = renderLayoutEditor(fixture);

    fireEvent.click(screen.getByRole("button", { name: /^Table A \d+\/8$/ }));

    const detailHeading = screen.getByText("admin_table_label: Table A");
    const card = detailHeading.closest('[data-slot="card"]') as HTMLElement;
    expect(card).not.toBeNull();

    fireEvent.click(
      within(card).getByRole("button", { name: 'admin_delete_item({"name":"Table A"})' }),
    );

    const dialog = within(await screen.findByRole("alertdialog"));
    expect(
      dialog.getByText('admin_layout_table_delete_confirm({"name":"Table A"})'),
    ).toBeInTheDocument();
    fireEvent.click(dialog.getByRole("button", { name: "admin_delete" }));

    await waitFor(() => expect(callbacks.onDeleteTable).toHaveBeenCalledWith("table-1"));
  });

  it("blocks deleting a table that still holds bookings", () => {
    const fixture = realisticFixture();
    fixture.tables = [makeTable({ registration_ids: ["reg-1"] }), fixture.tables[1]!];
    const { callbacks } = renderLayoutEditor(fixture);

    fireEvent.click(screen.getByRole("button", { name: /^Table A \d+\/8$/ }));

    const card = screen
      .getByText("admin_table_label: Table A")
      .closest('[data-slot="card"]') as HTMLElement;
    const deleteButton = within(card).getByRole("button", {
      name: 'admin_delete_item({"name":"Table A"})',
    });

    expect(deleteButton).toBeDisabled();
    expect(deleteButton).toHaveAttribute("title", "admin_layout_table_delete_blocked");
    fireEvent.click(deleteButton);
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(callbacks.onDeleteTable).not.toHaveBeenCalled();
  });

  it("does not delete a table when the confirm dialog is cancelled", async () => {
    const fixture = realisticFixture();
    const { callbacks } = renderLayoutEditor(fixture);

    fireEvent.click(screen.getByRole("button", { name: /^Table A \d+\/8$/ }));

    const detailHeading = screen.getByText("admin_table_label: Table A");
    const card = detailHeading.closest('[data-slot="card"]') as HTMLElement;
    expect(card).not.toBeNull();

    fireEvent.click(
      within(card).getByRole("button", { name: 'admin_delete_item({"name":"Table A"})' }),
    );

    const dialog = within(await screen.findByRole("alertdialog"));
    fireEvent.click(dialog.getByRole("button", { name: "admin_action_cancel" }));

    await waitFor(() => expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument());
    expect(callbacks.onDeleteTable).not.toHaveBeenCalled();
  });

  it("deletes an area only after the confirm dialog is accepted", async () => {
    const fixture = realisticFixture();
    const { callbacks } = renderLayoutEditor(fixture);

    fireEvent.click(screen.getByRole("button", { name: "admin_layout_areas" }));
    fireEvent.click(screen.getByRole("button", { name: "Stand 1" }));

    const detailHeading = screen.getByText("admin_layout_area_label_prefix Stand 1");
    const card = detailHeading.closest('[data-slot="card"]') as HTMLElement;
    expect(card).not.toBeNull();

    fireEvent.click(
      within(card).getByRole("button", { name: 'admin_delete_item({"name":"Stand 1"})' }),
    );

    const dialog = within(await screen.findByRole("alertdialog"));
    expect(
      dialog.getByText('admin_layout_area_delete_confirm({"name":"Stand 1"})'),
    ).toBeInTheDocument();
    fireEvent.click(dialog.getByRole("button", { name: "admin_delete" }));

    await waitFor(() => expect(callbacks.onDeleteArea).toHaveBeenCalledWith("area-1"));
  });

  it("does not delete an area when the confirm dialog is cancelled", async () => {
    const fixture = realisticFixture();
    const { callbacks } = renderLayoutEditor(fixture);

    fireEvent.click(screen.getByRole("button", { name: "admin_layout_areas" }));
    fireEvent.click(screen.getByRole("button", { name: "Stand 1" }));

    const detailHeading = screen.getByText("admin_layout_area_label_prefix Stand 1");
    const card = detailHeading.closest('[data-slot="card"]') as HTMLElement;
    expect(card).not.toBeNull();

    fireEvent.click(
      within(card).getByRole("button", { name: 'admin_delete_item({"name":"Stand 1"})' }),
    );

    const dialog = within(await screen.findByRole("alertdialog"));
    fireEvent.click(dialog.getByRole("button", { name: "admin_action_cancel" }));

    await waitFor(() => expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument());
    expect(callbacks.onDeleteArea).not.toHaveBeenCalled();
  });

  it("deletes a layout only after the confirm dialog is accepted", async () => {
    const fixture = realisticFixture();
    const { callbacks } = renderLayoutEditor(fixture);

    fireEvent.click(screen.getByRole("button", { name: 'admin_delete_item({"name":"Saturday"})' }));

    const dialog = within(await screen.findByRole("alertdialog"));
    expect(
      dialog.getByText('admin_layout_delete_confirm({"name":"Saturday"})'),
    ).toBeInTheDocument();
    fireEvent.click(dialog.getByRole("button", { name: "admin_delete" }));

    await waitFor(() => expect(callbacks.onDeleteLayout).toHaveBeenCalledWith("layout-1"));
  });

  it("does not delete a layout when the confirm dialog is cancelled", async () => {
    const fixture = realisticFixture();
    const { callbacks } = renderLayoutEditor(fixture);

    fireEvent.click(screen.getByRole("button", { name: 'admin_delete_item({"name":"Saturday"})' }));

    const dialog = within(await screen.findByRole("alertdialog"));
    fireEvent.click(dialog.getByRole("button", { name: "admin_action_cancel" }));

    await waitFor(() => expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument());
    expect(callbacks.onDeleteLayout).not.toHaveBeenCalled();
  });

  it("has no axe violations", async () => {
    const fixture = realisticFixture();
    const { container } = renderLayoutEditor(fixture);

    const results = await axe(container);
    expect(results).toHaveNoViolations();
  });

  describe("layout revisions (#1021)", () => {
    it("opens the revisions modal, lists revisions, and saves a new one", async () => {
      fetchLayoutRevisions.mockResolvedValue([]);
      const fixture = realisticFixture();
      const { callbacks } = renderLayoutEditor(fixture);

      fireEvent.click(screen.getByRole("button", { name: "admin_layout_revisions_button" }));

      const dialog = within(await screen.findByRole("dialog"));
      expect(await dialog.findByText("admin_layout_revisions_empty")).toBeInTheDocument();
      expect(fetchLayoutRevisions).toHaveBeenCalledWith("layout-1", expect.any(AbortSignal));

      fireEvent.change(dialog.getByPlaceholderText("admin_layout_revisions_label_placeholder"), {
        target: { value: "Opening night" },
      });
      fireEvent.click(dialog.getByRole("button", { name: "admin_layout_revisions_save" }));

      await waitFor(() =>
        expect(callbacks.onSaveRevision).toHaveBeenCalledWith(
          "layout-1",
          "Opening night",
          undefined,
        ),
      );
    });

    it("lists saved revisions and compares one against the current draft", async () => {
      const revisionA = {
        id: "layrev-1",
        layout_id: "layout-1",
        revision_number: 1,
        label: "Opening",
        change_note: null,
        created_by: "admin-a",
        actor_label: { kind: "unknown", name: null },
        created_at: "2026-01-01T00:00:00Z",
        snapshot: { tables: [], areas: [], room: { width_m: 10, length_m: 8 } },
      };
      fetchLayoutRevisions.mockResolvedValue([revisionA]);
      compareLayoutRevisions.mockResolvedValue({
        layout_id: "layout-1",
        from_ref: "1",
        to_ref: "current",
        added_tables: [
          {
            id: "table-2",
            name: "Table B",
            x: 40,
            y: 40,
            rotation: 0,
            table_type_id: "tt-1",
            table_type_name: "Round 8",
            capacity: 6,
            width_m: 1.5,
            length_m: 1.5,
          },
        ],
        removed_tables: [],
        changed_tables: [],
        added_areas: [],
        removed_areas: [],
        changed_areas: [],
      });

      const fixture = realisticFixture();
      renderLayoutEditor(fixture);
      fireEvent.click(screen.getByRole("button", { name: "admin_layout_revisions_button" }));
      const dialog = within(await screen.findByRole("dialog"));

      await waitFor(() =>
        expect(
          dialog.getByRole("combobox", { name: "admin_layout_revisions_compare_from" }),
        ).toBeInTheDocument(),
      );

      await selectAdminOption(
        dialog.getByRole("combobox", { name: "admin_layout_revisions_compare_from" }),
        "1",
      );

      await waitFor(() =>
        expect(compareLayoutRevisions).toHaveBeenCalledWith(
          "layout-1",
          "1",
          "current",
          expect.any(AbortSignal),
        ),
      );
      expect(await dialog.findByText("Table B")).toBeInTheDocument();
    });

    it("blocks restoring a revision with live allocation conflicts until the override is checked", async () => {
      const revisionA = {
        id: "layrev-1",
        layout_id: "layout-1",
        revision_number: 1,
        label: "Empty",
        change_note: null,
        created_by: "admin-a",
        actor_label: { kind: "unknown", name: null },
        created_at: "2026-01-01T00:00:00Z",
        snapshot: { tables: [], areas: [], room: { width_m: 10, length_m: 8 } },
      };
      fetchLayoutRevisions.mockResolvedValue([revisionA]);
      previewLayoutRestore.mockResolvedValue({
        layout_id: "layout-1",
        revision_number: 1,
        tables_to_add: [],
        tables_to_update: [],
        tables_to_remove: [
          {
            id: "table-1",
            name: "Table A",
            x: 10,
            y: 10,
            rotation: 0,
            table_type_id: "tt-1",
            table_type_name: "Round 8",
            capacity: 8,
            width_m: 1.5,
            length_m: 1.5,
          },
        ],
        areas_to_add: [],
        areas_to_update: [],
        areas_to_remove: [],
        allocation_conflicts: [
          {
            kind: "table",
            id: "table-1",
            name: "Table A",
            reason: "deleted",
            registration_ids: ["reg-1"],
            organization_id: null,
          },
        ],
        has_conflicts: true,
      });

      const fixture = realisticFixture();
      const { callbacks } = renderLayoutEditor(fixture);
      fireEvent.click(screen.getByRole("button", { name: "admin_layout_revisions_button" }));
      const dialog = within(await screen.findByRole("dialog"));
      const restoreButton = await dialog.findByRole("button", {
        name: "admin_layout_revisions_restore",
      });

      fireEvent.click(restoreButton);

      await waitFor(() => expect(previewLayoutRestore).toHaveBeenCalledWith("layout-1", 1));
      expect(
        await dialog.findByText("admin_layout_revisions_restore_conflicts_title"),
      ).toBeInTheDocument();

      const confirmButton = dialog.getByRole("button", {
        name: "admin_layout_revisions_restore_confirm",
      });
      expect(confirmButton).toBeDisabled();

      fireEvent.click(
        dialog.getByRole("checkbox", { name: "admin_layout_revisions_restore_override_checkbox" }),
      );
      expect(confirmButton).not.toBeDisabled();

      fireEvent.click(confirmButton);
      await waitFor(() =>
        expect(callbacks.onRestoreRevision).toHaveBeenCalledWith("layout-1", 1, true),
      );
    });
  });
});

describe("table locator", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("filters without clearing the selected table and uses existing write handlers", async () => {
    const { callbacks } = renderLayoutEditor(realisticFixture());
    const inspector = screen.getByRole("complementary", { name: "admin_layout_inspector" });
    const search = within(inspector).getByRole("searchbox");
    fireEvent.change(search, { target: { value: "table b" } });
    fireEvent.click(within(inspector).getByRole("button", { name: "Table B" }));
    expect(within(inspector).getByRole("button", { name: "Table B" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    fireEvent.change(search, { target: { value: "missing" } });
    expect(within(inspector).getByDisplayValue("Table B")).toBeInTheDocument();
    expect(within(inspector).getByRole("status")).toHaveTextContent(
      "admin_layout_no_matching_tables",
    );
    expect(callbacks.onUpdateTable).not.toHaveBeenCalled();
    expect(callbacks.onSaveAllocations).not.toHaveBeenCalled();
    expect(callbacks.onMoveTable).not.toHaveBeenCalled();
    expect(callbacks.onRotateTable).not.toHaveBeenCalled();
  });

  it("reveals the inspector for a pick on the plan, not for one in the locator", () => {
    // Under the plan the two compete: scrolling to the inspector would hide the located table.
    vi.stubGlobal(
      "matchMedia",
      vi.fn(() => ({ matches: true })),
    );
    const scrolled = vi.spyOn(Element.prototype, "scrollIntoView").mockImplementation(() => {});
    renderLayoutEditor(realisticFixture());
    const inspector = screen.getByRole("complementary", { name: "admin_layout_inspector" });

    fireEvent.click(within(inspector).getByRole("button", { name: "Table B" }));
    expect(scrolled.mock.contexts).not.toContain(inspector);

    fireEvent.click(document.querySelector('[data-plan-table="table-1"]')!);
    expect(scrolled.mock.contexts).toContain(inspector);
  });
});
