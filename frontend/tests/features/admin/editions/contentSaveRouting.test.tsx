import { jsonResponse } from "@/mocks/response";
/**
 * Regression coverage for how admin content saves are routed and shaped.
 *
 * OrganizationModal used to mint a `Date.now()` id for brand-new organisations,
 * which the save read as "existing" and sent as an update against an id the
 * server had never seen. The modal now hands over `null` for a new one.
 *
 * EditionModal's lineup payload is pinned here too: every stored entry, including
 * one for an archived organisation, goes back with its role and level.
 */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";
import { http } from "msw/http";
import EditionModal from "@/features/admin/editions/EditionModal";
import OrganizationModal from "@/features/admin/organizations/OrganizationModal";
import { saveOrganization } from "@/lib/api/organizationsApi";
import { seedOrganizations } from "@/mocks/data/organizations";
import { server } from "@/mocks/server";
import type { Edition, OrganizationCreate } from "@/api-types";

import type { Venue } from "@/api-types";
import { createTestQueryClient } from "../../../utils/queryClient";

vi.mock("@/paraglide/messages", () => ({
  m: new Proxy({} as Record<string, (...args: unknown[]) => string>, {
    get(_target, key: string) {
      return (...args: unknown[]) => (args.length ? `${key}(${JSON.stringify(args[0])})` : key);
    },
  }),
}));

function withQuery(ui: React.ReactElement) {
  return <QueryClientProvider client={createTestQueryClient()}>{ui}</QueryClientProvider>;
}

describe("new organizations are created, not updated", () => {
  it("OrganizationModal hands over a null id for a new organization so the save routes to POST", async () => {
    const onSave = vi.fn();
    render(
      withQuery(
        <OrganizationModal
          show
          initial={null}
          onSave={onSave}
          onLogoSaved={vi.fn()}
          onHide={vi.fn()}
        />,
      ),
    );

    fireEvent.change(screen.getByLabelText("admin_content_name_placeholder"), {
      target: { value: "New Vendor" },
    });
    fireEvent.change(screen.getByLabelText("organization_image_label"), {
      target: { value: "/img/new.png" },
    });
    fireEvent.click(screen.getByRole("button", { name: /admin_save/ }));

    await waitFor(() => expect(onSave).toHaveBeenCalled());
    const [body, id] = onSave.mock.calls[0]! as [OrganizationCreate, number | null];
    expect(id).toBeNull();

    const seen: string[] = [];
    server.events.on("request:start", ({ request }) => {
      seen.push(`${request.method} ${new URL(request.url).pathname}`);
    });

    const saved = await saveOrganization(id, body);

    expect(seen).toContain("POST /api/organizations");
    expect(seen.some((entry) => entry.startsWith("PUT /api/organizations/"))).toBe(false);
    expect(saved.name).toBe("New Vendor");
    expect(saved.id).toBeGreaterThan(0);
  });
});

describe("saving a festival edition submits its lineup entries", () => {
  it("sends every entry with its own role, in order", async () => {
    // The role is the entry's own statement (#1654), so a vendor-role entry is a valid part
    // of the lineup and is sent back unchanged.
    let submitted: { lineup?: { organization_id: number; role: string }[] } | null = null;
    server.use(
      http.put("/api/editions/:id", async ({ request }) => {
        submitted = (await request.json()) as typeof submitted;
        return jsonResponse<import("@/api-types").EditionOut>({
          lineup: [],
          producers: [],
          sponsors: [],
          vendors: [],
          co_organizer: null,
          flyer_image: null,
          hero_image: null,
          share_image: null,
          created_at: "2026-01-01T00:00:00Z",
          updated_at: "2026-01-01T00:00:00Z",
          id: "march-2027",
          year: 2027,
          month: "march",
          edition_type: "festival",
          venue: {
            address: "",
            postal_code: "",
            country: "",
            lat: 0,
            lng: 0,
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
            id: "venue-01",
            name: "Brussels Expo",
            city: "Brussels",
            archived_at: null,
          },
          dates: [],
          events: [],
          is_current: true,
          published: false,
        });
      }),
    );

    const editionWithVendor = {
      id: "march-2027",
      year: 2027,
      month: "march",
      edition_type: "festival",
      active: true,
      dates: ["2027-03-06"],
      venue: { id: "venue-01", name: "Brussels Expo", city: "Brussels", active: true },
      events: [],
      lineup: [
        { organization_id: 5, role: "vendor", sponsor_tier: null, position: 0 },
        { organization_id: 1, role: "producer", sponsor_tier: null, position: 1 },
      ],
      producers: [{ id: 1, name: "Mo\u00ebt", image: "", website: "" }],
      sponsors: [],
      vendors: [{ id: 5, name: "Glassware Co", image: "", website: "" }],
    } as unknown as Edition;

    render(
      withQuery(
        <EditionModal
          show
          initial={editionWithVendor}
          venues={
            [
              { id: "venue-01", name: "Brussels Expo", city: "Brussels", archived_at: null },
            ] as Venue[]
          }
          organizations={seedOrganizations}
          onSaved={vi.fn()}
          onHide={vi.fn()}
        />,
      ),
    );

    await waitFor(() => {
      expect(screen.queryByText("admin_edition_loading_organizations")).not.toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: /admin_save/ }));

    await waitFor(() => expect(submitted).not.toBeNull());
    expect(submitted!.lineup).toEqual([
      { organization_id: 5, role: "vendor" },
      { organization_id: 1, role: "producer" },
    ]);
  });

  it("keeps the entry of an archived organisation, which the response leaves unnamed", async () => {
    let submitted: { lineup?: Record<string, unknown>[] } | null = null;
    server.use(
      http.put("/api/editions/:id", async ({ request }) => {
        submitted = (await request.json()) as typeof submitted;
        return new Response(null, { status: 500 });
      }),
    );
    const retired = { ...seedOrganizations[0]!, id: 9901, name: "Retired Cellar", active: false };
    const edition = {
      id: "march-2027",
      year: 2027,
      month: "march",
      edition_type: "festival",
      active: true,
      dates: ["2027-03-06"],
      venue: { id: "venue-01", name: "Brussels Expo", city: "Brussels", active: true },
      events: [],
      // The response names active organisations only, so the archived sponsor has no name here.
      lineup: [
        { organization_id: 1, role: "producer", sponsor_tier: null, position: 0 },
        { organization_id: 9901, role: "sponsor", sponsor_tier: "main", position: 1 },
      ],
      producers: [{ id: 1, name: "Mo\u00ebt", image: "", website: "" }],
      sponsors: [],
      vendors: [],
    } as unknown as Edition;

    render(
      withQuery(
        <EditionModal
          show
          initial={edition}
          venues={
            [
              { id: "venue-01", name: "Brussels Expo", city: "Brussels", archived_at: null },
            ] as Venue[]
          }
          organizations={[...seedOrganizations, retired]}
          onSaved={vi.fn()}
          onHide={vi.fn()}
        />,
      ),
    );

    await waitFor(() => {
      expect(screen.queryByText("admin_edition_loading_organizations")).not.toBeInTheDocument();
    });
    expect(screen.getAllByText("Retired Cellar").length).toBeGreaterThan(0);
    fireEvent.click(screen.getByRole("button", { name: /admin_save/ }));

    await waitFor(() => expect(submitted).not.toBeNull());
    expect(submitted!.lineup).toEqual([
      { organization_id: 1, role: "producer" },
      { organization_id: 9901, role: "sponsor", sponsor_tier: "main" },
    ]);
  });
});
