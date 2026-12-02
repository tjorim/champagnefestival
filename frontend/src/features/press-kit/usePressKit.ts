import { useQuery } from "@tanstack/react-query";
import { getLocale } from "@/paraglide/runtime";
import { queryKeys } from "@/lib/query/queryKeys";
import { fetchPublishedPressKit } from "./pressKitApi";

/**
 * The published press kit downloads. It also tells the navigation whether the page has anything
 * to show, so the header, the footer and the page itself share one request.
 */
export function usePublishedPressKit() {
  const locale = getLocale();
  return useQuery({
    queryKey: queryKeys.pressKit(locale),
    queryFn: () => fetchPublishedPressKit(locale),
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
}
