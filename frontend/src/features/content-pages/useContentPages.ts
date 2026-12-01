import { useQuery } from "@tanstack/react-query";
import { getLocale } from "@/paraglide/runtime";
import { queryKeys } from "@/lib/query/queryKeys";
import { fetchContentPage, fetchPublishedContentPages } from "./contentPagesApi";

/**
 * The published text pages. It also tells the navigation which page links exist, so the header,
 * the footer and the pages themselves share one request.
 */
export function usePublishedContentPages() {
  return useQuery({
    queryKey: queryKeys.contentPages,
    queryFn: fetchPublishedContentPages,
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
}

export function useContentPage(key: string) {
  const locale = getLocale();
  return useQuery({
    queryKey: queryKeys.contentPage(key, locale),
    queryFn: () => fetchContentPage(key, locale),
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
}
