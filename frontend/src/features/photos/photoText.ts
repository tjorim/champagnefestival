import type { PhotoPublicOut } from "@/api-types";
import { m } from "@/paraglide/messages";

/** "1 photo" / "12 photos". The server fragment prints the same text (`photo_count_text` in the backend). */
export function photoCountText(count: number): string {
  return count === 1 ? m.photos_count_one({ count }) : m.photos_count_other({ count });
}

/** The photo's own alt text, else "Photo 3 of <album>" (`photo_alt_text` in the backend). */
export function photoAlt(photo: PhotoPublicOut, number: number, album: string): string {
  return photo.alt || m.photos_alt_fallback({ number, album });
}
