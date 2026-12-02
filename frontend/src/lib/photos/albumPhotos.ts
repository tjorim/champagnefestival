/** Helpers for the photo albums (#1807). */
import type { PhotoRenditionPublicOut } from "@/api-types";
import { photosPageItem, pageLinkPath } from "@/config/navigation";
import type { Locale } from "@/paraglide/runtime";

/** Where a visitor reads a photo; anything else is not trusted as an image source. */
const PUBLIC_PHOTO = /^\/api\/album-photos\/[A-Za-z0-9_-]+\/\d{1,5}\.webp$/;
/** Where an admin reads a photo of any album, published or not (it needs the admin's session). */
const ADMIN_PHOTO = /^\/api\/photo-albums\/photos\/[A-Za-z0-9_-]+\/\d{1,5}\.webp$/;

/** The path when it is a public photo, else `null` (so a bad value can never reach an `<img>`). */
export function publicPhotoUrl(path: string): string | null {
  return PUBLIC_PHOTO.test(path) ? path : null;
}

/** The path when it is the admin route of a photo, else `null`. */
export function adminPhotoUrl(path: string): string | null {
  return ADMIN_PHOTO.test(path) ? path : null;
}

/** The renditions that are safe to use, narrowest first. */
export function trustedRenditions(
  renditions: readonly PhotoRenditionPublicOut[],
): PhotoRenditionPublicOut[] {
  return renditions
    .filter((rendition) => publicPhotoUrl(rendition.url) !== null)
    .sort((a, b) => a.width - b.width);
}

/** `srcset` of the renditions: "url 480w, url 960w". Empty when none is trusted. */
export function photoSrcSet(renditions: readonly PhotoRenditionPublicOut[]): string {
  return trustedRenditions(renditions)
    .map((rendition) => `${rendition.url} ${rendition.width}w`)
    .join(", ");
}

/** The widest rendition, the one the viewer shows and the fallback `src` of a thumbnail. */
export function largestRendition(
  renditions: readonly PhotoRenditionPublicOut[],
): PhotoRenditionPublicOut | null {
  return trustedRenditions(renditions).at(-1) ?? null;
}

/** The narrowest rendition of at least *width*, else the widest there is. */
export function renditionFor(
  renditions: readonly PhotoRenditionPublicOut[],
  width: number,
): PhotoRenditionPublicOut | null {
  const trusted = trustedRenditions(renditions);
  return trusted.find((rendition) => rendition.width >= width) ?? trusted.at(-1) ?? null;
}

/** The gallery in a locale: `/fotos`, `/en/photos`, `/fr/photos`. */
export function photosPath(locale: Locale): string {
  return pageLinkPath(photosPageItem, locale);
}

/** One album in a locale: `/fotos/<id>`, `/en/photos/<id>`. The id is the album's address and never changes. */
export function photoAlbumPath(albumId: string, locale: Locale): string {
  return `${photosPath(locale)}/${encodeURIComponent(albumId)}`;
}
