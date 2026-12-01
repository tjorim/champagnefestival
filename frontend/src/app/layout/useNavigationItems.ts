import { useMemo } from "react";
import { navigationItems, resolveNavigation, type ResolvedNavigation } from "@/config/navigation";
import { useOtherEventItems } from "@/hooks/useOtherEvents";
import { getLocale } from "@/paraglide/runtime";
import { useCurrentPath, useLandingAnchorBase } from "./PublicShellContext";
import { usePublishedPages } from "./usePublishedPages";

/**
 * Site navigation for the header, mobile menu and footer: the page links of published pages
 * and the landing page's sections, without links to sections that are hidden ("Other events"
 * only appears once there is an upcoming bourse or capsule exchange to show). On an inner page
 * the anchors lead back to the landing page's sections.
 */
export function useNavigationItems(): ResolvedNavigation {
  const { items } = useOtherEventItems();
  const hasOtherEvents = items.length > 0;
  const anchorBase = useLandingAnchorBase();
  const currentPath = useCurrentPath();
  const publishedPages = usePublishedPages();
  const locale = getLocale();

  return useMemo(
    () =>
      resolveNavigation(navigationItems, {
        locale,
        currentPath,
        anchorBase,
        hasOtherEvents,
        publishedPages,
      }),
    [locale, currentPath, anchorBase, hasOtherEvents, publishedPages],
  );
}
