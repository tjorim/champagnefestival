/**
 * Who sees the maintenance page instead of a public page. A signed-in administrator
 * gets the website itself while maintenance mode is on, so they can check it
 * before opening it to visitors.
 *
 * This only decides what to draw: the public API serves the same data to
 * everyone, with or without maintenance mode.
 */

import { useEffect, useRef } from "react";
import { useAuth } from "@/app/providers/AuthContext";
import { useMaintenanceMode } from "@/hooks/useMaintenanceMode";

/**
 * Call this from one place only, the public shell: it also renews an expired session.
 *
 * @param closable whether maintenance mode closes the current page at all.
 */
export function useMaintenanceGate(closable: boolean): {
  showMaintenancePage: boolean;
  /** The page is shown to an administrator although visitors get the maintenance page. */
  isPreview: boolean;
} {
  const { isMaintenanceMode, isSwitchedOn } = useMaintenanceMode();
  const { isAuthenticated, isLoading, hasRole, renewSession } = useAuth();
  const admin = hasRole("admin");
  // An unreachable backend also shows the maintenance page; there is nothing to preview then.
  const previewing = closable && isSwitchedOn;

  // Access tokens are short-lived and nothing renews an expired one on a public page, so an
  // administrator coming back later would get the maintenance page. Try one silent renewal.
  const renewalNeeded = previewing && admin && !isLoading && !isAuthenticated;
  const attempted = useRef(false);
  useEffect(() => {
    if (!renewalNeeded || attempted.current) return;
    attempted.current = true;
    void renewSession();
  }, [renewalNeeded, renewSession]);

  const isPreview = previewing && isAuthenticated && admin;
  return { showMaintenancePage: closable && isMaintenanceMode && !isPreview, isPreview };
}
