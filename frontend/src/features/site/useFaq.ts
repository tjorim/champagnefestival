import { listActiveFaqItems } from "@/api-client/faq";
import { failedToLoad, publicTransport } from "@/lib/api/publicTransport";
import type { FaqItemPublicOut } from "@/api-types";
/**
 * useFaq — active FAQ items for the public FAQ section, sourced from the
 * admin-editable /api/faq/active endpoint rather than hardcoded per-locale
 * translation strings. Each item is resolved server-side to the current
 * locale; an item that is not fully translated into this locale comes back in
 * Dutch rather than being omitted.
 */

import { useQuery } from "@tanstack/react-query";
import { getLocale, type Locale } from "@/paraglide/runtime";
import { queryKeys } from "@/lib/query/queryKeys";

export type PublicFaqItem = FaqItemPublicOut;

export async function fetchFaqItems(locale: Locale): Promise<PublicFaqItem[]> {
  return listActiveFaqItems({ locale }, { request: publicTransport(failedToLoad("FAQ")) });
}

export interface FaqState {
  items: PublicFaqItem[];
  /** True once the fetch has settled (success or failure). */
  isLoaded: boolean;
  /** True when the fetch itself failed — false while loading or once genuinely empty. */
  hasLoadError: boolean;
}

export function useFaq(): FaqState {
  const locale = getLocale();
  const query = useQuery({
    queryKey: queryKeys.faq(locale),
    queryFn: () => fetchFaqItems(locale),
    staleTime: 5 * 60 * 1000,
    retry: false,
  });

  return {
    items: query.data ?? [],
    isLoaded: query.status !== "pending",
    hasLoadError: query.isError,
  };
}
