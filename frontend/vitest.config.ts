import { paraglideVitePlugin } from "@inlang/paraglide-js";
import reactPlugin from "@vitejs/plugin-react";
import { resolve } from "node:path";
import { defineConfig } from "vitest/config";

// Paraglide 3 compiles messages to virtual modules and rewrites `m.key()` calls in the importing
// source, which bypasses `vi.mock("@/paraglide/messages")` and leaves the mocked runtime without
// the exports the generated code needs. Tests therefore compile real message modules into their
// own directory (so the build, dev server and `tsc` keep using `src/paraglide`) and `@/paraglide`
// resolves there during tests. Remove this when the mocks no longer need it.
const paraglideTestDir = resolve(import.meta.dirname, ".vitest/paraglide");

// Tests in a `.test.ts` file run in plain Node: no simulated browser, no mock server, and files share a worker. These
// need one of the three, because they touch the DOM, call the mocked API or change global state.
const browserTests = [
  "tests/app/searchParams.test.ts",
  "tests/config/localePath.pages.test.ts",
  "tests/config/localePath.test.ts",
  "tests/config/oidc.test.ts",
  "tests/config/publicPages.test.ts",
  "tests/features/admin/content/PolicyManagement.test.ts",
  "tests/features/admin/registrations/useRegistrationListQuery.test.ts",
  "tests/features/admin/shared/AnnouncementManagement.test.ts",
  "tests/features/admin/shared/adminRegistrationApi.test.ts",
  "tests/features/admin/shared/columnVisibility.test.ts",
  "tests/features/admin/shared/csvExport.test.ts",
  "tests/features/admin/shell/useAdminQueries.test.ts",
  "tests/features/admin/shell/useAdminRegistrationActions.test.ts",
  "tests/features/admin/shell/useAdminSessionRecovery.test.ts",
  "tests/features/admin/venue/adminVenueCollections.test.ts",
  "tests/features/signage/export.test.ts",
  "tests/hooks/useActiveEdition.scope.test.ts",
  "tests/hooks/useActiveEdition.test.ts",
  "tests/hooks/usePushSubscription.test.ts",
  "tests/hooks/useTodayKey.test.ts",
  "tests/lib/api/adminApi.test.ts",
  "tests/lib/api/adminFetch.people.test.ts",
  "tests/lib/api/adminFetch.registrations.test.ts",
  "tests/lib/api/apiErrors.test.ts",
  "tests/lib/api/apiErrors.volunteerConflict.test.ts",
  "tests/lib/api/editionsApi.test.ts",
  "tests/lib/api/eventWire.test.ts",
  "tests/lib/api/generatedResponses.test.ts",
  "tests/lib/api/myVolunteerApi.test.ts",
  "tests/lib/api/operationTransports.test.ts",
  "tests/lib/api/operationWrites.test.ts",
  "tests/lib/api/publicOffline.test.ts",
  "tests/lib/collections/adminOrganizationsCollection.test.ts",
  "tests/lib/collections/adminRegistrationsCollection.liveEvents.test.ts",
  "tests/lib/collections/adminRegistrationsCollection.test.ts",
  "tests/lib/collections/adminTablesCollection.test.ts",
  "tests/lib/editions/editionArtwork.test.ts",
  "tests/lib/editions/pastEditionName.test.ts",
  "tests/lib/press-kit/pressKitFile.test.ts",
  "tests/mocks/mswFixtures.test.ts",
  "tests/mocks/publicHandlers.test.ts",
  "tests/sw/public.test.ts",
  "tests/sw/signage.test.ts",
];

export default defineConfig({
  plugins: [
    // oxlint-disable-next-line @typescript-eslint/no-explicit-any -- paraglide plugin types don't match vitest's plugin type
    paraglideVitePlugin({
      project: "./project.inlang",
      outdir: paraglideTestDir,
      outputStructure: "message-modules",
      strategy: ["custom-localePath", "localStorage", "preferredLanguage", "baseLocale"],
    }) as any,
    reactPlugin(),
  ],
  resolve: {
    alias: [
      { find: /^@\/paraglide(\/|$)/, replacement: `${paraglideTestDir}$1` },
      { find: "@", replacement: resolve(import.meta.dirname, "src") },
    ],
  },
  test: {
    globals: true,
    // A worker per CPU in CI, where nothing else runs. Vitest's default leaves one idle.
    maxWorkers: process.env.CI ? "100%" : undefined,
    // A CI runner is sometimes five times slower than usual, and a test that only needs time is not a failure.
    testTimeout: 20_000,
    projects: [
      {
        extends: true,
        test: {
          name: "logic",
          include: ["tests/**/*.test.ts", "scripts/**/*.test.{ts,mjs}"],
          exclude: browserTests,
          environment: "node",
          isolate: false,
        },
      },
      {
        extends: true,
        test: {
          name: "browser",
          include: ["tests/**/*.test.tsx", ...browserTests],
          environment: "happy-dom",
          environmentOptions: {
            happyDOM: {
              settings: { device: { prefersColorScheme: "dark" } },
            },
          },
          setupFiles: ["./tests/setup.ts"],
        },
      },
    ],
    coverage: {
      provider: "v8",
      include: ["src/**"],
      // *.md: a README among the sources is not code (V8 coverage would try to parse it).
      exclude: [
        "src/paraglide/**",
        "src/api-client/**",
        "src/main.tsx",
        "src/assets/**",
        "src/**/*.md",
      ],
      reporter: ["text", "lcov"],
      // Floors just below the measured totals (statements 68.49, branches 64.29, functions 68.54, lines 70.75), so
      // coverage cannot regress unnoticed. Raise them as tests are added; never lower them to land a change.
      thresholds: { statements: 68, branches: 64, functions: 68, lines: 70 },
    },
  },
});
