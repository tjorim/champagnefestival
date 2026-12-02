import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { activatePublicCache, installPublicCache, publicResponse } from "@/sw/public";
const network = vi.fn();
const match = vi.fn();
const put = vi.fn();
const remove = vi.fn();
const cacheDelete = vi.fn();
const addAll = vi.fn();
beforeEach(() => {
  vi.stubGlobal("__PUBLIC_CACHE_VERSION__", "new");
  vi.stubGlobal("__PUBLIC_SHELL__", ["/index.html", "/assets/app.js"]);
  vi.stubGlobal("self", { location: { origin: "https://festival.test" } });
  vi.stubGlobal("fetch", network);
  vi.stubGlobal("caches", {
    open: vi.fn().mockResolvedValue({ match, put, delete: cacheDelete, addAll }),
    keys: vi.fn().mockResolvedValue(["public-site-old", "public-site-new", "signage-shell-v1"]),
    delete: remove,
  });
  put.mockResolvedValue(undefined);
  cacheDelete.mockResolvedValue(true);
  addAll.mockResolvedValue(undefined);
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.resetAllMocks();
});
// A `Request` cannot be built with `mode: "navigate"`, so a navigation is a stand-in with the same shape.
function navigation(path: string) {
  return {
    request: {
      method: "GET",
      url: `https://festival.test${path}`,
      mode: "navigate",
      headers: new Headers(),
    },
    waitUntil: vi.fn(),
  } as unknown as FetchEvent;
}
function event(path: string, init?: RequestInit) {
  return {
    request: new Request(`https://festival.test${path}`, init),
    waitUntil: vi.fn(),
  } as unknown as FetchEvent;
}
it("invalidates only older public caches", async () => {
  await activatePublicCache();
  expect(remove.mock.calls).toEqual([["public-site-old"]]);
});
it("never handles writes, private APIs or authenticated requests", () => {
  for (const e of [
    event("/api/registrations", { method: "POST" }),
    event("/api/me"),
    event("/api/settings", { headers: { Authorization: "Bearer test" } }),
  ]) {
    expect(publicResponse(e)).toBeUndefined();
  }
  expect(network).not.toHaveBeenCalled();
});
it("serves saved public data immediately and revalidates without failing offline", async () => {
  const cached = new Response("saved");
  match.mockResolvedValue(cached);
  network.mockRejectedValue(new Error("offline"));
  const e = event("/api/faq/active?locale=nl");
  expect(await publicResponse(e)).toBe(cached);
  expect(e.waitUntil).toHaveBeenCalled();
});
it("does not replace good data with a server failure", async () => {
  network.mockResolvedValue(new Response("failure", { status: 503 }));
  await publicResponse(event("/api/settings"));
  expect(put).not.toHaveBeenCalled();
});
it("timestamps successful responses", async () => {
  network.mockResolvedValue(new Response("{}"));
  await publicResponse(event("/api/settings"));
  expect(put.mock.calls[0]![1]!.headers.get("x-public-cached-at")).toBeTruthy();
});

const textPages = [
  "/geschiedenis",
  "/en/history",
  "/fr/histoire",
  "/praktisch",
  "/en/practical-information",
  "/fr/pratique",
];
const unsavedPages = [
  "/in-de-pers",
  "/en/in-the-news",
  "/fr/dans-la-presse",
  "/pers",
  "/en/press",
  "/fr/presse",
  "/fotos",
  "/en/photos",
  "/fotos/album-1",
  "/edities",
  "/en/editions",
  "/en/editions/edition-1",
  "/fr/editions-precedentes",
  "/producenten",
  "/en/privacy",
];

it("opens the landing page and the text pages from the saved app shell, offline included", async () => {
  const shell = new Response("shell");
  match.mockImplementation((key: unknown) =>
    Promise.resolve(key === "/index.html" ? shell : undefined),
  );
  network.mockRejectedValue(new Error("offline"));
  for (const path of ["/", "/en", "/fr", "/nl", ...textPages, "/en/history/"]) {
    expect(await publicResponse(navigation(path))).toBe(shell);
  }
});

it("saves the text pages and the list of published pages like the landing page's data", async () => {
  const cached = new Response("saved");
  match.mockResolvedValue(cached);
  network.mockRejectedValue(new Error("offline"));
  for (const path of [
    "/api/content-pages/published",
    "/api/content-pages/published/history?locale=fr",
    "/api/content-pages/published/practical-information?locale=en",
  ]) {
    expect(await publicResponse(event(path))).toBe(cached);
  }
});

it("warms the text pages in every locale on install and nothing that is guarded", async () => {
  network.mockImplementation(() => Promise.resolve(new Response("{}")));
  await installPublicCache();
  const urls = network.mock.calls.map(([request]) => (request as Request).url);
  for (const locale of ["nl", "fr", "en"]) {
    expect(urls).toContain(
      `https://festival.test/api/content-pages/published/history?locale=${locale}`,
    );
    expect(urls).toContain(
      `https://festival.test/api/content-pages/published/practical-information?locale=${locale}`,
    );
  }
  expect(urls).toContain("https://festival.test/api/content-pages/published");
  expect(urls.filter((url) => /news|press|photo|album|editions\/past|uploads/.test(url))).toEqual(
    [],
  );
});

it("stops serving a text page that the server no longer publishes", async () => {
  match.mockResolvedValue(new Response("saved"));
  network.mockResolvedValue(new Response("{}", { status: 404 }));
  const e = event("/api/content-pages/published/history?locale=nl");
  await publicResponse(e);
  await vi.waitFor(() => expect(cacheDelete).toHaveBeenCalledTimes(1));
  expect(put).not.toHaveBeenCalled();
});

it("leaves the pages that are not saved to the network while online", async () => {
  const live = new Response("live");
  network.mockResolvedValue(live);
  for (const path of unsavedPages) {
    expect(await publicResponse(navigation(path))).toBe(live);
  }
  expect(put).not.toHaveBeenCalled();
  expect(match).not.toHaveBeenCalled();
});

it("opens the app shell for a page that is not saved when the connection is gone", async () => {
  const shell = new Response("shell");
  match.mockImplementation((key: unknown) =>
    Promise.resolve(key === "/index.html" ? shell : undefined),
  );
  network.mockRejectedValue(new Error("offline"));
  for (const path of unsavedPages) {
    expect(await publicResponse(navigation(path))).toBe(shell);
  }
  expect(put).not.toHaveBeenCalled();
});

it("fails like the browser would when no app shell is saved yet", async () => {
  match.mockResolvedValue(undefined);
  network.mockRejectedValue(new Error("offline"));
  await expect(publicResponse(navigation("/en/photos"))!).rejects.toThrow("offline");
});

it("ignores other documents, such as the admin and signage pages", () => {
  for (const path of ["/admin", "/check-in", "/signage/lobby", "/no-such-page", "/en/unknown"]) {
    expect(publicResponse(navigation(path))).toBeUndefined();
  }
});

it("never touches the guarded downloads and album photos", () => {
  for (const path of [
    "/api/press-kit/kit-1/download",
    "/api/press-kit/kit-1/download/",
    "/api/album-photos/photo-1/960.webp",
    "/api/album-photos/photo-1/480.webp?v=1",
  ]) {
    expect(publicResponse(event(path))).toBeUndefined();
    expect(publicResponse(navigation(path))).toBeUndefined();
  }
  expect(network).not.toHaveBeenCalled();
  expect(put).not.toHaveBeenCalled();
  expect(match).not.toHaveBeenCalled();
});

it("keeps the guarded downloads out of the precached shell and the warm-up", async () => {
  const shell = (globalThis as unknown as { __PUBLIC_SHELL__: string[] }).__PUBLIC_SHELL__;
  expect(shell.filter((path) => /\/api\/(?:press-kit|album-photos)/.test(path))).toEqual([]);
  network.mockImplementation(() => Promise.resolve(new Response("{}")));
  await installPublicCache();
  const requested = [
    ...addAll.mock.calls.flatMap(([paths]) => paths as string[]),
    ...network.mock.calls.map(([request]) => (request as Request).url),
  ];
  expect(requested.filter((url) => /\/api\/(?:press-kit|album-photos)/.test(url))).toEqual([]);
});
