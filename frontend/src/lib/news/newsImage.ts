/** Helpers for the images of press mentions (#1805). */

/** Where the backend stores managed news images; anything else is not trusted as an image. */
const MANAGED_PREFIX = "/uploads/news/";
const MANAGED_NAME = /^[a-f0-9]{32}-[a-f0-9]{64}\.jpg$/;

/** The path when it is a managed upload, else `null` (so a bad value can never reach an `<img>`). */
export function managedNewsImage(path: string | null | undefined): string | null {
  return typeof path === "string" &&
    path.startsWith(MANAGED_PREFIX) &&
    MANAGED_NAME.test(path.slice(MANAGED_PREFIX.length))
    ? path
    : null;
}

/** A link is shown only when it is an http(s) address; the API already refuses anything else. */
export function webAddress(url: string): string | null {
  return /^https?:\/\//i.test(url) ? url : null;
}
