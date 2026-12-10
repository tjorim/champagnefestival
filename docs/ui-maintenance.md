# UI dependency and component maintenance

This app uses the `base-vega` shadcn registry, locally owned components and the `@base-ui/react` runtime. The exact shadcn CLI version is a dev dependency; Renovate can update it alongside the other package declarations.

## Ownership and records

Renovate proposes package and lockfile updates. It does not update copied
component source or prove interaction compatibility. Keep Base UI runtime
updates separate from registry-source changes so regressions are attributable.

`frontend/ui-maintenance.json` inventories the shared UI directory and selected direct
Base UI compositions, with the source origin and maintenance decision for each.
CI runs `pnpm ui:check` offline: missing files, new untracked components, invalid
registry baselines and an unpinned CLI fail the check. Screens and consumers
outside the shared directory still need review when their primitive APIs change.

`ui-upstream.json` preserves canonical registry source and dependency snapshots.
The SHA-256 content hash is the captured upstream revision. A pinned CLI does
**not** pin the remotely served registry, which can change independently.
`capturedAt` means a comparison baseline was saved, not that a component was
approved. A null `reviewedAt` explicitly means source review is pending.
Reviewed entries include a decision, validation note and local source hash;
`ui:check` reports when local source has changed since that historical review.
Do not label the initial captured inventory as a completed visual/source audit.

## Routine review

Run from `frontend/`, using the project's Node and pnpm versions:

```sh
pnpm install --frozen-lockfile
pnpm ui:check
pnpm ui:test
pnpm ui:upstream
```

Run the upstream comparison monthly, and whenever a Base UI or shadcn update
PR is reviewed. With no pending record to recover, it writes only ignored
`.ui-maintenance/` reports. Exit code 0
means no captured upstream definitions changed, 1 means review is needed, and
2 means validation/network/tooling failed. None of these means a UI change is
safe to merge. Package installation is frozen; never overwrite all components
just to make an update pass. Dependencies are free to move to newer versions:
bundle size does not block an update, so when a budget is exceeded record a
reviewed budget change (see the budget review entries below).

Compare a selected component with the owned source:

```sh
pnpm ui:upstream checkbox
pnpm ui:diff checkbox
```

`ui:diff` resolves the locally installed, pinned shadcn entry and launches it
with the current Node executable, avoiding Windows batch-file launchers or a
shell. It passes component names before
`--dry-run --diff`. It never installs or overwrites application components.
The upstream snapshot comparison detects changes since our captured revision;
the CLI diff compares today's registry with our customised local component.
Read both to distinguish an upstream fix from a deliberate local difference.
The CLI may show dependent components too. Preserve localisation, tokens,
accessible names, focus return, dirty guards, component APIs and documented
keep/extend decisions. Optional new exports are not automatically requirements.

After reviewing a component, applying relevant fixes and completing validation,
record the exact upstream snapshot and decision:

```sh
pnpm ui:record checkbox --note "Describe the upstream changes reviewed, keep/apply decision, and validation actually run."
pnpm exec oxfmt ui-maintenance.json ui-upstream.json
pnpm ui:check
```

Use a truthful note describing what was reviewed and tested. `ui:record` fetches
the current definition, updates that baseline and saves the local source hash.
Inspect its diff against the snapshot you reviewed before committing: if the
registry changed during review, compare again. Never run it as an automatic
blanket approval or merely to silence a changed-upstream report.

For a new component, generate only what has a consumer with
`pnpm exec shadcn add <name>`. Add its files, registry origin and decision to the
inventory; `pnpm ui:record <name> --note "..."` records its snapshot after review.
Initial registration with `ui:record` captures the snapshot and hash for that
new inventory entry; `ui:check` requires them on subsequent runs.
For a local composition, set `registry: null`, `origin: "local"` and explain
why the custom implementation stays.

## Interrupted review-record saves

`ui:record` publishes a complete exclusive `.ui-maintenance-record.json` journal
before replacing either metadata file. Each file is staged and atomically
replaced. The journal stores the exact before/after contents of both files and
stays in place if a replacement fails or the process stops.

The next maintenance command finishes that saved update **before** reading and
validating the snapshot hashes, without fetching another registry revision.
After fixing any filesystem permission problem, run `pnpm ui:check` first to
recover, then format the metadata and retry the review command if needed.
Successful completion removes the journal. Staging files and the journal are
ignored by Git; never commit them.

Run metadata commands serially in a checkout. A live journal owner is refused
rather than taken over. If either file differs from both its recorded before
and after contents, recovery stops to preserve the independent edit. Keep the
current files and journal, reconcile those edits with the saved update, then
retry; do not delete the journal merely to silence validation. This recovery
plan addresses process interruption, not conflicting concurrent edits or a
blanket approval of the saved source.

## Validation before merging

Read the Base UI release notes and map changes to actual imports, including
consumers outside the shared UI folder. Check changed event callbacks,
controlled state, native-button behaviour, unmounting, portal and focus APIs.
Run generation, tests and builds sequentially to avoid translation-file races.

```sh
pnpm lint
pnpm format:check
pnpm typecheck
pnpm test --maxWorkers=2
pnpm build
pnpm test:e2e
```

Use the existing E2E/auth setup documented in the repository; do not bypass
real authentication or point tests at production data. At least exercise:

- Dialog/alert dialog: Tab/Shift+Tab, Escape, outside press, initial/return focus,
  nested confirmation, dirty drafts and busy-state dismissal.
- Select/combobox/autocomplete: arrows, Enter/Escape, typeahead, asynchronous
  results, clearing, disabled options and selected values outside results.
- Fields/radio/checkbox/switch: label association, validation, keyboard changes
  and submitted values; calendar/date input: locale and selected dates.
- Menus/checkboxs/tabs/accordions actually used: focus navigation, dismissal,
  disabled controls and kept-mounted content.
- Light and dark, desktop and narrow mobile; both supported locales where
  applicable; accessible names, axe checks and no horizontal overflow.
- Production entry/route chunks against the CI bundle budgets. If a budget
  fails, compare old/new runtime on the same code and dependency set, then
  raise the limit with a documented review entry; do not hold the update back.

In the PR, record runtime/CLI versions, components examined, keep/apply decisions,
test commands/results, bundle comparison and any independently reproduced
baseline failures. Include screenshots for visual changes under repo policy.
A passing inventory check is bookkeeping, not a compatibility approval.

## Initial review (2026-10-24)

Base UI 1.9 upgrade PR #1298 exposed an unstable entry-chunk budget
([#1398](https://github.com/tjorim/champagnefestival/issues/1398)). An A/B build
on the same source and dependency set with Vite's manifest showed the entry
moving from 472,542 to 583,315 bytes, while its complete static-import closure
only grew from 727,278 to 729,833 bytes. Total asset JavaScript decreased from
2,797,644 to 2,793,374 bytes. Most of the apparent regression was shared modules
moving into `index`, rather than added code downloaded by visitors.

The build now gives React, React DOM and Scheduler an explicit `react-vendor`
cache boundary. `pnpm bundle:check` retains the existing 520 KiB entry, 450 KiB
AdminDashboard and 2,800 KiB total limits, and adds a 720 KiB limit for the full
eager JavaScript graph. It follows static manifest imports, counts shared
chunks once, and excludes deferred routes; it does not treat a smaller entry
file alone as a smaller first load. Missing manifest dependencies fail the check.
Run it after `pnpm build`; CI also runs its graph/budget regression tests.

The eager limit was raised from 720 to 725 KiB (2026-10-25). The graph measured 719.7 KiB on main, so
the one new translated API error message (`payment_reversal_amount_invalid`, three languages) was
enough to cross it (720.1 KiB). Messages are bundled eagerly, so each stable error code costs a few
hundred bytes; the 5 KiB of headroom covers a handful of them before the next review.

The total limit was raised from 2,800 to 2,820 KiB (2026-10-26) for the public-site and admin
usability pass (+4.4 KiB: 2,797.5 to 2,801.9). The new code is small and the eager graph moved
720.1 to 722.5 KiB, still inside its 725 KiB ceiling; no dependencies were added.

Re-verified on main with Base UI 1.9.0 (2026-10-24): `pnpm typecheck` and
`pnpm test` (174 files, 1,229 tests) pass, and `pnpm bundle:check` reports
total 2,729.7 KiB, entry 367.5 KiB, AdminDashboard 388.8 KiB and eager graph
712.5 KiB against unchanged budgets. The regression was chunk placement, not
added code, so no application code was deferred. The eager graph has only
7.5 KiB of headroom; investigate before adding eager dependencies.

## References

- [Base UI releases](https://base-ui.com/react/overview/releases)
- [shadcn CLI dry-run/diff](https://ui.shadcn.com/docs/cli)
- [shadcn changelog](https://ui.shadcn.com/docs/changelog)

## Cross-app import and tooling conventions

Application screens import shared controls from the app's local UI boundary:
`@/components/ui/<component>`. Keep the configured alias; physical folders and existing
visual presets need not match between applications. Use the same rule for type
imports. Cross-directory relative paths into shared UI are rejected.

Only files in the inventoried shared UI directories import Base UI primitives
normally. Use explicit component subpaths, never the `@base-ui/react` barrel.
Local adapters can re-export an existing primitive API unchanged where an app
intentionally owns styling outside the component. Do not generate a second
styled implementation just to create an import boundary.

A composition outside the UI directory may import exact primitive modules only
when its file is inventoried and `importPolicy.baseUiExceptions` records the
owning component, allowed modules and reason. This covers genuine shared
compositions such as guarded dialogs, pointer-anchored menus and chart tooltips;
it is not a blanket exception for screens. New primitive imports require a
local adapter or an explicit reviewed exception. Do not add Radix or the retired
`@base-ui-components` package alongside the Base UI stack.

UI code imports `cn` through `@/lib/utils` where that helper is used. Keep
app-specific variants, classes, locale behaviour, labels and semantics.
Daynest's existing native/Bootstrap controls remain supported; this convention
does not initialise shadcn or introduce a visual migration there.

```sh
pnpm ui:usage  # Parse owned application imports and re-exports with Oxc
pnpm ui:check  # Inventory plus import policy
pnpm ui:test  # Tooling and import-policy regression tests
```

The import check covers static imports/re-exports, literal dynamic imports,
require calls and TypeScript import types. Test files and generated Paraglide
output are excluded; normal lint/type checking still covers application syntax.
It does not execute fetched registry code or replace interaction testing.

Use each package's exact `packageManager` declaration and committed
`.node-version` as the frontend tooling sources of truth. The app packages use
pnpm 12.16.1; CI must read the package declaration rather than keeping a second
hard-coded pnpm version. Frontend Node setup reads `.node-version`. Keep tool
changes in reviewable PRs and preserve runtime-version/bundle investigations as
separate work.

### Workspace feature budget review — 2026-10-28 (#1421)

The total JavaScript limit is now 2,910 KiB (from 2,870). The same-dependency
baseline measured 2,881.4 KiB before the workspace implementation, already above
the previous limit. The workspace, verified membership summary and NL/FR/EN copy
bring it to 2,892.5 KiB (+11.1 KiB). CI run 40758357206 reproduced that total;
its locale audit, typecheck, lint, tests and build passed. The new limit leaves
17.5 KiB of headroom. No dependency or browser target changed, and no runtime
code was removed to meet the size check.

Entry (270.3 / 325 KiB), AdminDashboard (426.7 / 450 KiB) and eager graph
(664.1 / 665 KiB) retain their existing limits. In particular, the eager graph
remains tight and must be reviewed before adding another eager dependency.


### Public offline feature budget review — 2026-10-29 (#1440 / PR #1466)

CI run 40912655767 and the local production build both measured total JavaScript
2,915.7 KiB, entry 333.7 KiB, AdminDashboard 425.0 KiB and eager graph 666.4 KiB.
The offline notice, cache-timestamp lookup, public write guards and NL/FR/EN
messages add application behaviour without introducing dependencies. The worker
itself is emitted separately as `sw.js`, outside the measured application graph.

Raise total 2,910 → 2,920 KiB, entry 325 → 335 KiB and eager 665 → 670 KiB.
These limits leave 4.3, 1.3 and 3.6 KiB of headroom respectively. AdminDashboard
retains its 450 KiB limit. Keep all four checks, eager dependency traversal and
OIDC isolation enforcement enabled. The failed CI job passed every earlier step;
the correction changes only the reviewed limits, with no runtime changes.

### Dependency refresh budget review — 2026-11-07 (#1609)

Recreating the lockfiles moved every dependency to its newest allowed version,
including `lucide-react` 1.62 → 1.70. The local production build measured total
JavaScript 2,920.1 KiB, entry 326.7 KiB, AdminDashboard 425.5 KiB and eager graph
666.8 KiB. Only the total exceeded its limit, by 0.1 KiB. No application code
changed.

Raise total 2,920 → 2,930 KiB, leaving 9.9 KiB of headroom. Entry (335),
AdminDashboard (450) and eager (670) keep their limits, with 8.3, 24.5 and
3.2 KiB of headroom. Policy: dependency updates are not held back for bundle
size; when a limit is exceeded, review the measurement here and raise it. Keep
all four checks, eager dependency traversal and OIDC isolation enforcement enabled.

### Press kit budget review — 2026-12-02 (#1806)

The press kit adds a page link to the navigation, the hook that tells the menu whether the page has downloads, and
the stable error messages of the new API codes (they are looked up by `apiErrorMessage`, which every screen shares,
so they sit in the entry chunk). The same-dependency baseline (`origin/main` at #1805) measured main 516.94 kB raw /
182.93 kB gzip, 0.07 kB under its limit; with the press kit it is 519.65 kB raw / 183.52 kB gzip (+2.7 kB raw,
+0.6 kB gzip). The page, its introduction, the file helpers and the dashboard editor are lazy chunks and add nothing
to the entry. Total (2,823.8 / 2,867.2 kB raw, 926.95 / 931.0 kB gzip) and AdminDashboard (407.1 / 435.2 kB raw) stay
inside their limits.

Raise main gzip 183,000 → 184,000 bytes, leaving 0.48 kB of headroom; every other limit is unchanged. No dependency
changed and no runtime code was removed to meet the check.

### Photo albums budget review — 2026-12-02 (#1807)

The photo albums add a page link to the navigation, the hook that tells the menu whether the gallery has anything to
show, the route entries and the stable error messages of the new API codes (looked up by `apiErrorMessage`, which every
screen shares, so they sit in the entry chunk). The gallery (list, album page and viewer) and the dashboard screen are
lazy chunks. Every message holds its Dutch, French and English text, so the roughly ninety new messages are most of the
size. The same-dependency baseline (`origin/main` at #1806) measured main 519.65 kB raw / 183.52 kB gzip, total
2,823.8 kB raw / 926.95 kB gzip and AdminDashboard 407.1 kB raw; with the albums main is 524.15 kB raw / 184.64 kB gzip
(+4.5 kB raw, +1.1 kB gzip), total 2,866.2 kB raw / 940.78 kB gzip (+42.4 kB raw, +13.8 kB gzip) and AdminDashboard
409.53 kB raw. The new chunks are `PhotoAlbumsManagement` (25.1 kB raw / 8.2 kB gzip), `PhotosRoutes` (9.6 kB / 3.5 kB) and
the shared photo helpers (1.1 kB / 0.5 kB); the viewer is the existing Base UI `Dialog`, no dependency was added. Only
visitors of the gallery and admins of the screen load them.

Raise main raw 522,240 → 526,336 bytes (headroom 2.2 kB), main gzip 184,000 → 185,500 (0.86 kB) and total gzip 931,000 →
942,000 (1.2 kB); every other limit is unchanged. No dependency changed and no runtime code was removed to meet the check.

### Public pages offline and code-split review — 2026-12-02 (#1808)

Step 8 of #1670. Every new public page (`PastEditionRoutes`, `ParticipantsRoute`, `ContentPageRoutes`, `NewsRoute`,
`PressKitRoute`, `PhotosRoutes` with the viewer, `PublicOfflineUnavailable`) and every admin content screen
(`NewsManagement`, `PressKitManagement`, `PhotoAlbumsManagement`, `ContentPagesManagement`) is a lazy chunk; `forbidInitial` in
`bundle-budget.json` now fails the build if any of them enters the landing page's initial graph.

What grew the entry chunk: the page links and the hook that decides whether a link shows (`usePublishedPages`), the route
table, and `apiErrors`, whose code table imports a message (Dutch, French and English text) for every stable backend code,
including the roughly twenty-three codes only the news, press kit, photo album and text page screens can show. Those codes
now register from `features/admin/content/contentApiErrors.ts` (`registerApiErrorMessages`), which those four lazy screens
import, so they are no longer part of every public visit. The gallery's own messages (about ninety) were already in the lazy
`PhotosRoutes` and `PhotoAlbumsManagement` chunks; the navigation labels stay in the entry because the header needs them.

Same-dependency measurements (decimal kB): before this change (`origin/main` at #1807) main 524.15 raw / 184.66 gzip, total
2,866.21 raw / 940.88 gzip; with the error codes moved main 517.70 / 183.09; with the offline policy (`publicPages.ts`, the
shell's offline branch, three messages in a lazy chunk) and `fetchpriority` main 519.04 raw / 183.43 gzip, total 2,869.25 raw
/ 942.31 gzip, AdminDashboard unchanged at 409.6 raw. The main entry is therefore 5.1 kB raw / 1.2 kB gzip smaller than
before; the total grew by 3.0 kB raw / 1.4 kB gzip because the moved codes became their own chunk (`contentApiErrors`, 6.5 kB
raw / 1.9 kB gzip), plus the offline message chunk (1.4 kB raw).

Limits: main raw 526,336 → 522,240 and gzip 185,500 → 184,000 (back to their values before #1807, headroom 3.2 kB and
0.54 kB); total raw 2,867,200 → 2,872,000 and gzip 942,000 → 943,500 (headroom 2.9 kB and 1.2 kB), justified by the
offline message and the separate error-code chunk, which are lazy; every other limit is unchanged. No dependency changed.

Performance of the new pages was reviewed at phone width (375 px). Checked in code and covered by
`e2e/public-pages-performance.spec.ts` and the unit tests: images reserve their box (aspect-ratio class or `width` and
`height`), the first images of a page are `loading="eager"` with `fetchpriority="high"` and the rest `lazy`, and the photo
viewer is a fixed modal dialog with a photo that declares its size, so it moves nothing behind it. Not measured: LCP and CLS
numbers. The sandbox this was written in cannot launch Chromium (missing system libraries) and a lab threshold would flake
in CI, so run Lighthouse (mobile) on `/fotos/<album>`, `/in-de-pers` and `/edities` after deployment (the Caddy routing of
tjorim/apps#373 and #374 is deployed) and record the numbers here.

## Redact runtime (2026-11-09)

The browser build uses pinned `@tanstack/redact` 0.3.1 with the full preset and explicit feature exclusions,
registered before the React plugin. Keep React, React DOM and their types installed
for library peers and TypeScript. No application imports need changing.
Vitest stays on native React. Redact aliases application imports, but CommonJS
entries in testing-library, Lucide and react-error-boundary can still load native
React and cause invalid hook calls. Browser E2E tests exercise Redact instead;
keep this distinction when interpreting unit test coverage.

Redact renders synchronously. Review input responsiveness, portals, focus return,
external stores and calendar/map interactions when upgrading it. Renovate groups
Redact separately and disables automerge.

Rollback: remove the Redact plugin call/import from Vite and remove its dev
dependency with pnpm.

Bundle limits now follow the measured full-preset build: total 2676.6 KiB, entry 318.5, admin 401.9 and eager 499.7 (raw JS). Limits retain about 5% headroom.

Implementation validation uses base `7a0582fd5d42e5cd2a5f4a1c907dbc64e55f76c2`. `pnpm build` passed with Redact;
TypeScript runs in that command. Unit tests deliberately use native React as
explained above. No INP trace or Firefox/WebKit compatibility claim is made.

Production signage/public offline E2E: all 3 checks passed, including offline reload, cycle-boundary revisions and wake-lock reacquisition.

Native unit suite: all 1489 tests passed.

Focused Chromium public-widget and registration suite: all 18 checks passed.

### Unused feature exclusions (2026-11-10)

Disable `hydration`, `activity` and `fragmentRefs` in the browser runtime.
The entry points mount with `createRoot`; the production module graph has no
React Activity boundaries or Fragment DOM refs in app code or dependencies.
Base UI's Activity mentions are comments explaining effect cleanup, not usage.
Query/router cache hydration and Preact's internal hydration are separate APIs
and do not require Redact DOM hydration.

Keep portals, context, memo, forwardRef, lazy, Suspense and class components
(including error-boundary lifecycles). Native view-transition animation remains
off by default. Re-enable the relevant flag before introducing SSR hydration,
Activity boundaries or Fragment refs, including through a dependency update.

Same-config production chunk audit: disabling these three features removes
15,803 raw bytes and 5,523 gzip bytes beyond the full-preset build.
The audit found no native React/React DOM modules in the emitted browser chunks.

Validation with these exclusions: build, lint and bundle checks passed; 18 public/registration checks and 3 production signage/offline checks passed.

## Aligned bundle budgets (2026-11-10)

All five apps now use the same measurement script, fixture tests, byte-based
configuration and report/check commands. See [the shared contract](bundle-budgets.md).
Existing ceilings are preserved; previously unguarded measurements use about
5% headroom. The JSON config is the source of truth for limits. CI runs
`pnpm bundle:test && pnpm bundle:check` after building.

## Admin development cold starts (2026-11-10)

CI entrance-layout shard 3 timed out waiting for registrations at 125% browser
zoom; trace snapshots showed loading UI and delayed cold admin/Base UI module
requests, not an API error. Vite now warms the lazy AdminDashboard module graph
on dev-server startup. Production splitting and the test assertions/timeouts
are unchanged.

The original 125% case also passed locally with an empty dependency cache, so
CI must confirm the mitigation. With warmup, all six zoom iterations (125%,
150%, 200%, twice each) and all ten other entrance-layout cases passed.

### Authenticated E2E readiness

A subsequent cold message-editor run still timed out on the initial admin
loading shell despite Vite warmup. Auth setup now verifies the authenticated
registrations screen and search control after saving the auth-only fixture.
A bounded setup budget (90 seconds overall, 60 seconds per readiness assertion)
separates cold dev-module/data initialization from functional test assertions,
whose existing limits remain unchanged. No application auth bypass or loading
behaviour was changed. Related Daynest template-dialog and Worktime label
focus-return tests passed during this audit; their stored focus targets remain
areas to recheck when rendering or dependencies change.

See [Redact compatibility checks](redact-compatibility.md) for repeatable runtime/browser commands, recorded results and unresolved coverage.

## TanStack DB rc.1.7 budget review (2026-12-09, #1847)

`@tanstack/db` 1.0.0-rc.1.7 and `@tanstack/query-db-collection` 1.5.4 load on-demand and persisted Query sync through
dynamic imports. The collection code is now split into `query-retention`, `query-sync` and `ordered-source-loader`
chunks, and each file compresses on its own. Against the same `origin/main` build, total JavaScript went from
2,869.4 to 2,850.9 kB raw (-18.6 kB) and from 942.40 to 944.25 kB gzip (+1.85 kB), above the 943.50 kB limit. The
main entry grew 0.25 kB gzip to 183.68 kB and stays inside its 184.00 kB limit. No application code changed.

The dashboard downloads less than before: `query-sync` and `ordered-source-loader` are dynamic imports for on-demand
sync, which no collection here selects. Raise total gzip 943.50 → 954.00 kB, leaving about 10 kB of headroom. The
raw total, main entry and AdminDashboard limits are unchanged.
