/// <reference lib="webworker" />
declare const self: ServiceWorkerGlobalScope;
declare const __PUBLIC_CACHE_VERSION__: string;
declare const __PUBLIC_SHELL__: string[];
import {
  CACHED_CONTENT_PAGE_KEYS,
  PUBLIC_LOCALES,
  isNeverCachedPath,
  publicPathOfflineKind,
} from "../config/publicPages";
export const PUBLIC_CACHE_PREFIX = "public-site-";
const cacheName = () => PUBLIC_CACHE_PREFIX + __PUBLIC_CACHE_VERSION__;
// What the service worker keeps, and nothing else (the policy is in docs/frontend-ui.md, "Offline policy of
// the public pages"): the landing page's data, plus the list of published text pages and the text pages
// themselves, which are cheap to save and useful on site. News, press kit, photos and previous editions are
// deliberately absent, and `isNeverCachedPath` keeps the guarded downloads out even if a matcher widens.
const endpoints = [
  "/api/editions/active",
  "/api/faq/active",
  "/api/announcements/active",
  "/api/settings",
  "/api/content-pages/published",
  ...CACHED_CONTENT_PAGE_KEYS.map((key) => `/api/content-pages/published/${key}`),
];

export async function installPublicCache() {
  const cache = await caches.open(cacheName());
  await cache.addAll(__PUBLIC_SHELL__);
  // Initial page requests can precede worker control. Warm all supported locales.
  await Promise.allSettled(
    [
      "/api/editions/active?edition_type=festival",
      "/api/settings",
      "/api/content-pages/published",
      ...PUBLIC_LOCALES.flatMap((locale) => [
        `/api/faq/active?locale=${locale}`,
        `/api/announcements/active?locale=${locale}`,
        ...CACHED_CONTENT_PAGE_KEYS.map(
          (key) => `/api/content-pages/published/${key}?locale=${locale}`,
        ),
      ]),
    ].map((url) => refresh(cache, new Request(new URL(url, self.location.origin)))),
  );
}

export async function activatePublicCache() {
  await Promise.all(
    (await caches.keys())
      .filter((name) => name.startsWith(PUBLIC_CACHE_PREFIX) && name !== cacheName())
      .map((name) => caches.delete(name)),
  );
}

async function refresh(cache: Cache, request: Request) {
  const response = await fetch(request);
  if (response.ok) {
    const headers = new Headers(response.headers);
    headers.set("x-public-cached-at", new Date().toISOString());
    const saved = new Response(await response.clone().blob(), { status: response.status, headers });
    await cache.put(request, saved).catch(() => {});
  } else if (response.status === 404) {
    // A text page that was unpublished must not keep being served from the saved copy.
    await cache.delete(request).catch(() => {});
  }
  return response;
}

export function publicResponse(event: FetchEvent): Promise<Response> | undefined {
  const request = event.request;
  const url = new URL(request.url);
  if (
    request.method !== "GET" ||
    url.origin !== self.location.origin ||
    request.headers.has("Authorization") ||
    isNeverCachedPath(url.pathname)
  )
    return;
  const api = endpoints.includes(url.pathname);
  const kind = request.mode === "navigate" ? publicPathOfflineKind(url.pathname) : undefined;
  const navigation = kind === "home" || kind === "cached";
  const asset = __PUBLIC_SHELL__.includes(url.pathname);
  // A page that is not saved: the network answers while online; without a connection the saved app
  // shell opens instead, which tells the visitor the page needs a connection (PublicShell).
  if (kind === "online-only") return shellWhenOffline(request);
  if (!api && !navigation && !asset) return;
  return (async () => {
    let cache: Cache;
    try {
      cache = await caches.open(cacheName());
    } catch {
      return fetch(request);
    }
    const key = navigation ? "/index.html" : request;
    const cached = await cache.match(key, { ignoreVary: true });
    if (!api && cached) return cached;
    const live = refresh(cache, request);
    if (cached) {
      event.waitUntil(
        live.then(
          () => {},
          () => {},
        ),
      );
      return cached;
    }
    return live;
  })();
}

async function shellWhenOffline(request: Request): Promise<Response> {
  try {
    return await fetch(request);
  } catch (error) {
    const shell = await caches
      .open(cacheName())
      .then((cache) => cache.match("/index.html", { ignoreVary: true }))
      .catch(() => undefined);
    if (shell) return shell;
    throw error;
  }
}
