import { getSettings } from "@/api-client/settings";
import { publicTransport } from "@/lib/api/publicTransport";
import type { AppSettingsOut } from "@/api-types";
/**
 * useMaintenanceMode — whether the public site should show the maintenance
 * placeholder instead of the full marketing page.
 *
 * Fails closed on a cold load during a genuine backend outage: the rest of
 * the public site (editions, schedule, registration) all depend on the same API, so if
 * `/api/settings` itself can't be reached, showing the static placeholder
 * is a better experience than a half-broken page. Client errors do not prove
 * maintenance is enabled, though, and a previously loaded value is retained
 * through transient failures.
 *
 * An already-open tab should also notice reasonably soon when an admin
 * flips the switch, so — unlike every other query in the app — this one
 * opts back into refetch-on-window-focus (the QueryClient default disables
 * it globally) and polls on an interval, on top of a short staleTime.
 */

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { queryKeys } from "@/lib/query/queryKeys";

export type ApiAppSettings = AppSettingsOut;

export const FALLBACK_APP_SETTINGS: ApiAppSettings = {
  member_limit: null,
  member_inactivity_months: null,
  stamp_card_type_id: null,
  updated_at: "",
  maintenance_mode: false,
  public_email: "",
  public_phone: "",
  facebook_url: "",
};

export class SettingsHttpError extends Error {
  readonly status: number;

  constructor(status: number) {
    super(`Failed to load settings: ${status}`);
    this.name = "SettingsHttpError";
    this.status = status;
  }
}

export async function fetchAppSettings(): Promise<ApiAppSettings> {
  const api = await getSettings({
    request: publicTransport(({ status }) => new SettingsHttpError(status)),
  });
  return { ...FALLBACK_APP_SETTINGS, ...api };
}

function useSettingsQuery() {
  return useQuery({
    queryKey: queryKeys.maintenanceMode,
    queryFn: fetchAppSettings,
    staleTime: 15 * 1000,
    refetchInterval: (query) =>
      query.state.fetchFailureCount === 0
        ? 60 * 1000
        : Math.min(60 * 1000 * 2 ** query.state.fetchFailureCount, 5 * 60 * 1000),
    refetchOnWindowFocus: true,
    retry: (failureCount, error) =>
      !(error instanceof SettingsHttpError && error.status < 500) && failureCount < 2,
  });
}

export function usePublicSettings(): ApiAppSettings {
  const query = useSettingsQuery();
  return query.data ?? FALLBACK_APP_SETTINGS;
}

export function useMaintenanceMode(): {
  isMaintenanceMode: boolean;
  /** An administrator turned maintenance mode on, as opposed to the fail-closed case. */
  isSwitchedOn: boolean;
  isLoaded: boolean;
} {
  const query = useSettingsQuery();
  // Whether the last failure closes the site: a server or network error does, a client error does not.
  const failure = query.isError
    ? !(query.error instanceof SettingsHttpError && query.error.status < 500)
    : undefined;
  // A retry with nothing loaded clears the error while it runs, so the last answer has to be
  // remembered. Without that the page swaps during every retry, and the page swapped in requests
  // the settings again.
  const [lastFailure, setLastFailure] = useState(false);
  if (failure !== undefined && failure !== lastFailure) setLastFailure(failure);

  return {
    isMaintenanceMode: query.data?.maintenance_mode ?? failure ?? lastFailure,
    isSwitchedOn: query.data?.maintenance_mode === true,
    isLoaded: query.status !== "pending",
  };
}
