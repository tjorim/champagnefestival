import { jsonResponse } from "@/mocks/response";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw/http";
import { describe, expect, it } from "vitest";
import OrderQuestionsEditor from "@/features/admin/editions/OrderQuestionsEditor";
import { server } from "@/mocks/server";
import { createTestQueryClientWrapper } from "../../../utils/queryClient";
import { setLocale } from "@/paraglide/runtime";

function eventFixture(): import("@/api-types").EventOut {
  return {
    title: "",
    description: "",
    title_nl: null,
    title_fr: null,
    title_en: null,
    description_nl: null,
    description_fr: null,
    description_en: null,
    id: "",
    edition_id: "",
    date: "2026-01-01",
    start_time: "",
    end_time: null,
    category: "",
    volunteers_only: false,
    members_only: false,
    registration_required: false,
    registrations_open_from: null,
    registrations_close_at: null,
    published: false,
    edition: null,
    products: [],
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    order_questions: [],
  };
}

describe("event order question configuration", () => {
  it("loads on demand and saves a translated question with a stable retry identity", async () => {
    setLocale("en", { reload: false });
    const bodies: Record<string, unknown>[] = [];
    server.use(
      http.get("/api/events/event", () =>
        jsonResponse<import("@/api-types").EventOut>(eventFixture()),
      ),
      http.put("/api/events/event/order-questions", async ({ request }) => {
        const body = (await request.json()) as import("@/api-types").OrderQuestionList;
        bodies.push(body);
        return jsonResponse<import("@/api-types").OrderQuestionOut[]>(
          (body.questions ?? []).map(({ archived, options = [], ...question }) => ({
            ...question,
            kind: question.kind as import("@/api-types").OrderQuestionOut["kind"],
            title_nl: question.title_nl ?? "",
            title_fr: question.title_fr ?? null,
            title_en: question.title_en ?? null,
            description_nl: question.description_nl ?? null,
            description_fr: question.description_fr ?? null,
            description_en: question.description_en ?? null,
            archived_at: archived ? "2026-01-01T00:00:00Z" : null,
            options: options.map((option) => ({
              ...option,
              label_nl: option.label_nl ?? "",
              label_fr: option.label_fr ?? null,
              label_en: option.label_en ?? null,
            })),
          })),
        );
      }),
    );
    const user = userEvent.setup();
    render(<OrderQuestionsEditor eventId="event" />, {
      wrapper: createTestQueryClientWrapper(),
    });
    await user.click(screen.getByRole("button", { name: "Order questions" }));
    await user.click(await screen.findByRole("button", { name: "Add question" }));
    fireEvent.change(screen.getByLabelText("Title (Dutch)"), { target: { value: "Opmerking" } });
    fireEvent.change(screen.getByLabelText("Title (English)"), { target: { value: "Comment" } });
    await user.click(screen.getByRole("button", { name: "Save order questions" }));
    await screen.findByText("Order questions saved.");
    await user.click(screen.getByRole("button", { name: "Save order questions" }));
    await waitFor(() => expect(bodies).toHaveLength(2));
    expect(bodies[0]).toEqual(bodies[1]);
    expect(bodies[0]).toMatchObject({
      questions: [
        {
          kind: "free_text",
          title_nl: "Opmerking",
          title_en: "Comment",
          archived: false,
          options: [],
        },
      ],
    });
  });
  it("hides archived questions until asked and archives or restores one with a single control", async () => {
    setLocale("en", { reload: false });
    const bodies: import("@/api-types").OrderQuestionList[] = [];
    const question = (
      id: string,
      archived_at: string | null,
    ): import("@/api-types").OrderQuestionOut => ({
      id,
      kind: "free_text",
      archived_at,
      title_nl: id === "kept" ? "Behouden" : "Gearchiveerd",
      title_fr: null,
      title_en: null,
      description_nl: null,
      description_fr: null,
      description_en: null,
      options: [],
    });
    server.use(
      http.get("/api/events/event", () =>
        jsonResponse<import("@/api-types").EventOut>({
          ...eventFixture(),
          order_questions: [question("kept", null), question("old", "2025-01-01T00:00:00Z")],
        }),
      ),
      http.put("/api/events/event/order-questions", async ({ request }) => {
        bodies.push((await request.json()) as import("@/api-types").OrderQuestionList);
        return jsonResponse<import("@/api-types").OrderQuestionOut[]>([]);
      }),
    );
    const user = userEvent.setup();
    render(<OrderQuestionsEditor eventId="event" />, {
      wrapper: createTestQueryClientWrapper(),
    });
    await user.click(screen.getByRole("button", { name: "Order questions" }));
    await screen.findByText("Behouden");
    expect(screen.queryByText("Gearchiveerd")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Show archived (1)" }));
    expect(screen.getByText("Gearchiveerd")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Restore: Gearchiveerd" }));
    await user.click(screen.getByRole("button", { name: "Archive: Behouden" }));
    await user.click(screen.getByRole("button", { name: "Save order questions" }));

    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0]!.questions).toMatchObject([
      { id: "kept", archived: true },
      { id: "old", archived: false },
    ]);
    expect(bodies[0]!.questions?.[0]).not.toHaveProperty("archived_at");
  });
});
