import { navigationItems } from "@/config/navigation";
import { defineCustomClientStrategy, type Locale } from "@/paraglide/runtime";

/** The locale prefix of a public path (`/en/editions` -> `en`) and the path without it. */
function splitPrefix(pathname: string): { prefix: Locale | undefined; path: string } {
  const match = /^\/(en|fr)(?=\/|$)/.exec(pathname);
  const path = pathname.slice(match?.[0].length ?? 0).replace(/\/$/, "") || "/";
  return { prefix: match?.[1] as Locale | undefined, path };
}

/**
 * The page link a path belongs to, with what follows its slug (`/edities/2025` -> `/2025`).
 * Page slugs are translated, so the slug is looked up in the locale the path is written in.
 */
function matchPage(path: string, locale: Locale) {
  const [, first = "", ...rest] = path.split("/");
  for (const item of navigationItems) {
    if (item.kind === "page" && item.slugs[locale] === first) {
      return { item, rest: rest.length > 0 ? `/${rest.join("/")}` : "" };
    }
  }
  return undefined;
}

/** Only the public home, privacy and page-link documents have locale-prefixed routes. */
export function pathLocale(pathname: string): Locale | undefined {
  const { prefix, path } = splitPrefix(pathname);
  if (!prefix) return undefined;
  return path === "/" || path === "/privacy" || matchPage(path, prefix) ? prefix : undefined;
}

export function localizedPublicPath(pathname: string, locale: Locale): string {
  const { prefix, path } = splitPrefix(pathname);
  const target = locale === "nl" ? "" : `/${locale}`;
  if (path === "/") return target || "/";
  if (path === "/privacy") return `${target}/privacy`;
  const page = matchPage(path, prefix ?? "nl");
  if (!page) return pathname;
  return `${target}/${page.item.slugs[locale]}${page.rest}`;
}

// Unprefixed pages retain the saved/browser-language fallback. Explicit paths win.
defineCustomClientStrategy("custom-localePath", {
  getLocale: () => pathLocale(window.location.pathname),
  // The switcher owns document navigation; initial locale resolution must not rewrite the URL.
  setLocale: () => {},
});

export function localizedPublicUrl(href: string, locale: Locale): URL {
  const url = new URL(href);
  url.pathname = localizedPublicPath(url.pathname, locale);
  return url;
}
