import { useQuery } from "@tanstack/react-query";
import { getLocale } from "@/paraglide/runtime";
import { queryKeys } from "@/lib/query/queryKeys";
import { fetchPastEdition, fetchPastEditions } from "./pastEditionsApi";

/**
 * The public archive list. It also tells the navigation whether the "Previous editions" page
 * exists, so the header, the footer and the page itself share one request.
 */
export function usePastEditions() {
  return useQuery({
    queryKey: queryKeys.pastEditions,
    queryFn: fetchPastEditions,
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
}

export function usePastEdition(editionId: string) {
  const locale = getLocale();
  return useQuery({
    queryKey: queryKeys.pastEdition(editionId, locale),
    queryFn: () => fetchPastEdition(editionId, locale),
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
}
