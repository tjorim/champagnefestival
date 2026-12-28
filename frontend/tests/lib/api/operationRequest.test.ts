import { expect, it, vi } from "vitest";
import { createPerson, getPerson, listPeople } from "@/api-client/people";
import type { OperationTransport } from "@/lib/api/operationRequest";

function transport(result: unknown = {}) {
  const calls: [url: string, init: RequestInit][] = [];
  const request: OperationTransport = async <T>(url: string, init: RequestInit) => {
    calls.push([url, init]);
    return result as T;
  };
  return { calls, request };
}

it("builds the query string, leaves out absent values and keeps falsy ones", async () => {
  const { calls, request } = transport();
  await listPeople({ q: "a&b é", role: null, page: undefined, active: false }, { request });
  await listPeople({}, { request });
  expect(calls.map(([url]) => url)).toEqual([
    "/api/people?q=a%26b+%C3%A9&active=false",
    "/api/people",
  ]);
});

it("encodes path parameters", async () => {
  const { calls, request } = transport();
  await getPerson("a/b?c", { request });
  expect(calls[0]?.[0]).toBe("/api/people/a%2Fb%3Fc");
});

it("sends a JSON body and returns what the transport returns", async () => {
  const created = { id: "p1" };
  const { calls, request } = transport(created);
  await expect(createPerson({ name: "Guest" }, { request })).resolves.toBe(created);
  expect(calls[0]?.[1]).toMatchObject({
    method: "POST",
    body: '{"name":"Guest"}',
    headers: { "Content-Type": "application/json" },
  });
});

it("passes the signal on and leaves errors to the transport", async () => {
  const { signal } = new AbortController();
  const error = new Error("session_expired");
  const request = vi
    .fn<(url: string, init: RequestInit) => Promise<never>>()
    .mockRejectedValue(error);
  await expect(getPerson("p1", { request, signal })).rejects.toBe(error);
  expect(request).toHaveBeenCalledExactlyOnceWith(
    "/api/people/p1",
    expect.objectContaining({ method: "GET", body: undefined, signal }),
  );
});
