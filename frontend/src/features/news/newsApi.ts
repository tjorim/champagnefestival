import { listPublishedNews } from "@/api-client/news";
import { failedToLoad, publicTransport } from "@/lib/api/publicTransport";
import type { Locale } from "@/paraglide/runtime";
import type { NewsItemPublicOut } from "@/api-types";

/**
 * The published press mentions (#1805), newest article first, with the title and excerpt in
 * `locale`. Empty while nothing is published.
 */
export async function fetchPublishedNews(locale: Locale): Promise<NewsItemPublicOut[]> {
  return listPublishedNews(
    { locale },
    { request: publicTransport(failedToLoad("the press mentions")) },
  );
}
