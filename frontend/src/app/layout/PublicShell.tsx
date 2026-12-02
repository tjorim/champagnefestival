import type { ReactNode } from "react";
import { Outlet, useMatches, useRouterState } from "@tanstack/react-router";
import { cn } from "@/lib/utils";
import { localizedPublicPath } from "@/config/localePath";
import { m } from "@/paraglide/messages";
import { getLocale } from "@/paraglide/runtime";
import { useVisualTheme } from "@/app/theme/useVisualTheme";
import ThemeSwitcher from "@/app/theme/ThemeSwitcher";
import AnnouncementBanner from "@/features/site/AnnouncementBanner";
import { PublicOfflineNotice } from "@/features/site/PublicOfflineNotice";
import { useBubblesEasterEgg } from "@/features/site/useBubblesEasterEgg";
import { useMaintenanceMode } from "@/hooks/useMaintenanceMode";
import SuspenseWithBoundary from "@/components/SuspenseWithBoundary";
import Footer from "./Footer";
import Header from "./Header";
import HeaderClassic from "./HeaderClassic";
import { PublicShellProvider } from "./PublicShellContext";
import { lazy } from "react";
import { publicPathOfflineKind } from "@/config/publicPages";
import { useOnlineStatus } from "@/hooks/useOnlineStatus";

const BubbleBackground = lazy(() => import("@/features/site/BubbleBackground"));
// Only loaded when an offline visitor opens a page that is not saved (#1808).
const PublicOfflineUnavailable = lazy(() => import("@/features/site/PublicOfflineUnavailable"));

/**
 * The frame every public page shares: skip link, header, offline notice, announcement banner,
 * footer and the preview theme switcher. The page itself renders its own `main` landmark.
 * While maintenance mode is on, the landing page shows its placeholder without the header
 * and footer; inner pages keep the frame so the privacy policy stays reachable.
 */
export function PublicShellFrame({ isHome, children }: { isHome: boolean; children: ReactNode }) {
  const { variant, setVariant } = useVisualTheme();
  const { isMaintenanceMode } = useMaintenanceMode();
  const { showBubbles, handleBrandClick } = useBubblesEasterEgg();
  const currentPath = useRouterState({ select: (state) => state.location.pathname });
  const anchorBase = isHome ? "" : localizedPublicPath("/", getLocale());
  const themeSwitcher = <ThemeSwitcher variant={variant} onChange={setVariant} />;

  if (isHome && isMaintenanceMode) {
    return (
      <>
        {children}
        {themeSwitcher}
      </>
    );
  }

  return (
    <PublicShellProvider value={{ anchorBase, currentPath }}>
      {/* Inner pages share the standalone document styling every theme already has. */}
      <div className={cn("App", !isHome && "standalone-app")}>
        <a href="#main-content" className="skip-link">
          {m.accessibility_skip_to_content()}
        </a>

        {showBubbles && (
          <SuspenseWithBoundary fallback={null} errorFallback={null}>
            <BubbleBackground />
          </SuspenseWithBoundary>
        )}

        {variant === "classic" ? <HeaderClassic /> : <Header onBrandClick={handleBrandClick} />}
        <PublicOfflineNotice />
        <AnnouncementBanner />

        {children}

        <Footer />
        {themeSwitcher}
      </div>
    </PublicShellProvider>
  );
}

/** Layout route component of the public pages: the shell around whichever page matched. */
export function PublicShell() {
  const isHome = useMatches().some((match) => match.staticData.publicHome === true);
  const online = useOnlineStatus();
  const pathname = useRouterState({ select: (state) => state.location.pathname });
  // The service worker opens this shell for a page it never saves; say so instead of a broken view.
  const unavailableOffline = !online && publicPathOfflineKind(pathname) === "online-only";
  return (
    <PublicShellFrame isHome={isHome}>
      {unavailableOffline ? (
        <SuspenseWithBoundary fallback={null} errorFallback={null}>
          <PublicOfflineUnavailable />
        </SuspenseWithBoundary>
      ) : (
        <Outlet />
      )}
    </PublicShellFrame>
  );
}
