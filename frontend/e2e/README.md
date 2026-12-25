# E2E tests

Playwright, config in `../playwright.config.ts`. Tests run against a build of the app with the
mock API inside (`../vite.e2e.config.ts`, built into `node_modules/.e2e-dist`), so no real backend
is needed. Every run builds the app and starts its own server.

The build also serves `/e2e/mocks.js` (`mocks.ts`): the running mock worker and its data, for specs
that change what the mocked API answers. A dev server has no such file.

## Failure feedback

Pull-request CI stops the standard Playwright run after three failed test cases
(after the existing one retry per case). This bounds repeated failures across
theme/viewport matrices. The separate signage run (`playwright.signage.config.ts`)
has no failure limit. Main, manual and local runs retain the full suite. Assertion and test timeouts are
unchanged.

For diagnosis, run the affected files with `--retries=0 --max-failures=1`, fix the
first failure, then rerun the relevant matrix. Tests for a particular admin
section should open `/admin?section=...`; `/admin` intentionally opens My tasks.

## CI sharding

`Frontend CI` splits the Playwright run over three runners (`--shard=N/3`, four workers each) and
runs the production signage suite (`playwright.signage.config.ts`) on its own runner at the same
time. Several workers share a runner well because a build loads as a handful of static files; the
dev server sent every module separately and was the bottleneck.
Playwright shards by spec file and adds the `setup` project to every shard that has
authenticated specs. The `Frontend / E2E Tests (Chromium)` job aggregates all of them
and fails if any shard or the signage run failed, was cancelled or did not run.

Each shard uploads its own HTML report (`playwright-report-N`, with traces for retried
tests) and the signage run uploads `playwright-report-signage`. There is no merged report: a
failing shard's job names the report to open. Changing the shard count means editing the
matrix, the `--shard=N/3` flags and the job name in `.github/workflows/frontend-ci.yml`.

Pull requests and pushes to `main` run the default theme only; the other themes are
temporary and only manual runs (`workflow_dispatch`) cover all of them (553 tests, about
40 min serial, which exceeded the old 30 min single-job timeout).

### Repeated viewport and theme matrices

Specs that repeat one scenario over widths, colour schemes or zoom levels keep only the
variants that exercise a different layout. 1280, 1366 and 1440px share one layout, so
the extra widths and the full width × zoom grids were dropped; the narrowest and widest
effective viewports stay. The theme specs (`THEME_VARIANTS` in `variants.ts`) run a wide
light and a narrow dark variant per theme instead of all four width × scheme pairs; the
axe scans keep covering contrast in light, dark and narrow. When you add a repeated spec,
reuse `THEME_VARIANTS` or list only the viewports that differ.

Measured locally with four workers on the default theme (mocked API, 4-core laptop):

|                      | Tests | Summed test time | Wall time |
| -------------------- | ----- | ---------------- | --------- |
| Before (after #1470) | 270   | 1565 s           | 7.2 min   |
| After                | 217   | 1213 s           | 4.9 min   |

### Unmocked requests

A request that the MSW worker never answers falls through to the Vite preview proxy and logs
`vite http proxy error` (`ECONNREFUSED` without a backend). This happens when a test ends
or closes its context while the page still has a request in flight. Wait for the response
(`page.waitForResponse`) before the test ends. To find offenders, serve the build with the
`/api` proxy target pointed at a port with no listener and grep its log for
`proxy error`. The main suite should log none.

## Seeding mock state

The MSW service worker owns `/api`, so `page.route` cannot override it. Public state
the default handlers hard-code is seeded in `localStorage` before load (use
`page.addInitScript`): `msw:maintenance` (`"true"` shows the maintenance page) and
`msw:announcements` (a JSON array for `/api/announcements/active`). See
`custom-views.spec.ts`.

## Admin dashboard auth

For ordinary manual debugging in your own browser, run Vite with
`DEV_AUTH_BYPASS_TOKEN=dev-token pnpm dev`, run the backend in development with
the same token, then open <http://localhost:5173/admin>. The Vite dev server
seeds the OIDC session before the application loads and authenticates proxied
API calls. No special login URL is needed. See
[local admin setup](../../README.md#local-admin-sign-in-without-keycloak).

For authenticated e2e coverage, leave that frontend opt-in unset and use
Playwright's authenticate-once/storageState pattern:

- **New authenticated e2e specs**: name the file `*.authenticated.spec.ts`. It
  automatically runs under the `chromium-admin` project (see
  `playwright.config.ts`), which depends on the `setup` project
  (`auth.setup.ts`) and loads its `storageState`. See
  `admin-dashboard.authenticated.spec.ts` for the pattern. Existing specs are
  unaffected — the default `chromium` project still hits the real login flow,
  which is what `admin.spec.ts`'s "shows login prompt when not authenticated"
  test needs.

- **Optional separate Playwright browser window**:
  ```bash
  pnpm dev                                    # terminal 1
  pnpm exec playwright test --project=setup   # once, generates e2e/.auth/admin.json
  node e2e/open-admin.mjs                     # terminal 2 — opens a logged-in window
  ```

`auth.setup.ts` seeds the same `oidc.user:<authority>:<client_id>` localStorage
entry a real login would leave behind. By default it uses this repo's own MSW
happy-path token (`mock-access-token` — see `src/mocks/handlers/admin/auth.ts`'s
`validAdminTokens`), so it authenticates against the mocks with zero setup.
To instead point at a real running backend, set `DEV_AUTH_BYPASS_TOKEN` to the
same value before running the setup step _and_ before starting the backend
(see the root `AGENTS.md` and `backend/app/core/oidc.py`'s
`_DEV_BYPASS_CLAIMS`) — that value then flows through as the session's
Authorization header instead.

After saving that auth-only state, setup visits the registrations screen and
verifies both the authenticated admin root and its search control. This bounded
cold-start phase has a 90-second overall setup timeout and 60-second readiness
assertions. It completes the first heavy load before functional assertions start; individual test timeouts and assertions are unchanged. Saving
state before this visit keeps navigation preferences out of the shared fixture.

This is test/dev tooling only — `frontend/src/config/oidc.ts` and
`frontend/src/app/providers/AuthContext.tsx` are untouched, and the normal login
flow works exactly as before when neither the Vite dev-session opt-in nor
the authenticated Playwright project is used.

## Accessibility scans

`accessibility.spec.ts` (public routes) and `accessibility.authenticated.spec.ts`
(admin shell) run `@axe-core/playwright` with the `wcag2a`, `wcag2aa`, `wcag21a` and
`wcag21aa` tags in three scenarios: light, dark (via `emulateMedia`) and a 375px-wide
viewport. Shared helpers live in `axe.ts`. To cover a new route, add it to the
route list in the matching spec.

The default `refresh` theme is scanned on every route. The other visual themes in
`src/config/visualThemes.json` are scanned on the routes marked `allThemes` (`/`,
`/check-in`) and on `/admin`, with the theme seeded in `localStorage` before load. Only
themes whose `colorMode` is `system` run both light and dark; fixed-mode themes run their
own mode plus the narrow scenario. A new theme in the JSON file is picked up automatically.

A violation that cannot be fixed yet is recorded in `ALLOWED_VIOLATIONS` in `axe.ts`,
keyed by `theme|route|scenario`, each with a reason. Fix the cause and delete the entry
instead of adding more; anything not listed fails the run. Contrast beyond what axe can
compute and screen-reader behavior still need manual review.

## Concurrent development servers

Every checkout gets its own port, derived from its path, so worktrees can run the suite side by
side without testing each other's code. `PLAYWRIGHT_PORT=5174 pnpm test:e2e` overrides it.
The same port is used for the served build and Playwright's base URL; strict-port mode stops a
newly started server from silently moving to a different port.

## Production signage worker

`pnpm exec playwright test --config playwright.signage.config.ts` builds and
serves the production app on port 5178, testing the shared worker without MSW.
This runs separately in CI after the standard browser suite.

## What CI runs

Most specs repeat across the nine visual themes, both colour schemes and two widths. To keep
feedback fast, pull request runs skip every title containing `classic`, `riviera`, `cuvee`,
`remuage`, `millesime`, `rose`, `affiche` or `billet` (`--grep-invert`, set in `.github/workflows/frontend-ci.yml`), which
leaves the default `refresh` theme at every width and colour scheme. Pushes to `main` and manual
runs (`gh workflow run frontend-ci.yml --ref <branch>`) run all themes, so run that before merging
a change to themes, CSS layers or shared UI. Name theme-specific test titles after the theme so
the filter applies to them. A job-level timeout stops a run that hangs.

## Public offline mode

`pnpm exec playwright test --config playwright.signage.config.ts public-offline.spec.ts`
builds the production app and exercises its real service worker, independently
of MSW. One online visit warms the shell and public information; Playwright then
sets the context offline and reloads, checking FAQ, schedule, venue, contact,
cache timestamp and refused form submission. The production-worker CI job runs
this alongside signage playback.

### API fixture contracts

Browser specs are included in `pnpm typecheck`. Type successful MSW responses with
an explicit generated response type from `@/api-types`; retain module types when
loading MSW through a dynamic browser import. Unit-test handlers use
`jsonResponse<GeneratedResponse>` from `@/mocks/response`, which requires an
explicit type argument. Include the API's required metadata and nested fields.

Deliberately malformed, legacy-incomplete, error and unreachable control fixtures
may use raw `HttpResponse.json` with an inline `Fixture exception:` comment that
explains the particular exception. `tests/types/fixtureContracts.test.ts` checks
that test-local response calls are typed or explicitly exceptional; compile-only
negative fixtures ensure API drift is rejected. Keep assertions and meaningful
fixture values when completing a response shape.
