import type { NewsItemPublicOut } from "@/api-types";

/**
 * The published press mentions (#1805), newest article first, with the title and excerpt in
 * `locale`. Empty while nothing is published.
 */
export async function fetchPublishedNews(locale: string): Promise<NewsItemPublicOut[]> {
  const response = await fetch(`/api/news/published?locale=${encodeURIComponent(locale)}`);
  if (!response.ok) throw new Error(`Failed to load the press mentions: ${response.status}`);
  return (await response.json()) as NewsItemPublicOut[];
}
