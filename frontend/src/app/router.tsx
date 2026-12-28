import { lazy, Suspense } from "react";
import type { QueryClient } from "@tanstack/react-query";
import type { RouteComponent } from "@tanstack/react-router";
import {
  Outlet,
  createRootRouteWithContext,
  createRoute,
  createRouter,
  lazyRouteComponent,
} from "@tanstack/react-router";

import { useLanguage } from "./layout/useLanguage";

import { validateAdminSearch } from "@/features/admin/shared/adminTableState";

import { getStoredAccessToken } from "@/config/oidc";
import { venuePlanQueryOptions } from "@/features/venue-plan/venuePlanApi";

// The live stream patches the admin collections, which pull in TanStack DB:
// load it with the admin routes, not on every public visit.
const LiveUpdatesProvider = lazy(() =>
  import("./providers/LiveUpdatesProvider").then((module) => ({
    default: module.LiveUpdatesProvider,
  })),
);

// The archive pages load on demand: they are not part of the landing page's eager bundle.
const PastEditionsRoute = lazyRouteComponent(
  () => import("@/features/past-editions/PastEditionRoutes"),
  "PastEditionsRoute",
);
const PastEditionRoute = lazyRouteComponent(
  () => import("@/features/past-editions/PastEditionRoutes"),
  "PastEditionRoute",
);

const NewsRoute = lazyRouteComponent(() => import("@/features/news/NewsRoute"), "NewsRoute");
const PressKitRoute = lazyRouteComponent(
  () => import("@/features/press-kit/PressKitRoute"),
  "PressKitRoute",
);
const PhotosRoute = lazyRouteComponent(
  () => import("@/features/photos/PhotosRoutes"),
  "PhotosRoute",
);
const PhotoAlbumRoute = lazyRouteComponent(
  () => import("@/features/photos/PhotosRoutes"),
  "PhotoAlbumRoute",
);
const ParticipantsRoute = lazyRouteComponent(
  () => import("@/features/participants/ParticipantsRoute"),
  "ParticipantsRoute",
);

/**
 * The archive's paths: the slugs of the `editions` page link (`src/config/navigation.ts`) and of the
 * backend's public page registry, one per locale. Literal types keep the router's typed paths intact;
 * a test checks them against the navigation item.
 */
export const EDITIONS_PATHS = ["/edities", "/en/editions", "/fr/editions-precedentes"] as const;
export const EDITION_PATHS = [
  "/edities/$editionId",
  "/en/editions/$editionId",
  "/fr/editions-precedentes/$editionId",
] as const;

// The text pages load on demand too (#1802).
const HistoryRoute = lazyRouteComponent(
  () => import("@/features/content-pages/ContentPageRoutes"),
  "HistoryRoute",
);
const PracticalInformationRoute = lazyRouteComponent(
  () => import("@/features/content-pages/ContentPageRoutes"),
  "PracticalInformationRoute",
);

/** The text pages' paths: the slugs of the `history` and `practical-information` page links, per locale. */
export const HISTORY_PATHS = ["/geschiedenis", "/en/history", "/fr/histoire"] as const;
export const PRACTICAL_INFORMATION_PATHS = [
  "/praktisch",
  "/en/practical-information",
  "/fr/pratique",
] as const;

/** The press mentions' paths (#1805): the slugs of the `news` page link, one per locale. */
export const NEWS_PATHS = ["/in-de-pers", "/en/in-the-news", "/fr/dans-la-presse"] as const;

/** The press kit's paths (#1806): the slugs of the `press` page link, one per locale. */
export const PRESS_PATHS = ["/pers", "/en/press", "/fr/presse"] as const;

/** The photo gallery's paths (#1807): the slugs of the `photos` page link, one per locale. */
export const PHOTOS_PATHS = ["/fotos", "/en/photos", "/fr/photos"] as const;
/** One album: the gallery's slug and the album's id, which is its stable address. */
export const PHOTO_ALBUM_PATHS = [
  "/fotos/$albumId",
  "/en/photos/$albumId",
  "/fr/photos/$albumId",
] as const;

/** The producers overview's paths (#1804): the slugs of the `participants` page link, one per locale. */
export const PARTICIPANTS_PATHS = ["/producenten", "/en/producers", "/fr/producteurs"] as const;

declare module "@tanstack/react-router" {
  interface StaticDataRouteOption {
    /** Set on the landing page's routes: the public shell then frames the home page. */
    publicHome?: boolean;
    /** Set on public pages that maintenance mode does not replace. */
    openDuringMaintenance?: boolean;
  }
}

interface RouterContext {
  queryClient: QueryClient;
}

export interface CheckInSearch {
  edition?: string;
  id?: string;
}

export interface MyRegistrationsSearch {
  edition?: string;
  token?: string;
  tab?: string;
}
export interface VenuePlanSearch {
  registration?: string;
  edition?: string;
  table?: string;
}

export function validateCheckInSearch(search: Record<string, unknown>): CheckInSearch {
  return {
    edition: typeof search.edition === "string" ? search.edition : undefined,
    id: typeof search.id === "string" ? search.id : undefined,
  };
}

export function validateMyRegistrationsSearch(
  search: Record<string, unknown>,
): MyRegistrationsSearch {
  return {
    edition: typeof search.edition === "string" ? search.edition : undefined,
    tab: typeof search.tab === "string" ? search.tab : undefined,
    token: typeof search.token === "string" ? search.token : undefined,
  };
}

interface AppRouteComponents {
  App: RouteComponent;
  /** Layout of the public pages (header, footer, banner and so on) around the matched page. */
  PublicShell: RouteComponent;
  /** What an unknown path shows: the landing page inside the public shell. */
  NotFound: RouteComponent;
  AdminPage: RouteComponent;
  CheckInRoute: RouteComponent;
  PrivacyPolicyRoute: RouteComponent;
  PebblePairRoute: RouteComponent;
  MyAccountRoute: RouteComponent;
  EmailConsentRoute: RouteComponent;
  EmailUnsubscribeRoute: RouteComponent;
  VenuePlanRoute: RouteComponent;
}

export function createAppRouter({
  App,
  PublicShell,
  NotFound,
  AdminPage,
  CheckInRoute,
  PrivacyPolicyRoute,
  PebblePairRoute,
  MyAccountRoute,
  EmailConsentRoute,
  EmailUnsubscribeRoute,
  VenuePlanRoute,
  queryClient,
}: AppRouteComponents & { queryClient: QueryClient }) {
  const rootRoute = createRootRouteWithContext<RouterContext>()({
    notFoundComponent: NotFound,
    component: function RootDocument() {
      useLanguage();
      return <Outlet />;
    },
  });

  // The header, footer, banner and theme switcher of every public page live here, once.
  const publicLayoutRoute = createRoute({
    getParentRoute: () => rootRoute,
    id: "public-layout",
    component: PublicShell,
  });

  const indexRoute = createRoute({
    getParentRoute: () => publicLayoutRoute,
    path: "/",
    staticData: { publicHome: true },
    component: App,
  });

  const adminLayoutRoute = createRoute({
    getParentRoute: () => rootRoute,
    id: "admin-layout",
    component: () => (
      <>
        <Suspense fallback={null}>
          <LiveUpdatesProvider />
        </Suspense>
        <Outlet />
      </>
    ),
  });

  const adminRoute = createRoute({
    getParentRoute: () => adminLayoutRoute,
    path: "/admin",
    validateSearch: validateAdminSearch,
    component: AdminPage,
  });

  const checkInRoute = createRoute({
    getParentRoute: () => adminLayoutRoute,
    path: "/check-in",
    validateSearch: validateCheckInSearch,
    component: CheckInRoute,
  });
  const venuePlanRoute = createRoute({
    getParentRoute: () => adminLayoutRoute,
    path: "/venue-plan",
    validateSearch: (search: Record<string, unknown>): VenuePlanSearch => ({
      edition: typeof search.edition === "string" ? search.edition : undefined,
      registration: typeof search.registration === "string" ? search.registration : undefined,
      table: typeof search.table === "string" ? search.table : undefined,
    }),
    loaderDeps: ({ search: { edition } }: { search: VenuePlanSearch }) => ({ edition }),
    context: ({ deps }) => {
      const token = getStoredAccessToken();
      return {
        venuePlanQueryOptions:
          deps.edition && token
            ? venuePlanQueryOptions(deps.edition, () => ({ Authorization: `Bearer ${token}` }))
            : undefined,
      };
    },
    loader: async ({ context }) => {
      // Best-effort prefetch only: no edition yet, or no/expired stored
      // session (role-gating still happens client-side in VenuePlanPage,
      // same as before) — just skip warming the cache, never throw and
      // block the navigation over it.
      if (!context.venuePlanQueryOptions) return;
      try {
        await context.queryClient.ensureQueryData(context.venuePlanQueryOptions);
      } catch {
        // Swallowed deliberately — VenuePlanPage's own useQuery (sharing the
        // exact same queryOptions) still runs normally and surfaces any real
        // error through its existing inline Alert.
      }
    },
    component: VenuePlanRoute,
  });

  const privacyPolicyRoute = createRoute({
    getParentRoute: () => publicLayoutRoute,
    path: "/privacy",
    staticData: { openDuringMaintenance: true },
    component: PrivacyPolicyRoute,
  });

  const pebblePairRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: "/pebble-pair",
    component: PebblePairRoute,
  });

  const myAccountRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: "/me",
    validateSearch: validateMyRegistrationsSearch,
    component: MyAccountRoute,
  });

  const emailConsentRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: "/email-consent",
    validateSearch: validateMyRegistrationsSearch,
    component: EmailConsentRoute,
  });

  const emailUnsubscribeRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: "/email-unsubscribe",
    validateSearch: validateMyRegistrationsSearch,
    component: EmailUnsubscribeRoute,
  });

  const routeTree = rootRoute.addChildren([
    createRoute({
      getParentRoute: () => rootRoute,
      path: "/signage/$channel",
      component: lazyRouteComponent(() => import("@/features/signage/SignagePage")),
    }),
    publicLayoutRoute.addChildren([
      indexRoute,
      ...(["/en", "/fr"] as const).map((path) =>
        createRoute({
          getParentRoute: () => publicLayoutRoute,
          path,
          staticData: { publicHome: true },
          component: App,
        }),
      ),
      privacyPolicyRoute,
      ...(["/en/privacy", "/fr/privacy"] as const).map((path) =>
        createRoute({
          getParentRoute: () => publicLayoutRoute,
          path,
          staticData: { openDuringMaintenance: true },
          component: PrivacyPolicyRoute,
        }),
      ),
      ...EDITIONS_PATHS.map((path) =>
        createRoute({
          getParentRoute: () => publicLayoutRoute,
          path,
          component: PastEditionsRoute,
        }),
      ),
      ...EDITION_PATHS.map((path) =>
        createRoute({
          getParentRoute: () => publicLayoutRoute,
          path,
          component: PastEditionRoute,
        }),
      ),
      ...HISTORY_PATHS.map((path) =>
        createRoute({
          getParentRoute: () => publicLayoutRoute,
          path,
          component: HistoryRoute,
        }),
      ),
      ...PRACTICAL_INFORMATION_PATHS.map((path) =>
        createRoute({
          getParentRoute: () => publicLayoutRoute,
          path,
          component: PracticalInformationRoute,
        }),
      ),
      ...PARTICIPANTS_PATHS.map((path) =>
        createRoute({
          getParentRoute: () => publicLayoutRoute,
          path,
          component: ParticipantsRoute,
        }),
      ),
      ...NEWS_PATHS.map((path) =>
        createRoute({
          getParentRoute: () => publicLayoutRoute,
          path,
          component: NewsRoute,
        }),
      ),
      ...PRESS_PATHS.map((path) =>
        createRoute({
          getParentRoute: () => publicLayoutRoute,
          path,
          component: PressKitRoute,
        }),
      ),
      ...PHOTOS_PATHS.map((path) =>
        createRoute({
          getParentRoute: () => publicLayoutRoute,
          path,
          component: PhotosRoute,
        }),
      ),
      ...PHOTO_ALBUM_PATHS.map((path) =>
        createRoute({
          getParentRoute: () => publicLayoutRoute,
          path,
          component: PhotoAlbumRoute,
        }),
      ),
    ]),
    adminLayoutRoute.addChildren([adminRoute, checkInRoute, venuePlanRoute]),
    pebblePairRoute,
    myAccountRoute,
    emailConsentRoute,
    emailUnsubscribeRoute,
  ]);

  return createRouter({
    routeTree,
    basepath: import.meta.env.BASE_URL,
    context: { queryClient },
  });
}
