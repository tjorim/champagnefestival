# AGENTS.md

## Project overview

Champagnefestival is the website, reservation and check-in system of the Champagnefestival: a React 19 + Vite +
TypeScript 7 single-page app (`frontend/`), a FastAPI + SQLAlchemy backend (`backend/`) whose OpenAPI document drives the
frontend's generated API types, an Android app for event days (`android/`) and an experimental Pebble companion (`pebble/`).
Toolchain versions live in `frontend/.node-version`, the `packageManager` field of `frontend/package.json` and
`backend/pyproject.toml`; see `docs/toolchain.md` for the coordinated rollout.

## Repository layout

- `frontend/` contains the web app; `frontend/src/` is laid out as described in `docs/ARCHITECTURE.md` (`app/`, `features/<domain>/`, `components/`, `hooks/`, `lib/`, `mocks/`, `config/`, `types/`, `styles/`), with tests under `frontend/tests/` mirroring `src/` and end-to-end specs in `frontend/e2e/`
- `backend/` contains the FastAPI service; `backend/app/` is laid out as described in `docs/ARCHITECTURE.md` (`core/`, `db/`, `models/`, `schemas/`, `routers/`, `services/`, `mcp/`, `middleware/`), with tests under `backend/tests/` mirroring `app/`
- `android/` contains the event-day Android app
- `pebble/` contains an experimental, unshipped Pebble (Alloy) companion app scaffold — see `pebble/README.md` (tracks issue #757)
- `docs/` holds operational contracts, decisions and the product audit; `scripts/` the release tooling
- `infra/` holds deployment configuration; production hosting for `champagnefestival.tjor.im` is handled by the separate infra stack in `/opt/apps/infra`
- Frontend builds write to `frontend/dist`; in production, Caddy serves this content from `/srv/champagnefestival`

### Uploaded files

Logos, edition artwork, signage and news images, the private press kit files and the private photo album renditions
follow `docs/file-storage-contract.md`: fresh names, write before commit and delete
after commit, every change under its feature's advisory lock (1194, 1224,
1261, 1805, 1806, 1807), and no dot-entries. The apps backup depends on these rules and lock
keys; keep new file-backed features inside them.

### Source of truth

- `VERSION` (repo root) for the app version — see "Release"
- `frontend/src/config/navigation.ts` for site navigation
- `frontend/messages/` for translation content
- `frontend/src/components/ResponsiveImage.tsx` for shared image behavior
- `backend/` for API shapes: `frontend/openapi.json` is the committed OpenAPI document (`uv run python -m app.openapi_export`), `frontend/src/api-schema/` is generated from it by Orval, and `frontend/src/api-types.ts` is the one place screens import API types from
- `frontend/src/lib/api/adminApi.ts` and `frontend/src/features/admin/shared/adminRegistrationApi.ts` for admin API integration
- `docs/floor-plan-coordinates.md` for the `Table`/`Area` `x`/`y`/`rotation` coordinate contract
- `docs/product-audit-2026-08.md` for the combined product audit, feature-request scope, dependencies, and preferred implementation order

## Commands

### Frontend (`cd frontend`)

```bash
pnpm dev
pnpm lint
pnpm format         # rewrites files in place
pnpm format:check   # what CI runs — fails on unformatted files, doesn't rewrite
pnpm format:repo    # same for ../.github, ../scripts and the root JSON files (format:repo:check in CI)
pnpm typecheck      # includes api:check
pnpm api:generate   # rewrites openapi.json (needs uv), src/api-schema/ and src/api-client/
pnpm api:check      # fails when src/api-schema/ or src/api-client/ is stale against openapi.json
pnpm test             # Vitest (happy-dom); `pnpm run test --coverage` also checks the thresholds in vitest.config.ts
pnpm build
```

### Backend (`cd backend`)

```bash
uv run uvicorn app.main:app --reload
uv run ruff check .
uv run ruff format --check .  # what CI runs; includes tests and migrations
uv run ty check .
uv run pytest           # the full suite runs a worker per CPU, a selection runs serially (`-n` overrides)
uv run pytest --cov     # the coverage floor (`fail_under` in pyproject.toml) is what CI enforces
uv run alembic upgrade head
```

Do not hand-edit generated or synced files: `frontend/openapi.json`, `frontend/src/api-schema/`, `frontend/src/api-client/` and `frontend/src/paraglide/`
(see "API contract"), or the `version` field of `frontend/package.json` (see "Release").

Other frontend scripts follow the shared names: `test:watch`, `test:e2e`, `test:compatibility` (+ `:runtime`, `:browsers`),
`bundle:check`, `bundle:report`, `bundle:test`, `locale:audit`, `check-message-parity`, `paraglide:compile` and
`ui:check`, `ui:test`, `ui:usage`, `ui:upstream`, `ui:diff`, `ui:record`.

> **Prerequisites:** none. Tests and a local dev instance both run on SQLite by default, so no
> container is needed. The suite takes under two minutes that way (about four on PostgreSQL).
> Production runs on PostgreSQL and CI runs the whole suite against it too. What SQLite cannot
> do, `app/db/sqlite_compat.py` and `app/db/sqlite_functions.py` stand in for: UTC datetimes, foreign
> keys, the `pg_trgm`/`unaccent` search functions and their triggers, and an in-process
> `pg_notify` that reaches the live-update stream on commit. Tests that exercise real
> PostgreSQL behaviour (concurrent sessions and locks, the Alembic migrations, the ledger
> trigger, LISTEN reconnects) are marked `requires_postgres` and skip on SQLite. SQLite cannot
> relay across processes, so a SQLite dev instance is single-process.
>
> For a dev instance set `DATABASE_URL=sqlite+aiosqlite:///./dev.db`; the schema is created at
> startup. `create_all` never alters an existing table, so delete the file after a model change.
>
> To run against PostgreSQL instead, start one with `docker compose up db -d` from the repo root
> (uses `docker-compose.yml`) and set `DATABASE_URL` and `TEST_DATABASE_URL` to
> `postgresql+asyncpg://postgres:postgres@localhost:5432/test_champagne`.
>
> Auth doesn't require a local Keycloak/IdP — set `DEV_AUTH_BYPASS_TOKEN` to any
> string and pass it as `Authorization: Bearer <value>`; it's treated as a fixed
> dev user with the admin and volunteer realm roles. Refuses to start if set
> outside `ENVIRONMENT=development`.
>
> For manual UI work, start Vite with the same `DEV_AUTH_BYPASS_TOKEN`; opening
> `http://localhost:5173/admin` in any browser is then already signed in as that
> dev user. The Vite dev server seeds the session and authenticates proxied API
> calls; production builds and `pnpm preview` do not enable it. See the root
> README's "Local admin sign-in without Keycloak" section.
>
> Authenticated browser tests retain `frontend/e2e/auth.setup.ts` and Playwright's
> standard `storageState` pattern (https://playwright.dev/docs/auth), with no
> application-code bypass. See `frontend/e2e/README.md`.

## Conventions

### Code style

- Do not commit automatically unless explicitly asked
- Client code uses the API's own shapes: the types generated from `frontend/openapi.json` (via `@/api-types`) are the client types, with their snake_case field names (`start_date`, `table_type_id`, `width_m`), and responses are read as they arrive. There is no per-field mapper and no camelCase copy of an API record. camelCase is for values that exist only in the interface (component props, form state, local variables); a form draft that is sent to the API is built from, or typed as, the generated request type. Do not declare a hand-written type for an API record
- Follow `backend/README.md` ("Request schema conventions") for create/update schemas; reuse `backend/app/schemas/types.py` constraints and keep defaults and nullability explicit.
- For every new or changed write operation, document its retry-safety decision in `docs/retry-safety.md`; do not advertise or automatically retry a write unless its documented strategy is implemented and tested
- Never render `error.message` (or a backend `detail`) in the interface: it is English diagnostics. Show `apiErrorMessage(error, m.<translated operation fallback>())` from `frontend/src/lib/api/apiErrors.ts`, and give errors the interface can explain a stable `code` in the backend (`ApiHTTPException`; see `backend/README.md`, "Error codes")

### Styling and UI

Tailwind v4 and Base UI are the frontend stack; Bootstrap was removed in #1111
(guide: `docs/frontend-ui.md`).

- UI is built from Base UI primitives in `frontend/src/components/ui/` styled
  with unprefixed Tailwind utilities (for example `flex gap-2 hover:bg-primary`).
  Tailwind preflight is the reset. Utilities are not `!important`.
- Cascade layers are declared in `frontend/src/styles/tailwind.css`, lowest to
  highest: `theme`, `base`, `vendor`, `components`, `utilities`. Leaflet
  CSS goes in `vendor`; runtime themes (`frontend/public/themes/*.css`),
  `admin.css`, other component stylesheets and the `data-slot` rules in
  `tailwind.css` go in `components`. A utility on an element therefore beats all
  of them without specificity tricks. Any new stylesheet must declare its rules
  inside one of those layers, never unlayered (unlayered CSS beats every layer).
- Use semantic colours from `frontend/src/styles/tailwind.css`, mapped to the
  active runtime theme. Do not use raw palette colours, arbitrary values or
  inline styles. Dynamic positioning needs a deliberate, narrow lint exception
  (a scoped `oxlint-disable` comment with a justification; floor-plan
  coordinates, saved colours and data-derived ratios are the existing cases).
- Before implementing or restyling UI, inspect existing shared components and
  check the configured shadcn/Base UI registry and official documentation for
  an existing component, variant or behaviour. Reuse or generate the supported
  implementation first; add custom code only for requirements it does not cover.
  Apply shared improvements consistently to the relevant consumers.
- Generate Base UI primitives on demand with `cd frontend && pnpm exec shadcn
  add <component>` using the committed `components.json` (`base-vega`, Lucide,
  Tailwind v4). Own and restyle the generated source; never run `init` over the
  existing theme or bulk-generate controls. Use `@/lib/utils` for `cn`, and
  Lucide for icons.
- `pnpm lint` runs Oxlint with all four shadcn rules (`no-arbitrary-values`,
  `no-inline-styles`, `no-unknown-classes`, `no-raw-colors`) configured directly
  in `frontend/oxlint.config.ts`. The only allowance is the list of owned
  class-name namespaces (`admin-*`, `site-*`, `riviera-*` and so on) whose rules
  live in the owned stylesheets above; add a namespace only when you add owned CSS
  for it. There is no generated allow-list and no exception baseline.
- Runtime themes toggle light/dark through `data-theme-mode` on `<html>` (and on
  the fixed-dark `data-theme-scope="admin"` scope); the Tailwind `dark` variant
  reads the same attribute.

Follow [docs/ui-maintenance.md](docs/ui-maintenance.md) for Base UI/runtime updates and the pinned shadcn CLI, registry comparisons and review records. Run `pnpm ui:check` from `frontend/` after changing shared UI. Renovate does not update owned component source; preserve the documented customisations and validate interactions and bundle budgets.

Application UI imports use `@/components/ui/<component>`. Direct Base UI subpath imports belong in inventoried UI adapters or exact documented composition exceptions. `pnpm ui:check` enforces the policy; `pnpm ui:test` tests it. Keep styles and application behaviour when aligning imports.

### Tests

- Prefer targeted tests first, then broader checks before handoff (see "Testing")

### Internationalisation

- Use American English in code, comments, and identifiers; use British English in user-facing UI text and translations (`frontend/messages/`)
- Content written for visitors (events, FAQ, announcements, policies, products, categories, ...) stores required Dutch text (`_nl`) plus optional `_fr`/`_en` translations and falls back to Dutch (there is no original-language field); follow the pattern in `backend/README.md` ("Translated content and product categories") instead of adding single-language text columns

### Project process

- Open a pull request as a draft while the work is in progress and mark it ready for review once it is complete and its checks pass locally, so reviewers and CI only see finished work; push once per pull request where you can rather than after every small change.
- Match review effort to risk: low-risk changes (docs, UI polish, derived read-only views) get one quick review and only real bugs are fixed; keep the full review and fix loop for money, auth, data models, files, exports and permissions.
- If a gap fits inside the change in progress, fix it there. When a change surfaces work that is legitimately out of scope (it belongs in another repository, depends on work that does not exist yet, or was excluded by a decision), open a concrete GitHub issue for it before considering the change done, after checking for an existing one.
- When a change implements, closes, splits, supersedes, or materially changes an issue tracked in `docs/product-audit-2026-08.md`, update that document in the same change. For completed or superseded items, remove the row from the active phase, renumber the remaining preferred order, and add a row to **Completed or superseded work** with the date, issue/PR or commit, outcome, and a concise implementation note. Update affected dependencies, index/specification text, and acceptance-criteria checkboxes. Partial work stays in the active phase with revised notes; do not record completion until the documented acceptance criteria are satisfied. Preserve the original finding/specification as historical context.
- GitHub issues are living documents: never add comments to them. Record clarifications, decisions, new sub-issue links and corrections by editing the issue body (read it first, keep the original text, and add or adjust a clearly headed section), including on closed issues

## API contract

The backend's response models are the source of truth for the frontend's API types, and nothing in between is written by hand:

```text
backend response models -> uv run python -m app.openapi_export (pnpm api:generate)
  -> frontend/openapi.json -> Orval (frontend/orval.config.mjs)
  -> frontend/src/api-schema/ (types) -> frontend/src/api-types.ts (the one import point for API shapes)
  -> frontend/src/api-client/ (one function per operation)
```

- `frontend/openapi.json` is a committed snapshot of the backend's OpenAPI document with `info.version` pinned to
  `"snapshot"`, so a release bump never stales it. `frontend/src/api-schema/` is generated from it, one file per
  schema, and `frontend/src/api-client/`, one file per operation in `operations/` and one per tag that re-exports them.
  Import from the tag's file (`@/api-client/news`). The split keeps an operation that only a lazy screen calls out of the
  landing page. Never hand-edit any of them, and do not declare an API record type anywhere else in the frontend.
- To add or change an endpoint: give the route a `response_model` (a test enforces it; a response model derives from
  `ResponseModel` in `backend/app/schemas/base.py` so a field with a default is required in the generated type), run
  `pnpm api:generate` in `frontend/` (it needs `uv`), commit `openapi.json`, `src/api-schema/` and `src/api-client/`, and alias the
  generated record for the screens in `frontend/src/api-types.ts`. Then call the generated function from the screen's
  query or mutation, as described below; do not write the request by hand.
- An operation ID is the route's name (`operation_id` in `backend/app/main.py`), and generated names follow it: name a
  handler `verb_noun`, unique across all routers and clear without its module (`list_announcements`, not `list_all`).
  Give a second route on the same handler its own `name=`, and never set `operation_id=`.
  `backend/tests/test_operation_ids.py` holds the allowed first words per HTTP method.
- `src/api-client/` holds one typed function per operation; reads and writes both call it (#1925). A query calls it in
  `queryFn`, a mutation in `mutationFn`, and every call takes a required `request` function, which owns authorization and
  errors, and an optional `signal`; `src/lib/api/operationRequest.ts` only builds the query string and the JSON body.
  Choose the `request` by who calls: `adminTransport(m.<translated operation fallback>())` from `adminApi.ts` sends the
  stored token (`adminListTransport` also reads an answer that is not a list as `[]`), and `publicTransport(toError)` from
  `publicTransport.ts` sends no token unless it is given `bearer(token)`. An expired session stays a `session_expired`
  error that the screen's session recovery handles; a transport never renews or repeats by itself. An empty 204 answer
  reads as `undefined`. Operations that do not send JSON and answer JSON or a 204 get no function:
  `frontend/scripts/api-client-filter.mjs` holds the rule and `api-client-filter.test.mjs` lists each of them, so update
  that list when you add such an endpoint.
- `frontend/tests/lib/api/handwrittenRequests.test.ts` fails on `fetch`, `adminRequest` or any other handwritten request, and
  on an `/api/` address, outside its list of exceptions. Uploads, downloads, the live stream and the signage player are
  on it, each with its reason. Add an entry only for a request that no generated function can send, and remove it when it is
  no longer needed (the test fails on that too).
- `pnpm typecheck` runs `pnpm api:check` and fails when `src/api-schema/` or `src/api-client/` is stale; the backend test
  `test_openapi_snapshot` fails when `openapi.json` is stale. `backend/tests/test_response_models.py` fails on a JSON
  route without a documented response schema, and on an optional response field without a per-field
  wire-omission reason in `OPTIONAL_ON_THE_WIRE` (it rejects both new unexplained fields and stale exceptions).
  Request optionality is a separate contract.
- Success fixtures (MSW handlers, fetch doubles, Playwright route fulfils) must choose a generated response schema
  explicitly: `HttpResponse.json<Api.Model>(...)`, `jsonResponse<Api.Model>(...)` from `@/mocks/response`, or
  `satisfies Api.Model` at a browser response boundary. `jsonResponse` uses `NoInfer` and defaults to `never`, so a
  payload never infers its own contract. The source guard `frontend/tests/types/fixtureContracts.test.ts` fails on a
  fixture that is unchecked or erased (`as unknown`, `any`), and `frontend/tests/utils/apiFixtures.ts` holds
  compile-only negative checks.
- A deliberately malformed, error, external-provider, control or persistence fixture is exempt only with a comment
  at the call site that says why, starting `Fixture exception:` or `Deliberately malformed:`.

## App interfaces (HTTP and MCP)

The app follows [`docs/app-interface-conventions.md`](https://github.com/tjorim/apps/blob/main/docs/app-interface-conventions.md)
of `tjorim/apps` as follows:

- Routers (`backend/app/routers/`) and MCP tools (`backend/app/mcp/`) are adapters: they check the role, pass the actor
  and call the same function in `backend/app/services/`, which writes the audit entry, sends the live event in the
  transaction (`notify_live_event`, delivered on commit) and commits.
- A total or status that both report has one definition. Attendance counts come from
  `backend/app/services/attendance_summary.py`; `docs/integrations/OPERATIONAL_LOOKUP.md` ("Count Semantics") lists what
  each interface counts and the intended differences. Update it when you change a count.
- `backend/app/mcp/capabilities.py` holds the role and the read or write effect of every tool; an unknown tool is an admin
  write. Most tools are found through `search_tools`.
- `backend/tests/mcp/test_mcp_http_parity.py` compares HTTP and MCP on one synthetic edition: counts, order lines, denied
  roles, and the audit, live events and retries of a check-in. Extend it when both interfaces get a new shared read or write.
- Creates that clients retry use `backend/app/services/idempotency.py`; every write has a decision in `docs/retry-safety.md`.
- Scopes `champagnefestival:mcp:read` and `champagnefestival:mcp:write` follow the tool's effect in the capability registry,
  for listing, search and calls; roles still apply, and integration keys carry both. Keycloak
  issues them as realm defaults (tjorim/apps#412).
- MCP tools that change or delete an existing record require `expected_revision`
  (`backend/app/services/record_revision.py`): the service compares it under the row lock, and a stale one changes nothing
  and returns the current record. Exempt are writes whose repeat changes nothing, such as archiving, and reorders;
  `NOT_COVERED` in `backend/tests/mcp/test_mcp_revisions.py` lists them, and a new write tool must take a revision or be
  added there. When you give a record a child table that is deleted with it, add it to its revision.
- MCP requests are rate limited per caller (`backend/app/mcp/middleware.py`).
- MCP accepts OAuth tokens only with `MCP_RESOURCE_URL` as audience (#1216 tracks the rollout).

## Testing

- Frontend unit and component tests run with Vitest (`pnpm test`, happy-dom, `frontend/tests/setup.ts`); the runtime
  compatibility suite is `pnpm test:compatibility:runtime`. Playwright specs live in `frontend/e2e/` (`pnpm test:e2e`,
  see `frontend/e2e/README.md`; `playwright.signage.config.ts` covers the production signage build and
  `pnpm test:compatibility:browsers` the native-React baseline).
- `pnpm bundle:test` and `pnpm bundle:check` guard the bundle budgets (`frontend/bundle-budget.json`, `docs/bundle-budgets.md`);
  `pnpm ui:test` and `pnpm ui:check` guard the UI dependency inventory; `pnpm locale:audit` and `pnpm check-message-parity`
  guard interface strings and catalogues.
- A `.test.ts` file belongs to Vitest's `logic` project: plain Node, no simulated browser, no mock server, and files share a
  worker, so it must leave no global state behind. A `.test.tsx` file belongs to `browser`. List a `.test.ts` file that needs the DOM,
  the mocked API or its own globals in `browserTests` in `frontend/vitest.config.ts`. `pnpm test --project logic` takes seconds.
- Backend tests: `uv run pytest` (SQLite by default, PostgreSQL via `TEST_DATABASE_URL`; `requires_postgres` tests skip on
  SQLite). `test_openapi_snapshot` and `tests/test_response_models.py` enforce the API contract.
- API fixtures must follow the fixture-contract rules in "API contract".
- Coverage floors sit just below the measured totals (backend `fail_under` in `backend/pyproject.toml`, frontend
  `coverage.thresholds` in `frontend/vitest.config.ts`); CI enforces both. Raise them as tests are added, never lower
  them to land a change.


## CI

Third-party actions are pinned to full commit SHAs with inline version comments.

`.github/workflows/ci.yml` detects changed components with path filters, calls the component workflows and ends in
a single `CI gate` job that fails when any needed job failed or was cancelled (a job skipped because its component
did not change is fine). No branch protection is configured. Component workflows are `backend-ci.yml` (shown as
`Backend / Checks`), `frontend-ci.yml` (shown as `Frontend / Checks`, plus the `E2E` jobs: pull requests run the default theme only, `main` and
manual runs run all themes, see `frontend/e2e/README.md`), `android.yml`, `pebble.yml` and `pr-preview.yml`. CodeQL code
scanning runs through GitHub's default setup (repository settings), so there are no `codeql-*.yml` files here; do not add
them while the default setup is on, because GitHub rejects advanced-workflow uploads in that case. The E2E jobs are shown as
`Frontend / E2E ...`, for example `Frontend / E2E Tests (Chromium)` (the calling job in `ci.yml` supplies the
`Frontend` prefix, so the jobs inside `frontend-ci.yml` must not repeat it).

The frontend job runs, in order: `pnpm install --frozen-lockfile`, `typecheck`, `lint`, `format:check`,
`format:repo:check`, `test --coverage`, `build`, `bundle:test` and `bundle:check`, `locale:audit`, `check-message-parity` and
`ui:test` with `ui:check`. The backend job runs `uv sync --locked`, `ruff check`, `ruff format --check`, `ty check`,
the migration checks and `pytest -n auto --cov` on PostgreSQL with the coverage floor; `Backend / Tests on SQLite` runs
`pytest -n auto` on SQLite at the same time. Every worker has its own database.

Future workflow additions should follow these conventions:
- Event-day Android APK/manual workflows stay separate from normal frontend/backend CI.
- Android release artifacts skip gracefully when signing secrets are missing.
- New workflows scope their `paths` triggers to the code they actually test.


## Release

### Versioning

The app uses CalVer: `YYYY.MM.MICRO` (e.g. `2026.7.1`), where `MICRO` is a counter
that resets to `1` at the start of each new month.

The root `VERSION` file is the single source of truth. Everything else derives
from it — nothing else should be hand-edited:

- `backend/app/version.py` reads it at runtime (`APP_VERSION`), used by
  `app/main.py` and the `/api/health` response.
- `frontend/package.json`'s `version` field is synced from it automatically by
  `frontend/scripts/sync-version.mjs`, run as part of `pnpm build`.
- `android/app/build.gradle.kts` reads it directly to compute `versionName`/`versionCode`.

### Release process

1. Add entries under `## [Unreleased]` in `CHANGELOG.md` while working (`### Added`, `### Changed`,
   `### Fixed`, `### Removed`). Put backend, infrastructure, CI and dependency changes under
   `### Internal`: apps hide that heading from users. Prefix a bullet with `**Android:**` (any scope in
   `release.config.json`) when it only applies to one client.
   `node scripts/release.mjs export --audience app --platform android` prints what an app should show.
2. `node scripts/release.mjs bump` writes the next `YYYY.M.MICRO` into `VERSION` and
   `frontend/package.json` and turns `[Unreleased]` into the dated release section and compare links.
   Review the diff, open the release PR and merge it.
3. Push tag `vYYYY.M.MICRO` to run `.github/workflows/release.yml`. It re-checks the tag against
   `VERSION`, `frontend/package.json` and the changelog (`node scripts/release.mjs check --tag`).
4. Wait for backend/frontend checks to pass; the workflow creates a **draft** release whose notes are the
   changelog section.
5. Publish the draft release. Publishing does not deploy: the VPS deploys `origin/main` through the infra stack
   (`scripts/upgrade-apps.sh` in `tjorim/apps`), see tjorim/apps#345.
6. Deploy explicitly with `/opt/apps/scripts/upgrade-apps.sh champagnefestival` or the infra deploy playbook.
   Verify `/api/health` reports the build checkout's `VERSION` and full `commit`;
   `origin/main` may be newer than the published release tag.

`node scripts/release.mjs check` also runs in CI on every pull request.

See `RELEASE-RUNBOOK.md` for release ownership, post-deploy verification, migration sign-off, and rollback procedures.

## Pitfalls

- Never hand-edit `frontend/openapi.json`, `frontend/src/api-schema/` or `frontend/src/api-client/`; run `pnpm api:generate` instead.
- A dev instance on SQLite creates its schema at startup with `create_all`, which never alters an existing table: delete
  the SQLite file after a model change. Only SQLAlchemy model/table changes need an Alembic revision.
- `DEV_AUTH_BYPASS_TOKEN` makes the backend refuse to start outside `ENVIRONMENT=development`; it is never enabled in
  production builds or `pnpm preview`.
- Unlayered CSS beats every Tailwind cascade layer: declare new stylesheet rules inside a layer.
- File-backed features must follow `docs/file-storage-contract.md` and its advisory lock keys, or the apps backup breaks.
- Publishing a GitHub release does not deploy; deploy explicitly (see "Release process").
