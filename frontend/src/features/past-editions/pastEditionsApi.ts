import { getPastEdition, listPastEditions } from "@/api-client/editions";
import { failedToLoad, nullWhenMissing, publicTransport } from "@/lib/api/publicTransport";
import type { Locale } from "@/paraglide/runtime";
import type { PastEditionOut, PastEditionSummaryOut } from "@/api-types";

/** The archive of previous editions: published, ended and no longer current (#1803). */
export async function fetchPastEditions(): Promise<PastEditionSummaryOut[]> {
  return listPastEditions({ request: publicTransport(failedToLoad("previous editions")) });
}

/** One archived edition, or `null` when it is not public (unknown, unpublished, current or unfinished). */
export async function fetchPastEdition(
  editionId: string,
  locale: Locale,
): Promise<PastEditionOut | null> {
  return nullWhenMissing(
    getPastEdition(
      editionId,
      { locale },
      { request: publicTransport(failedToLoad("the edition")) },
    ),
  );
}
