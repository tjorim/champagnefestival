import type { PressKitItemPublicOut } from "@/api-types";

/**
 * The published press kit downloads (#1806) in their display order, with the title and description in
 * `locale`. Empty while nothing is published.
 */
export async function fetchPublishedPressKit(locale: string): Promise<PressKitItemPublicOut[]> {
  const response = await fetch(`/api/press-kit/published?locale=${encodeURIComponent(locale)}`);
  if (!response.ok) throw new Error(`Failed to load the press kit: ${response.status}`);
  return (await response.json()) as PressKitItemPublicOut[];
}
