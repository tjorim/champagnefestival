import { useMemo } from "react";
import { navigationItems, type NavigationItem } from "@/config/navigation";
import { useOtherEventItems } from "@/hooks/useOtherEvents";
import { useLandingAnchorBase } from "./PublicShellContext";

/**
 * Site navigation without links to sections that are hidden: "Other events"
 * only appears once there is an upcoming bourse or capsule exchange to show. On an inner page
 * the anchors lead back to the landing page's sections.
 */
export function useNavigationItems(): NavigationItem[] {
  const { items } = useOtherEventItems();
  const hasOtherEvents = items.length > 0;
  const anchorBase = useLandingAnchorBase();

  return useMemo(
    () =>
      navigationItems
        .filter((item) => item.href !== "#other-events" || hasOtherEvents)
        .map((item) => (anchorBase ? { ...item, href: `${anchorBase}${item.href}` } : item)),
    [hasOtherEvents, anchorBase],
  );
}
