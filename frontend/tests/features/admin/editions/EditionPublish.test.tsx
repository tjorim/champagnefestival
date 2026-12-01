import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw/http";
import { describe, expect, it, vi } from "vitest";
import EditionCard from "@/features/admin/editions/EditionCard";
import { editionOut } from "@/mocks/data/builders";
import { jsonResponse } from "@/mocks/response";
import { server } from "@/mocks/server";
import type { Edition } from "@/api-types";
import { createTestQueryClient } from "../../../utils/queryClient";

function mount(edition: Edition, onUpdated = vi.fn()) {
  render(
    <QueryClientProvider client={createTestQueryClient()}>
      <EditionCard
        edition={edition}
        venues={[edition.venue]}
        organizations={[]}
        onDeleted={vi.fn()}
        onUpdated={onUpdated}
      />
    </QueryClientProvider>,
  );
  return onUpdated;
}

const past = editionOut({ id: "2025-march", year: 2025, is_current: false, published: false });

describe("publishing an edition in the archive", () => {
  it("shows one Publish control and the Unpublished badge on an unpublished past edition", async () => {
    const received: unknown[] = [];
    server.use(
      http.put("/api/editions/2025-march", async ({ request }) => {
        received.push(await request.json());
        return jsonResponse<Edition>({ ...past, published: true });
      }),
    );
    const onUpdated = mount(past);

    expect(screen.getByText("Unpublished")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: /^Publish: / }));

    await waitFor(() => expect(onUpdated).toHaveBeenCalledWith({ ...past, published: true }));
    // Only the flag is sent: nothing else about the edition changes.
    expect(received).toEqual([{ published: true }]);
  });

  it("offers Unpublish on a published edition, without a badge", async () => {
    mount({ ...past, published: true });
    expect(screen.queryByText("Unpublished")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Unpublish: / })).toBeVisible();
    expect(screen.queryByRole("button", { name: /^Publish: / })).not.toBeInTheDocument();
  });

  it("can be set on the current edition in advance, which shows no Unpublished badge", () => {
    mount({ ...past, is_current: true });
    expect(screen.getByRole("button", { name: /^Publish: / })).toBeVisible();
    expect(screen.queryByText("Unpublished")).not.toBeInTheDocument();
  });

  it("shows a translated failure and keeps the state", async () => {
    server.use(
      http.put("/api/editions/2025-march", () =>
        HttpResponse.json(
          /* Fixture exception: a failing API response. */ { detail: "boom" },
          { status: 500 },
        ),
      ),
    );
    const onUpdated = mount(past);
    await userEvent.click(screen.getByRole("button", { name: /^Publish: / }));
    expect(await screen.findByText("Failed to save.")).toBeVisible();
    expect(screen.queryByText("boom")).not.toBeInTheDocument();
    expect(onUpdated).not.toHaveBeenCalled();
  });
});
