import { useQuery } from "@tanstack/react-query";
import { getLocale } from "@/paraglide/runtime";
import { queryKeys } from "@/lib/query/queryKeys";
import { fetchParticipants } from "./participantsApi";

/**
 * The producers overview. It also tells the navigation whether the "Producers" page exists, so the
 * header, the footer and the page itself share one request.
 */
export function useParticipants() {
  const locale = getLocale();
  return useQuery({
    queryKey: queryKeys.participants(locale),
    queryFn: () => fetchParticipants(locale),
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
}
