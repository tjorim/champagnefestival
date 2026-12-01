import type { PastEditionOut, PastEditionSummaryOut } from "@/api-types";

/** The archive of previous editions: published, ended and no longer current (#1803). */
export async function fetchPastEditions(): Promise<PastEditionSummaryOut[]> {
  const response = await fetch("/api/editions/past");
  if (!response.ok) throw new Error(`Failed to load previous editions: ${response.status}`);
  return (await response.json()) as PastEditionSummaryOut[];
}

/** One archived edition, or `null` when it is not public (unknown, unpublished, current or unfinished). */
export async function fetchPastEdition(
  editionId: string,
  locale: string,
): Promise<PastEditionOut | null> {
  const response = await fetch(
    `/api/editions/past/${encodeURIComponent(editionId)}?locale=${encodeURIComponent(locale)}`,
  );
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`Failed to load the edition: ${response.status}`);
  return (await response.json()) as PastEditionOut;
}
