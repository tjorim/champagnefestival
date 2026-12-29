import { listPublishedPressKit } from "@/api-client/press-kit";
import { failedToLoad, publicTransport } from "@/lib/api/publicTransport";
import type { Locale } from "@/paraglide/runtime";
import type { PressKitItemPublicOut } from "@/api-types";

/**
 * The published press kit downloads (#1806) in their display order, with the title and description in
 * `locale`. Empty while nothing is published.
 */
export async function fetchPublishedPressKit(locale: Locale): Promise<PressKitItemPublicOut[]> {
  return listPublishedPressKit(
    { locale },
    { request: publicTransport(failedToLoad("the press kit")) },
  );
}
