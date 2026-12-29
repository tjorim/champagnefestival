import { getPublishedContentPage, listPublishedContentPages } from "@/api-client/content-pages";
import { failedToLoad, nullWhenMissing, publicTransport } from "@/lib/api/publicTransport";
import type { Locale } from "@/paraglide/runtime";
import type { ContentPagePublicOut, ContentPageSummaryOut } from "@/api-types";

/** The pages visitors can open (#1802). The navigation links exactly these. */
export async function fetchPublishedContentPages(): Promise<ContentPageSummaryOut[]> {
  return listPublishedContentPages({}, { request: publicTransport(failedToLoad("the pages")) });
}

/** One published page for a locale, or `null` when it is not public (unpublished or unknown). */
export async function fetchContentPage(
  key: string,
  locale: Locale,
): Promise<ContentPagePublicOut | null> {
  return nullWhenMissing(
    getPublishedContentPage(
      key,
      { locale },
      { request: publicTransport(failedToLoad("the page")) },
    ),
  );
}
