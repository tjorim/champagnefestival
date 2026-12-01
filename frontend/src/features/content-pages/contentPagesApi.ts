import type { ContentPagePublicOut, ContentPageSummaryOut } from "@/api-types";

/** The pages visitors can open (#1802). The navigation links exactly these. */
export async function fetchPublishedContentPages(): Promise<ContentPageSummaryOut[]> {
  const response = await fetch("/api/content-pages/published");
  if (!response.ok) throw new Error(`Failed to load the pages: ${response.status}`);
  return (await response.json()) as ContentPageSummaryOut[];
}

/** One published page for a locale, or `null` when it is not public (unpublished or unknown). */
export async function fetchContentPage(
  key: string,
  locale: string,
): Promise<ContentPagePublicOut | null> {
  const response = await fetch(
    `/api/content-pages/published/${encodeURIComponent(key)}?locale=${encodeURIComponent(locale)}`,
  );
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`Failed to load the page: ${response.status}`);
  return (await response.json()) as ContentPagePublicOut;
}
