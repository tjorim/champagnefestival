import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { getPeopleCounts } from "@/api-client/people";
import { adminTransport } from "@/lib/api/adminApi";
import { m } from "@/paraglide/messages";
import {
  fetchPeoplePage,
  type PeopleCountParams,
  type PeopleListParams,
} from "@/lib/query/adminPeopleQueries";
import { queryKeys } from "@/lib/query/queryKeys";

/** Server-owned filtering, ordering and totals; never filter a cached page locally. */
export function usePeopleListQuery(
  params: PeopleListParams,

  enabled = true,
) {
  const query = useQuery({
    queryKey: queryKeys.admin.peopleList(params),
    queryFn: ({ signal }) => fetchPeoplePage(params, signal),
    placeholderData: keepPreviousData,
    enabled,
  });
  // A disabled signed-out consumer must not expose placeholder rows.
  return { ...query, data: enabled ? query.data : undefined };
}

/** Full-result facets, independent of the visible page. Omit a facet's own filter to obtain counts for its alternative tabs. */
export function usePeopleCountsQuery(
  params: PeopleCountParams,

  enabled = true,
) {
  const query = useQuery({
    queryKey: queryKeys.admin.peopleCounts(params),
    queryFn: ({ signal }) =>
      getPeopleCounts(params, { request: adminTransport(m.admin_error_load_data()), signal }),
    enabled,
  });
  return { ...query, data: enabled ? query.data : undefined };
}
