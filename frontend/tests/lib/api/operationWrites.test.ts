import { deleteMyAccount } from "@/api-client/me";
import { createPaymentTransaction, deleteRegistration } from "@/api-client/registrations";
import { adminTransport } from "@/lib/api/adminApi";
import {
  fetchCheckInRegistration,
  submitCheckIn,
  submitWaitlistEntry,
} from "@/lib/api/publicRegistrationApi";
import { bearer, failedToLoad, publicTransport } from "@/lib/api/publicTransport";
import { m } from "@/paraglide/messages";
import { server } from "@/mocks/server";
import { http, HttpResponse, type HttpHandler } from "msw/http";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

beforeEach(() => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
});

afterEach(() => {
  vi.restoreAllMocks();
});

/** Answers every write to `path` with `answer` and records what was sent. */
function record(method: "post" | "delete", path: string, answer: () => Response) {
  const sent: { authorization: string | null; body: string }[] = [];
  const handler: HttpHandler = http[method](path, async ({ request }) => {
    sent.push({
      authorization: request.headers.get("Authorization"),
      body: await request.text(),
    });
    return answer();
  });
  server.use(handler);
  return sent;
}

const payment = {
  amount: "12.50",
  effective_date: "2026-10-03",
  idempotency_key: "attempt-1",
} as const;

function pay() {
  return createPaymentTransaction("reg-1", payment, { request: adminTransport("failed") });
}

describe("a write through a generated operation", () => {
  it("reads a 204 as nothing, for administrators and account holders", async () => {
    const noContent = () => new HttpResponse(null, { status: 204 });
    const deleted = record("delete", "/api/registrations/reg-1", noContent);
    await expect(
      deleteRegistration("reg-1", { request: adminTransport("failed") }),
    ).resolves.toBeUndefined();
    expect(deleted).toEqual([{ authorization: "Bearer mock-access-token", body: "" }]);

    const account = record("delete", "/api/me", noContent);
    await expect(
      deleteMyAccount({
        request: publicTransport(failedToLoad("the account"), bearer("portal-token")),
      }),
    ).resolves.toBeUndefined();
    expect(account).toEqual([{ authorization: "Bearer portal-token", body: "" }]);
  });

  // A repeat is always the caller's decision (docs/retry-safety.md), whatever went wrong.
  it.each([
    ["an expired session", () => new HttpResponse(null, { status: 401 }), "session_expired"],
    ["a server error", () => new HttpResponse(null, { status: 503 }), "failed"],
    ["a lost connection", () => HttpResponse.error(), m.admin_error_network()],
  ])("sends a payment once after %s", async (_case, answer, message) => {
    const sent = record("post", "/api/registrations/reg-1/transactions", answer);
    await expect(pay()).rejects.toThrow(message);
    expect(sent).toHaveLength(1);
    expect(JSON.parse(sent[0]!.body)).toEqual(payment);
  });

  it("keeps the code of a conflict, so the screen can ask before it writes again", async () => {
    const sent = record("post", "/api/registrations/reg-1/transactions", () =>
      HttpResponse.json(
        /* Fixture exception: error response; intentionally outside the success schema. */ {
          detail: "Changed meanwhile",
          code: "stale_record",
        },
        { status: 409 },
      ),
    );
    await expect(pay()).rejects.toMatchObject({ status: 409, code: "stale_record" });
    expect(sent).toHaveLength(1);
  });
});

describe("public writes", () => {
  it("tells an unknown booking apart at lookup only", async () => {
    const missing = () => new HttpResponse(null, { status: 404 });
    record("post", "/api/check-in/reg-1/lookup", missing);
    await expect(fetchCheckInRegistration("reg-1", "t")).rejects.toMatchObject({
      code: "not_found",
    });
    const sent = record("post", "/api/check-in/reg-1", missing);
    await expect(submitCheckIn("reg-1", "t")).rejects.toMatchObject({ code: "request_failed" });
    expect(sent).toEqual([{ authorization: null, body: '{"token":"t","issue_strap":false}' }]);
  });

  it("sends a waiting-list entry once, with an administrator's token during maintenance", async () => {
    const sent = record("post", "/api/waitlist", () => new HttpResponse(null, { status: 503 }));
    const entry = {
      productId: "p",
      name: "A",
      email: "a@b.be",
      phone: "",
      guestCount: 2,
      notes: "",
    };
    await expect(submitWaitlistEntry(entry, "submission-1")).rejects.toThrow();
    expect(sent).toHaveLength(1);
    expect(sent[0]!.authorization).toBe("Bearer mock-access-token");
    expect(JSON.parse(sent[0]!.body)).toMatchObject({ submission_id: "submission-1", phone: null });
  });
});
