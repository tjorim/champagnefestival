import { editionsPageItem, pageLinkPath } from "@/config/navigation";
import type { Locale } from "@/paraglide/runtime";

/** The archive list in a locale: `/edities`, `/en/editions`, `/fr/editions-precedentes`. */
export function pastEditionsPath(locale: Locale): string {
  return pageLinkPath(editionsPageItem, locale);
}

/** One archived edition in a locale: `/edities/2024-march`, `/en/editions/2024-march`. */
export function pastEditionPath(editionId: string, locale: Locale): string {
  return `${pastEditionsPath(locale)}/${encodeURIComponent(editionId)}`;
}
