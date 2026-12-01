import { useMemo } from "react";
import { usePastEditions } from "@/features/past-editions/usePastEditions";

/**
 * Ids of the page links in `navigationItems` whose page is published. This is the one place
 * that decides it, so the header, mobile menu and footer can never disagree. Each page adds
 * its own source here as it ships:
 *
 * - `editions` is published once at least one finished edition is public (#1803), which is
 *   what `GET /api/editions/past` lists. While that request is pending, or fails, the link
 *   stays out rather than leading to a page that may not exist.
 */
export function usePublishedPages(): ReadonlySet<string> {
  const { data: pastEditions } = usePastEditions();
  const hasPastEditions = (pastEditions?.length ?? 0) > 0;
  return useMemo(() => new Set(hasPastEditions ? ["editions"] : []), [hasPastEditions]);
}
