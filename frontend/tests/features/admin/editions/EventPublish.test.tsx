import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw/http";
import { describe, expect, it, vi } from "vitest";
import EditionCard from "@/features/admin/editions/EditionCard";
import { editionOut, eventOut } from "@/mocks/data/builders";
import { jsonResponse } from "@/mocks/response";
import { server } from "@/mocks/server";
import type { Event } from "@/api-types";
import { createTestQueryClient } from "../../../utils/queryClient";

const shown = eventOut({
  id: "ev-shown",
  edition_id: "edition-1",
  title: "Opening",
  published: true,
});
const hidden = eventOut({
  id: "ev-hidden",
  edition_id: "edition-1",
  title: "Closed tasting",
  published: false,
});

async function mount(events: Event[], onEventMutation = vi.fn()) {
  server.use(http.get("/api/events", () => jsonResponse<Event[]>(events)));
  const edition = editionOut({ events });
  render(
    <QueryClientProvider client={createTestQueryClient()}>
      <EditionCard
        edition={edition}
        venues={[edition.venue]}
        organizations={[]}
        onDeleted={vi.fn()}
        onUpdated={vi.fn()}
        onEventMutation={onEventMutation}
      />
    </QueryClientProvider>,
  );
  await userEvent.click(screen.getByRole("button", { name: /^March 2026/ }));
  return onEventMutation;
}

describe("publishing an event", () => {
  it("offers Unpublish on a published event and Publish plus the Unpublished badge on the other", async () => {
    await mount([shown, hidden]);

    expect(await screen.findByRole("button", { name: "Unpublish: Opening" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Publish: Closed tasting" })).toBeVisible();
    expect(screen.getAllByText("Unpublished")).toHaveLength(1);
    // One control per event, never both.
    expect(screen.queryByRole("button", { name: "Publish: Opening" })).not.toBeInTheDocument();
    expect(screen.queryByText(/active/i)).not.toBeInTheDocument();
  });

  it("sends only the flag when publishing", async () => {
    const received: unknown[] = [];
    server.use(
      http.put("/api/events/ev-hidden", async ({ request }) => {
        received.push(await request.json());
        return jsonResponse<Event>({ ...hidden, published: true });
      }),
    );
    const onEventMutation = await mount([shown, hidden]);

    await userEvent.click(await screen.findByRole("button", { name: "Publish: Closed tasting" }));

    await waitFor(() => expect(onEventMutation).toHaveBeenCalled());
    expect(received).toEqual([{ published: true }]);
  });

  it("shows a translated failure and keeps the state", async () => {
    server.use(
      http.put("/api/events/ev-shown", () =>
        HttpResponse.json(
          /* Fixture exception: a failing API response. */ { detail: "boom" },
          { status: 500 },
        ),
      ),
    );
    const onEventMutation = await mount([shown, hidden]);

    await userEvent.click(await screen.findByRole("button", { name: "Unpublish: Opening" }));

    expect(await screen.findByText("Failed to save.")).toBeVisible();
    expect(screen.queryByText("boom")).not.toBeInTheDocument();
    expect(onEventMutation).not.toHaveBeenCalled();
  });
});
