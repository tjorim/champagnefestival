import { useQuery } from "@tanstack/react-query";
import { getLocale } from "@/paraglide/runtime";
import { queryKeys } from "@/lib/query/queryKeys";
import { fetchPublishedNews } from "./newsApi";

/**
 * The published press mentions. It also tells the navigation whether the "In the news" page
 * exists, so the header, the footer and the page itself share one request.
 */
export function usePublishedNews() {
  const locale = getLocale();
  return useQuery({
    queryKey: queryKeys.news(locale),
    queryFn: () => fetchPublishedNews(locale),
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
}
