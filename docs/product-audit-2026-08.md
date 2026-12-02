# Product audit and remaining work

Completed UI migration notes (#1105, #1107, #1108, #1110 and #1111) were consolidated
into the [frontend UI guide](frontend-ui.md) on 2026-10-07. Completion records
and original findings remain below; detailed migration history remains in Git.


Updated 2026-10-29. This is the current scope, dependency and preferred-order
record for the August 2026 audit and communications roadmap. GitHub issues
hold discussion and workflow state; decision documents hold current contracts.

## Maintenance

Update this file in the same change that implements, closes, splits or
materially changes tracked work. Remove completed items from the active queue,
renumber the preferred order, and add a dated outcome with issue/PR or commit
evidence to **Completed or superseded work**. Partial work stays active until
its acceptance criteria are met. Preserve the original finding/specification
in the Git history identified below rather than duplicate its narrative.

## Preferred order

The remaining implementation-ready follow-up retains its previous order. #802 has
owner-agreed design guidance with one open organiser question. Its separate
listing does not assign a new priority.

| Order | Issue | Current status and remaining acceptance gates |
| --- | --- | --- |
| 1 | [#953 — visitor passwordless accounts](https://github.com/tjorim/champagnefestival/issues/953) | Sessions and order history are implemented in #1012, with unified `/me` access and [confirm-first OIDC claiming](decisions/1044-confirm-first-registration-claiming.md). Verify production transactional email before enabling localised **My orders** navigation; publish the privacy/account copy. See [session contract](decisions/953-visitor-passwordless-session.md). |

### Active implementation and work needing scope decisions

- [#1663 — one registration check-in path](https://github.com/tjorim/champagnefestival/issues/1663): Public booking creation and QR, volunteer and admin check-in now share registration services. Tests cover stamps, audit entries and live updates across all three check-in entry points. Attendance reads and filters use `checked_in_at`. **Still active:** replace the legacy attendance column and composite index in the separately coordinated Alembic revision.

- [#1666 — recognisable dashboard lists](https://github.com/tjorim/champagnefestival/issues/1666): Organisation logos, assigned table names, schedule dates, room dimensions, table-type properties, edition lineup names and labelled check-in links are implemented. The audit log resolves names on the server and offers action and resource-type selects. Record links cover resources with matching dashboard destinations added in this change. Other audit resources still need individual destinations before the linking criterion is fully met. Actor names and selection are implemented in #1660.


- [#1435 — organisation preparation](https://github.com/tjorim/champagnefestival/issues/1435): Organisation-specific labels, identity/type/contact first, an explicit public temporary-image choice, upload-after-save guidance, mounted language tabs and a saved-content manager overview are implemented, with component, API and laptop/phone Chromium coverage; the implementation record is under **Organisation preparation follow-up (#1435, 2026-10-29)** below. **Still active:** one combined real-backend browser rehearsal of create → contact → proposal → acceptance/rejection. File storage and side-by-side review contracts are unchanged.

- [#1421 — restricted workspace and member tasks](https://github.com/tjorim/champagnefestival/issues/1421): Task home, shared staff links with edition context, a counted global pending-booking queue, volunteer/settings hierarchy, verified-address membership self-read, capsule-reward guidance and discoverable global reward policy implemented on 2026-10-28. See [scope and acceptance record](decisions/1421-restricted-workspace.md). Role/API/component coverage and a localised Chromium layout matrix accompany this change. **Expanded validation:** separate seeded role sessions, populated read-only preparation discovery, reward lifecycle and light/dark/phone WCAG scans pass; the scans found and fixed inherited text contrast in the task home. **Still active:** real IdP role journeys and a real-edition preparation rehearsal. Member reward progress remains explicitly unavailable pending product approval; #953 public-navigation/email gate and #1217 provisioning are unchanged.

- [#1420 — linkable admin sections and self-service tabs](https://github.com/tjorim/champagnefestival/issues/1420): Router search state now restores sections, People/account/signage tabs and the selected signage channel while preserving existing namespaced list state. Sign-in retains safe destinations; email credentials are removed independently of account tabs. Secondary sidebar groups start collapsed and always reveal the active destination. Category selection clears the active-edition restriction and the edition toggle names its type/year. **Validation 2026-10-28:** browser tests cover navigation/history at the three target laptop sizes and 390px mobile, including volunteer-only fallback. A populated mock-data preparation pass (People → Editions → Venues & Rooms → People → Registrations) also passed in headless Chromium at 1280×800, 1366×768 and 1440×900, each at actual browser zoom 100%, 125% and 150% (nine combinations; device-pixel ratio and reduced CSS viewport verified). No document-level horizontal overflow appeared in the starting People view; this is navigation/reflow evidence, not a full event preparation rehearsal. **Acceptance remains open:** real IdP return and an operational preparation rehearsal alongside #1421. The #1421 follow-up now verifies populated local task discovery (including event products and reward policy); this remains synthetic browser evidence. The production Keycloak discovery endpoint is reachable, but its authorization endpoint rejects the local `http://localhost:5174/admin` callback with `Invalid parameter: redirect_uri`; complete real sign-in on an allowed test origin or after configuring an approved test callback. No server write or retry policy changed.


- [#1209 — one account with password and magic-link login](https://github.com/tjorim/champagnefestival/issues/1209): Owner confirmed both methods on 2026-10-07. App side implemented: a Keycloak login with a verified email joins or merges into the matching email account (migration `005`), linked addresses are steered to the account sign-in instead of an app link, audit provenance follows the method and sign-out revokes both sessions. **Still open:** configure/verify Keycloak SMTP and activate the prepared flow in `tjorim/apps`, verify both complete browser logins in production, and decide whether to also end emailed sessions when a Keycloak account is disabled. See the [login decision](decisions/1192-organization-manager-login.md#both-sign-in-methods-for-one-account--1209).

- [#1197 — read-only admin warm start](https://github.com/tjorim/champagnefestival/issues/1197): Query/IndexedDB persistence, whole-key scope, active-edition registrations, app-level session wipes, async fences and visible saved-row state are implemented with regression coverage. #1182 is complete. Remains active until the owner checks the current published policy and representative edition/device/private-mode sizing is checked; synthetic browser measurements and the internal volunteer rule are in the [implementation record](decisions/1168-persisted-collections.md#implementation-verification-1197-2026-10-07). No public policy text or externally callable write changed.


- [#802 — bourse seating model](https://github.com/tjorim/champagnefestival/issues/802): [owner-agreed booking/product guidance](decisions/802-booking-products-and-seating.md) covers event-owned plans, manual/partial allocation with guest counts per table for split festival bookings, optional stock, booked prices, nested included products and shared notes. The three implementation increments now provide inventory/packages, multi-room event plans, split/shared/exclusive allocations, and a combined booking/payment/quantity editor. The editor previews totals and payment differences and requires the administrator to choose which table to release before an over-allocated quantity reduction can be saved atomically. The plan itself supports adding, moving, changing guest counts and removing booking allocations from a selected table. Visitors can submit a change or cancellation request that leaves the booking active for an administrator decision; approval and reimbursement are not guaranteed — that request's organiser notification is now delivered through the durable outbox (retried on transient failure) rather than a best-effort inline send. Products carry an optional short description; a package inclusion's visibility in the visitor-facing order summary is decided entirely by whether its target product is purchasable (#1020, below) — it still counts toward stock/preparation totals either way. Booking payments are an append-only ledger (#1019): an administrator records dated transactions (a positive amount for a payment, negative for a refund, with an optional reference/note — there's no separate `kind` field) against a booking rather than editing one mutable paid total, and `amount_paid`/`payment_status` are derived from the ledger's sum rather than settable directly. The booking editor shows the chronological ledger and an "Add transaction" flow (a refund can still be linked to the specific entry it reverses via `reversed_transaction_id`, but the form relies on the entry's note/date for that rather than a picker). Admins can see total paid/due plus received/refunded/outstanding/refund-liability per edition (edition attendance stats) and the same received/refunded breakdown per person (people registrations view), then drill into the underlying ledger entries for that edition or person in an in-app modal or export the same filtered set as CSV, and compare two floor plans for a room to see added/removed/changed tables and areas. #1021 added immutable, named revisions of one event-room plan on top of that comparison: an explicit **Save revision** action snapshots the current tables/areas/room geometry (never allocations) under a concurrency-safe revision number; any two revisions, or a revision against the live draft, can be compared or restored, matched by each table/area's stable id rather than its mutable name so a rename never reads as an add+remove; and restoring previews the affected geometry and refuses (unless explicitly overridden) to delete or move a table/area that still holds a live registration or organization assignment — restoring itself never touches registrations or allocations. Issue #1020 replaced the standalone `active` flag with a single `purchasable` boolean covering both standalone order availability and visitor visibility — existing active/inactive products migrated to purchasable true/false; only a purchasable product is orderable standalone, counts toward the required-product rule, and is ever named to a visitor, standalone or as a package line; a required product must be purchasable (enforced at the schema, service, and database-check-constraint layers); a hidden (`purchasable=False`) product can always be newly bundled into a package (there is no longer a separate "disabled" state that blocks this); and the unauthenticated edition/checkout responses now serialise a slim visitor-safe product shape (no `stock`) that excludes hidden products entirely, including stripping any inclusion edge pointing at one, while admin endpoints and a matching MCP `*_product` tool set keep the full shape. Capsule-exchange companion policy remains the only undecided scope; #802 stays open until that rule is confirmed or split out.


### Active acceptance gates

For #953:

- [x] Repository-side visitor sessions and owned order history implemented.
- [ ] Production email delivery verified end to end.
- [ ] Localised public navigation enabled after verification.
- [ ] Privacy/account copy published for the implemented session.

For #1260 (venue rehearsal; see [signage setup](signage-setup.md#rehearsal-required-before-event-use)):

- [x] Repository implementation of all sub-issues (#1261–#1265) and the separate MP4 follow-up (#1349).
- [ ] Two-laptop rehearsal with one deliberately wrong clock: slides match within about one second, a mid-cycle publish switches at the cycle boundary.
- [ ] Offline reload, wake lock beyond the OS sleep timeout and reconnect verified on venue hardware.

## Dependencies and accepted boundaries

- #1408 is implemented: [email categories and per-category consent](decisions/1408-email-categories-and-consent.md) now define who may be mailed (consent, role at send time, verified address). #1407 builds its audience from them.

- #1407 is partial: the [disabled provider-neutral member-mail boundary](decisions/1407-member-mail-foundation.md) validates individual envelopes and builds one-click headers, but sends nothing. The composer `email` channel (frozen audience, per-recipient single-attempt jobs), signed one-click unsubscribe and the suppression list are implemented behind it and refused until a provider is configured. The unsubscribe page, reward-ready trigger, recipient-count confirmation and composer UI are implemented too. Only the provider decision and its adapter/feedback webhook, a real test send, and final wording/retention sign-off remain; no completion is recorded.

- #1195 adds optional self-hosted description drafts to the admin and manager editors. Backend callers now support mounted app-scoped engine keys and bounded transport without automatic retries; authentication activation must follow both caller releases. Repository behavior is implemented; production activation, the French decision and shared-worker contention remain gated on `tjorim/apps#263`. See [configuration and API contract](organization-description-translation.md).

- #1190 and its five repository sub-issues are implemented; see the [review API and upgrade guidance](organization-change-review.md). Production rollout remains gated on `tjorim/apps#262` and `tjorim/apps#263`; account unification remains #1209.

- #1192 provides the verified contact identity for #1193 text review and #1194 logo proposals; #1191 supplies public descriptions.

- #1406 builds on #1405: admin card-type management and default selection, member card/reward history, server-owned reward-due filtering and confirmed hand-out/reversal are implemented. Card snapshots and reversal guards remain owned by the backend; new cards use the active selected type.

- #1404 builds on #1403: per-event members-only setting, verified visitor-session gate for bookings/waitlist, translated sign-in guidance, and preservation of existing registrations. Existing registrations are retained; admin-created registrations remain exempt.

- #953's code prerequisites (#922, #924, #947) are complete; delivery verification is an operational gate.
- #932 is closed under the accepted one-API-worker deployment scope. Remaining process-local limits and metrics are not a planned scaling project. Revisit only if measured load warrants it; see [deployment](../DEPLOYMENT.md).
- #946 is closed: all communications children (#940, #943, #944, #945, #947, #941, #942) are implemented.
- Public communications use fixed forms and rendering, escaped/sanitised content, audited admin changes and explicit locales. Arbitrary pages/HTML/CSS, uploaded audiences, database-managed credentials and bulk marketing email are excluded.
- Web check-in requires live connectivity; no offline write queue is planned. The shared service worker uses additive feature modules; see [Web Push](decisions/941-web-push-foundation.md).
- Retention and push implementations did not automatically republish formal privacy-policy content. That remains owner-managed through the policy editor; see [retention](decisions/934-data-retention-and-erasure.md) and [push](decisions/941-web-push-foundation.md).
- Write guarantees remain in [retry safety](retry-safety.md); delivery operations remain in [outbox operations](outbox-worker.md).

## Completed or superseded work

The ledger records implementation completion, not proof of a production release.
Detailed original specifications and checked acceptance criteria remain in the
Git history; current decisions live in the linked decisions.

| Issue | Outcome | Completed | Evidence | Implementation note |
| --- | --- | --- | --- | --- |
| [#1816](https://github.com/tjorim/champagnefestival/issues/1816) | Repository implementation complete | 2026-12-01 | Migration `026` (PostgreSQL test `test_event_published_migration.py`); `backend/tests/routers/test_event_publication.py`; `frontend/tests/features/admin/editions/EventPublish.test.tsx`; [published and current](frontend-ui.md#published-and-current-1798) | Last slice of #1661. `events.active` is `published` (index `ix_events_published`); the REST field and `?published=` filter, MCP `create_event`/`update_event`/`event_dict`, the generated types, mocks, the Android `EventSummary` and the docs follow, so no event field, label or MCP parameter says "active". Every event in an edition's schedule has one Publish / Unpublish button and an "Unpublished" badge. Visitors see the same events and bookable events before and after (a test compares the public list, the edition payload, stands, signage and booking). The Android app must be updated with the server (see `RELEASE-RUNBOOK.md`). #1661 is complete. |
| [#1798](https://github.com/tjorim/champagnefestival/issues/1798) | Repository implementation complete | 2026-12-01 | Migration `023` (PostgreSQL test `test_published_and_current_migration.py`); `backend/tests/routers/test_publication_vocabulary.py`; `FaqManagement`, `AnnouncementManagement` and `SignageChannels` component tests; [published and current](frontend-ui.md#published-and-current-1798) | Slice 3 of #1661, which completes its acceptance criteria apart from the event rename tracked in #1816. `published` replaces `active` on FAQ items, announcements, signage channels and slides, and `is_current` replaces it on editions (the unique-per-type index is `uq_editions_current_type`). One Publish / Unpublish button, one "Unpublished" badge and one "Current edition" checkbox replace Hide, Disable and the eye icon; MCP parameters, `get_current_edition` and the Android edition model follow. Announcement windows stay scheduling and `published_at` records the last publication. Public URLs keep their names. Events keep `active` until #1816. Updated 2026-12-01 (#1803): an edition that is no longer current is history, but only a published, ended, non-current edition is public; `editions.published` (migration `024`) is that switch. |
| [#1797](https://github.com/tjorim/champagnefestival/issues/1797) | Repository implementation complete | 2026-12-01 | Migration `022` (PostgreSQL test `test_archived_at_migration.py`); `backend/tests/routers/test_archiving.py`, `backend/tests/mcp/admin/test_mcp_admin_archiving.py`; `VenueManagement`, `OrganizationsManagement`, `StampCards` and `OrderQuestionsEditor` component tests; [archive controls](frontend-ui.md#active-archived-published-current-and-revoked-1661-1796) | Slice 2 of #1661. `archived_at` replaces `active` on venues, rooms, table types, organisations, stamp card types and order questions; migration `022` archives every row that was inactive. Archive and restore are convergent `POST /{id}/archive` and `/restore` calls (REST and MCP `archive_*`/`restore_*`), and order questions carry `archived` in their list save. The dashboard has one Archive / Restore button and one "Show archived" toggle, and offers Delete only where nothing refers to the record. A venue with table types now answers a delete with `venue_has_table_types` instead of a database error. Editions, FAQ, announcements and signage (#1798), `Product.purchasable` and people are unchanged. |
| [#1664](https://github.com/tjorim/champagnefestival/issues/1664) | Repository implementation complete | 2026-11-24 | PRs #1759 (backend) and #1760 (dashboard); `pnpm bundle:test`, `pnpm bundle:check`, `pnpm locale:audit`, full frontend and backend suites; [Architecture](ARCHITECTURE.md) | Pure structural moves, no behaviour change. Backend: the 3,300-line `app/mcp/server.py` became one mixin per domain in `app/mcp/tools/`, layout revisions and check-in left their services (`app/models` and `app/schemas` were already packages). Dashboard: `LayoutEditor` (canvas, inspector cards and add dialogs in `venue/layout/`), `VenueManagement` (venue card and the three form dialogs in `venue/management/`), `RegistrationList` (filters, selection and bulk hooks, columns, summary, QR and bulk dialogs in `registrations/list/`) and `mocks/handlers/admin.ts` (one module per domain in `mocks/handlers/admin/`, same route order) were split, together with the other files over about 800 lines: `CheckInPage` (`CheckInCard`), `EventProductsModal` (`editions/products/`), `SignageChannels` (`signage/channels/`), `SignageTemplates` (`signage/templates/`), `PeopleManagement` (`people/management/`) and `HomePage` (`useBubblesEasterEgg`). No source file is above 800 lines except the generated `src/paraglide/*.d.ts`. The lazy-section boundaries and bundle budgets are unchanged; `main.tsx` and `adminFetch.ts` listed in the issue were already below the limit. |
| [#1662](https://github.com/tjorim/champagnefestival/issues/1662) | Repository implementation complete | 2026-11-24 | Migration `019`; [answer storage](../backend/README.md#volunteer-poll-answer-storage-1662); PostgreSQL migration test `test_poll_answers_migration.py`; poll, MCP and editor tests | Yes/no, single-choice, free-text and rating answers share `volunteer_poll_answers` (`kind` plus one value column under `ck_volunteer_poll_answers_value`, composite foreign keys to the question's kind and the option's question), like `registration_order_answers`; `volunteer_poll_selections` stays for meal quantities. The three typed tables are gone and every answer was copied. `edition_poll_options.edition_id` had already been dropped by #1656. `QuestionEditorFields` holds the title, description and option-label inputs that `PollQuestionCard`, `PollOptionsEditor` and `OrderQuestionsEditor` share; each editor keeps its own persistence (the poll saves each change, order questions save one draft). API shapes, CSV and MCP tools are unchanged. |
| [#1655](https://github.com/tjorim/champagnefestival/issues/1655) | Repository implementation complete | 2026-11-24 | Migration `018`; [account link](../backend/README.md#people-linked-to-accounts-1655) and [authorization model](authorization-model.md#linking-people-to-accounts); PostgreSQL migration test; account-link service tests | `people.user_id` (unique) replaces `people.oidc_subject`; `person_account` is the one place that resolves "which person is this account", and the backfill and runtime link use only verified subjects and verified addresses, leaving shared or ambiguous addresses unlinked. Public bookings match an existing person on email and name in `people_service` (a retyped phone no longer splits a person). Merge moves the link, refuses two accounts, and anonymising clears it. Organisation manager access and the members-only gate stay on the verified address by design (#1192). |
| [#1656](https://github.com/tjorim/champagnefestival/issues/1656) | Repository implementation complete | 2026-11-24 | Migration `017`; [stored-field decisions](../backend/README.md#stored-fields-nothing-used-1656); PostgreSQL migration test; push and people API regression tests | `Event.sortOrder`, `ItemDraft.active` and the mapper fallbacks were already gone (the generated types are the client types); `Table.event_id` and `Layout.edition_id` are derived projections. Removed end to end: `people.visits_per_month`, the push `categories`/`event_ids` targeting columns and the copied `edition_poll_options.edition_id`. No push-targeting groundwork is kept, so no follow-up issue is needed; a future design starts from a new opt-in. |
| [#1658](https://github.com/tjorim/champagnefestival/issues/1658) | Repository implementation complete | 2026-11-24 | [Admin data access](frontend-ui.md#admin-data-access-1659), `OrganizationsManagement`, `OrganizationModal` and organisation API tests, `locale:audit` | The generic content-section abstraction is replaced by `features/admin/organizations/` (`OrganizationsManagement`, `OrganizationModal`, `useOrganizationActions`) and `lib/api/organizationsApi.ts`. Organisations have one client type (`Organization`) and one cache, the organisations collection, which the list, the lineup picker and the registration views read; no section key, `ItemDraft` or manual dashboard sync remains. `adminContentApi.ts` is split into organisations, editions, events, products and polls modules, and the editions section has its own file. |
| [#1649](https://github.com/tjorim/champagnefestival/issues/1649) | Repository implementation complete | 2026-11-23 | Migration `015`; [role storage and rollback](../backend/README.md#person-role-periods-1649); PostgreSQL migration test | Directory role history, filters, counts and exports use indexed periods. REST and MCP derive the existing role fields. The editor offers Member and Volunteer, and migration normalises aliases. |
| [#1660](https://github.com/tjorim/champagnefestival/issues/1660) | Repository implementation complete | 2026-11-23 | REST, MCP and dashboard actor-filter regression tests | Resolve names at read time in the audit log, payment ledger, layout revisions, policy history and composer. The dashboard reveals IDs on demand and filters by selecting a named actor. Audit storage and token-IP redaction are unchanged. |
| [#1650](https://github.com/tjorim/champagnefestival/issues/1650) | Repository implementation complete | 2026-11-23 | Migration `014`; [order storage and rollback](../backend/README.md#booking-order-lines-1650); PostgreSQL round-trip test | Indexed stock, canonical delivery quantities, booked price/unit/category and translations on each line. Frozen package rules remain on the booking. Booking edits, product previews, check-in, CSV and MCP keep their existing contracts. |
| [#1651](https://github.com/tjorim/champagnefestival/issues/1651) | Repository implementation complete | 2026-11-23 | Migration `016`; [conversion and rollback](../backend/README.md#product-inclusions-1651); PostgreSQL migration test; included-quantity regression tests | Products bundle others only through `inclusions`. Legacy one-per-N-guests pairs (products and booked frozen rules) became guest-based inclusions, so included quantities are unchanged. The columns, schema fields, MCP parameters, dashboard fallbacks and mocks are gone. |
| [#1652](https://github.com/tjorim/champagnefestival/issues/1652) | Repository implementation complete | 2026-11-23 | Migration `013`; PostgreSQL migration and OpenAPI tests | Shared fixed vocabularies drive API enums and database checks. The migration normalises historical values before enforcing the checks. |
| [#1659](https://github.com/tjorim/champagnefestival/issues/1659) | Repository implementation complete | 2026-11-23 | [Admin data access](frontend-ui.md#admin-data-access-1659), session and collection tests, authenticated navigation and warm-start specs | Dashboard sections share one registry with the sidebar. Section hooks own venue and floor-plan mutations. One authenticated client reads the current token, and writes invalidate the affected Query keys. |
| [#1667](https://github.com/tjorim/champagnefestival/issues/1667) | Repository implementation complete | 2026-11-23 | Interface formatting and plural regression tests, locale audit | Shared locale-aware formatting for dashboard and public dates and times, localised ledger dates and amounts, plural forms in Dutch, French and English, and order fulfilment wording for every product. |
| [#1669](https://github.com/tjorim/champagnefestival/issues/1669) | Repository implementation complete | 2026-11-23 | `dashboard-laptop.authenticated.spec.ts`; [dashboard heading scale](frontend-ui.md#dashboard-heading-scale) | Compact registration defaults preserve saved visibility and keep status, payment and check-in on screen at 1280×800. The floor plan opens fitted with a single toolbar row and an actual-size editing control. The empty organisation review fits on one line, the header uses the admin theme and Programme and Editions are named in Dutch, French and English. |
| [#1653](https://github.com/tjorim/champagnefestival/issues/1653) | Repository implementation complete | 2026-11-23 | Migration `012`; [schema decisions](../backend/README.md#schema-values-and-defaults-1653); PostgreSQL migration and API regression tests | Typed event clocks, validated edition months, optional venue coordinates, contact defaults removed, and database text and timestamp constraints aligned. The schema decisions document retained compatibility fields. |
| [#1440](https://github.com/tjorim/champagnefestival/issues/1440) | Repository implementation complete | 2026-10-29 | Production-worker offline Chromium test and cache lifecycle unit tests; [acceptance record](#public-offline-information-1440) | Content-derived shell cache, allowlisted stale-while-revalidate public information, translated offline timestamp and refused writes; signage cache remains independent. |
| [#1439](https://github.com/tjorim/champagnefestival/issues/1439) | Repository implementation complete | 2026-10-29 | [#1460](https://github.com/tjorim/champagnefestival/pull/1460); [admin action patterns](frontend-ui.md#admin-action-patterns-1439); `RowActions`, edition-name and message-editor tests | One row-action pattern (icon buttons named after action and row, Delete last behind a divider), sentence-case "Add …" actions, one edition display name shared with the backend, a single "Admin Dashboard" title and `ConfirmModal`/`useConfirmDialog` confirmations that name the item and its side effects. |
| [#1434](https://github.com/tjorim/champagnefestival/issues/1434) | Repository implementation complete | 2026-10-29 | [#1452](https://github.com/tjorim/champagnefestival/pull/1452); `document-language` unit and Chromium specs | Document language follows the selected interface language on /admin, /me, /check-in and /venue-plan, including live changes and signed-out routes; Dutch fallback fragments declare `lang="nl"`. |
| [#1432](https://github.com/tjorim/champagnefestival/issues/1432) | Repository implementation complete | 2026-10-29 | [#1453](https://github.com/tjorim/champagnefestival/pull/1453); composer review component tests | Send review shows the saved message per locale with Dutch fallbacks, only the selected channels and their audiences, translated channel labels, the immediate-send effect and a channel-specific final action. No real messages are dispatched in tests. |
| [#1431](https://github.com/tjorim/champagnefestival/issues/1431) | Repository implementation complete | 2026-10-29 | [#1451](https://github.com/tjorim/champagnefestival/pull/1451); `admin-booking-create` Chromium spec; [retry safety](retry-safety.md) | Booking dialog shows event products, suggested quantities and the total, marks required fields, confirms bookings without a required product, and adds a new person without losing the draft. `POST /api/registrations/admin` accepts an optional `idempotency_key` so a retry cannot create a second booking. |
| [#1428](https://github.com/tjorim/champagnefestival/issues/1428) | Repository implementation complete | 2026-10-29 | [#1448](https://github.com/tjorim/champagnefestival/pull/1448); [dismissal policy](frontend-ui.md#dirty-draft-dismissal-policy-1428); [retry safety](retry-safety.md#dirty-draft-dismissal-for-record-editors-1428) | Event, edition, content item, person, member, volunteer and manual registration editors share one dirty-draft guard on Escape, close, Cancel and backdrop: Keep editing or Discard, pristine forms close directly, dismissal is blocked while saving and failed saves keep the draft. |
| [#1425](https://github.com/tjorim/champagnefestival/issues/1425) | Repository implementation complete | 2026-10-29 | [#1449](https://github.com/tjorim/champagnefestival/pull/1449); [retry safety](retry-safety.md#waitlist-and-contact-queue-reads-1425) | Paged contact and waitlist queues with URL-backed status, search and event/product filters, totals that match the filtered result, distinct loading/empty/error states, pending-safe row actions and a confirmation before a waitlist entry is deleted. |
| [#1422](https://github.com/tjorim/champagnefestival/issues/1422) | Repository implementation complete | 2026-10-29 | [#1450](https://github.com/tjorim/champagnefestival/pull/1450); venue-plan and account component tests | Venue plan has sign-in, no-access, edition-picker, loading and retry states; organisation and volunteer-identity load failures retry without a reload; poll loading, error and empty states are distinguishable and translated. |
| [#1433](https://github.com/tjorim/champagnefestival/issues/1433) | Repository implementation complete | 2026-10-29 | [Acceptance record](#first-time-signage-setup-1433-2026-10-29); signage onboarding/editor/channel authenticated Chromium tests | Compatible starter templates open inside the slide dialog, preserve its draft on cancel/save and select the saved template. Labelled representative previews remove the first-content dependency. Required channel/slide inputs and disabled-action guidance are translated; #1420 channel URL context, explicit activation and venue timing are retained. |
| [#1436](https://github.com/tjorim/champagnefestival/issues/1436) | Repository implementation complete | 2026-10-29 | Backend directory API and frontend field-recovery/directory-suggestion regression tests; [implementation record](#admin-directory-recovery-follow-up-1436-2026-10-29) | Translated structured field errors with focus and draft retention, authorised existing-person suggestions, and deliberate reuse/separate creation. Shared-email and merge policies are unchanged; manual browser validation was not run. |
| [#1430](https://github.com/tjorim/champagnefestival/issues/1430) | Repository implementation complete | 2026-10-29 | [Acceptance record](decisions/1430-floor-plan-workspace.md); floor-plan editor component and authenticated Chromium tests | Adjacent independently scrolling map/inspector on laptops, stacked narrow layout, retained keyboard table search, explicit save guidance and all-layout room-count wording. Synthetic dense plan and long allocations verified at three laptop sizes, native 100%/125%/150% zoom and narrow sizes. Existing write, geometry, capacity and revision contracts retained. |
| [#1429](https://github.com/tjorim/champagnefestival/issues/1429) | Repository implementation complete | 2026-10-29 | [Acceptance record](decisions/1429-preparation-editors.md); preparation-editors authenticated browser matrix and event/product component tests | Core scheduling/access and price/stock precede mounted locale-tabbed text. Fixed editor/review actions, separate product list/edit modes, explicit booking-impact scope and shortage review, contextual first-event date guidance and required edition ID/month help. Verified populated synthetic data, long French drafts, keyboard navigation and native 100%/125%/150% zoom at all three target laptop sizes. Backend/payment/retry contracts unchanged. |
| [#1424](https://github.com/tjorim/champagnefestival/issues/1424) | Repository implementation complete | 2026-10-28 | [Acceptance record](decisions/1424-volunteer-plan-navigation.md); venue-plan component and authenticated browser tests | Search, combined room/event/date filters, structured textual statuses, map/list navigation, selected/missing-table focus, skip link and registration return path. Dummy-data coverage includes 1/24/96 tables, long labels, phone/laptop and reduced-height layouts, two-axis wheel and keyboard scrolling, axe and real 125%/150%/200% browser zoom. Owner confirmed dummy data is sufficient for implementation validation; actual venue/hardware rehearsal is not claimed. Admin workspace is covered separately by the completed #1430 entry. |
| [#1423](https://github.com/tjorim/champagnefestival/issues/1423) | Repository implementation complete | 2026-10-28 | Commit `627434e6`; [acceptance record](decisions/1423-volunteer-form-validation.md); identity/API/component tests and authenticated volunteer-form browser matrix | Adjacent identity guidance and focused field errors, stable translated API errors, optional linked-details explanation, local save modes/status/recovery and serial whole-poll writes. Laptop, reduced-height, nl/fr/en, real 125%/150% Chromium zoom, draft preservation and axe checks pass. Browser validation fixed long-answer nested scrolling and identity-button contrast. Everyday-task navigation remains in #1421; no new identity collection or automatic write retry. |
| [#1427](https://github.com/tjorim/champagnefestival/issues/1427) | Repository implementation complete | 2026-10-27 | [Acceptance record](decisions/1427-entrance-workspaces.md); entrance-layout and list-action-reachability authenticated browser tests; attendance, stamp-card and frontend regressions | Explicit scan/manual choices with camera cleanup, focused entrance actions before long orders, responsive cards with sort/selection, pinned shared-list actions, secondary-column defaults preserving saved choices, docked navigation, compact filters/attendance, explicit booking/QR entry, grouped validation/save ownership, named undo with acknowledged guest feedback, authenticated on-demand QR detail loading with rotation/cancellation guards, guarded non-queuing admin entrance writes and dated cross-page bulk review. Verified local phone/laptop, real browser zoom, translated fallback, keyboard and axe cases; hardware scanning and production deployment are not claimed. |
| [#1408](https://github.com/tjorim/champagnefestival/issues/1408) | Repository implementation complete | 2026-10-24 | Migration `010`; consent, category, registration-form and merge/anonymisation backend tests; self-service, confirmation page and admin component tests | Admin-managed email categories (nl required, fr/en optional) with the roles that may use them; consent records per person and category (granted, source, withdrawn) written only by the person themselves, in the account preferences (`GET`/`PUT /api/me/email-preferences`) or through an emailed single-use link for the registration form's updates option; admins can view consent and record an opt-out, never grant it. `Person.marketing_opt_in` is gone. Consent history survives anonymisation and merging; an active consent keeps the address. Sending stays with #1407. See the [decision](decisions/1408-email-categories-and-consent.md). |
| [#1406](https://github.com/tjorim/champagnefestival/issues/1406) | Repository implementation complete | 2026-10-24 | Stamp-card component/check-in tests, authenticated Chromium flow and backend list/count/export regression | Card-type editor with nl/fr/en fields and deactivation; default type selection; member progress, completed cards and rewards; reward-due badges/filter; confirmed hand-out/reversal with translated errors. QR/manual check-in retains stamp progress and earned-reward feedback. Writes are explicit and never automatically retried. |
| [#1404](https://github.com/tjorim/champagnefestival/issues/1404) | Repository implementation complete | 2026-10-24 | Migration `010`; REST/MCP/OpenAPI, membership-gate regression tests and registration e2e | Per-event members-only switch and badge; registration and waitlist require an email-link visitor session matching a current member. Bookings attach to the member Person and session User; translated sign-in guidance and stable errors. Admin bookings bypass the gate; switching the flag keeps existing bookings. Retry decisions are in `docs/retry-safety.md`. |
| [#1403](https://github.com/tjorim/champagnefestival/issues/1403) | Repository implementation complete | 2026-10-24 | Migration `010`; member overview, REST/MCP and regression tests | Advisory places/inactivity settings, sortable capsule-exchange attendance, admin exemptions and current-member email uniqueness including role grants, reactivation and merge. #1404 can build on the unique-email invariant; no automated retirement. |
| [#1360](https://github.com/tjorim/champagnefestival/issues/1360) | Completed | 2026-10-20 | #1360; migration `009`; poll lifecycle, MCP, component/CSV and migration tests | Owner expanded the original third-kind request to all three candidates: single choice, free text (500 characters), and rating (1–5). Typed answer tables and additive wire fields preserve existing reads; volunteer entry/clearing, admin correction after closing, overview and CSV share the kind handlers/maps. Owner-authorised reuse adds optional, event-scoped visitor order questions in migration `009`, with per-order typed answers, shared controls/validation, immutable used definitions, checkout/admin entry and CSV/account display. [Wire and rollback decision](../backend/README.md#volunteer-poll-questions-migration-009). Updated 2026-10-24 (owner-requested follow-up, migration `010`): attendance questions can link volunteer-only events; yes/no answers atomically maintain one confirmed/cancelled registration and party size. Admin/MCP entry, immutable used links, copying without links, protected bookings, translated controls and retry decisions are covered by regression tests. |
| [#1260](https://github.com/tjorim/champagnefestival/issues/1260) | Repository implementation complete; venue rehearsal retains a separate gate | 2026-10-18 | #1261–#1265 (PRs #1270, #1271, #1272, #1301, #1350) and #1349 (PR #1352); [signage epic summary](#signage-epic-1260) | Public `/signage/{channel}` player synced to the server clock, wake lock, offline worker cache, layered template editor, channel/playlist admin and offline/PNG/MP4 exports. Urgent interrupts and video/audio slides remain out of scope. |
| [#1265](https://github.com/tjorim/champagnefestival/issues/1265) | Completed | 2026-10-18 | #1265; archive, capture-failure and offline Chromium export tests | Published-channel PNG snapshots and local-folder HTML/JSON bundles reuse the renderer and epoch clock; translated admin actions and setup/retry guidance. |
| [#1264](https://github.com/tjorim/champagnefestival/issues/1264) | Completed | 2026-10-17 | #1264; draft-projection, renderer/model and authenticated playlist/axe tests | Content → Screen channels: channel links, typed organisation blocks, translated notices, uploads, schedules, drag/keyboard ordering and shared-renderer draft playback. Updated 2026-10-19: channel and slide create/edit dialogs with guarded dismissal. |
| [#1263](https://github.com/tjorim/champagnefestival/issues/1263) | Completed | 2026-10-16 | #1263; shared renderer, layer-model and authenticated editor tests | Layered template editor with uploads, real-data previews, accessible geometry controls, history, translated UI and service-enforced required bindings; see [layer contract](signage-layer-contract.md). Updated 2026-10-19 (PR #1356): Content → Screen channels → Screen templates, guarded create/edit dialogs, frontmost-first layer panel with drag/keyboard ordering and row visibility/locking, direct/add-missing placeholders and contextual properties. |
| [#1190](https://github.com/tjorim/champagnefestival/issues/1190) | Repository implementation complete; production rollout retains separate gates | 2026-10-07 | PRs #1207, #1208, #1211, #1212, #1213; shared-renderer integration | All five sub-issues are closed; review uses the shared table renderer. The full organization rename has no aliases and is folded into migration `004`; see [upgrade guidance](organization-change-review.md#terminology-and-upgrade). Production remains gated on apps#262/apps#263; account unification remains #1209. |
| [#1195](https://github.com/tjorim/champagnefestival/issues/1195) | Repository implementation complete; production activation gated on tjorim/apps#263 | 2026-10-07 | PR #1213; [API contract](organization-description-translation.md) | Editable, stateless translation drafts with configured languages, rate/concurrency limits and stale-result protection. Normal save/submit controls publication; production activation remains apps#263. |
| [#1194](https://github.com/tjorim/champagnefestival/issues/1194) | Repository implementation complete; production serving gated on tjorim/apps#262 | 2026-10-07 | PR #1212; [storage, API and recovery](organization-logo-upload.md) | Validated PNG uploads, private proposals/previews and immediate admin publication. Transactional cleanup and lock-protected reconciliation cover replacement, deletion and crash recovery; production storage/serving remains apps#262. |
| [#1193](https://github.com/tjorim/champagnefestival/issues/1193) | Completed | 2026-10-07 | PR #1211; [API contract](organization-change-review.md) | Private proposal history, admin REST/MCP review, live-edit supersession, actor audits and shared-mailbox notifications. Submission IDs and decisions converge on replay. |
| [#1192](https://github.com/tjorim/champagnefestival/issues/1192) | Completed | 2026-10-07 | PR #1208; [decision](decisions/1192-organization-manager-login.md) | Shared email/OIDC identity with live verified contact checks supplies managed organizations on `/me`. Staff roles remain Keycloak-authoritative; universal password/magic-link unification remains #1209. |
| [#1191](https://github.com/tjorim/champagnefestival/issues/1191) | Completed | 2026-10-07 | PR #1207 | Optional plain-text descriptions in Dutch, French and English (600 characters each), admin REST/MCP editing, public language fallback and conditional vendor display. |
| [#1174](https://github.com/tjorim/champagnefestival/issues/1174) | Completed | 2026-10-07 | Closed sub-issues #1175–#1182; implementation records below | Members, Volunteers, People and registrations share `AdminDataTable` and server paging, sorting, filters and full-result counts. Query pages retain previous data; people mutations are optimistic; only the active edition's complete registration set remains eagerly loaded. [Decision and completion record](decisions/tanstack-db.md#roadmap). Persistence implementation remains separate in #1197. |
| [#1179](https://github.com/tjorim/champagnefestival/issues/1179) | Completed with #1181 | 2026-10-06 | Working-tree implementation; mutation regression tests | Query optimistic edits/deletes with authoritative rollback, overlapping-write coordination, pending rows and session fencing; creates and merges remain non-optimistic. [Implementation and retry policy](people-query-layer.md). |
| [#1181](https://github.com/tjorim/champagnefestival/issues/1181) | Completed with #1179 | 2026-10-06; updated 2026-10-19 | Working-tree implementation; screen and authenticated E2E tests; PR #1356 follow-up | Members, Volunteers and People use server pages, filters, sorting, full-set counts/exports and bounded duplicate lookup; preserved forms, actions and saved columns; retired eager people collection and consumers. Dedicated volunteer creation/editing now matches the People role flow: only a name is required, identity/help periods are optional and can be added or cleared later through UI, REST and MCP; see [contract](people-query-layer.md#optional-admin-volunteer-details-2026-10-19). |
| [#1178](https://github.com/tjorim/champagnefestival/issues/1178) | Completed; consumers migrated in #1181 | 2026-10-06 | #1178; working-tree implementation | Reusable server pages and full-set counts with cancellation, previous-page placeholders, sign-out fencing and live/reconnect invalidation; [handoff](people-query-layer.md). The former people collection was retired with #1179/#1181. |
| [#1182](https://github.com/tjorim/champagnefestival/issues/1182) | Completed | 2026-10-07 | Working-tree implementation; collection, page, live-event and occupancy tests | Active-edition registration collection; shared manual table renderer and Query page hook; bounded server count facets; historical details and selected-event occupancy loaded on demand; server check-in titles preserve historical labels. Frontend (935), backend (1373) and e2e (275, including three timeout reruns) checks passed; [decision](decisions/tanstack-db.md#registration-scope-and-shared-table-1182-2026-10-07). |
| [#1180](https://github.com/tjorim/champagnefestival/issues/1180) | Completed | 2026-10-06 | Working-tree implementation; component tests | Shared manual-mode table with namespaced URL state, debounced search, filters, saved columns, responsive cards, confirmed actions and full-matching adapters; [integration contract](admin-data-table.md). People screen adoption completed in #1181; registrations adopted the controlled renderer in #1182. Updated 2026-10-19 (PR #1356): generated shadcn Pagination shared by tables/ledger, Empty states shared by admin consumers, and Toggle Group filters; query and mutation contracts remain unchanged. |
| [#1177](https://github.com/tjorim/champagnefestival/issues/1177) | Completed | 2026-10-06 | #1177; working-tree implementation | Backend full-set people counts, sortable registration counts, bounded exact email lookup and cursor-streamed filtered people/volunteer CSVs; [contract and scale evidence](people-aggregates.md). Builds on #1176; frontend migration completed in #1181. |
| [#1111](https://github.com/tjorim/champagnefestival/issues/1111) | Completed | 2026-10-02 | #1111; [frontend guide](frontend-ui.md) | Removed `bootstrap`, `react-bootstrap` and `bootstrap-icons`, `data-bs-theme` and every `--bs-*` variable; Tailwind preflight (plus a documented `base`-layer set of document defaults) replaces reboot; the `tw:` prefix, utility `important`, `data-tailwind-migrated` markers, coexistence tests and the generated legacy lint allow-list and exception baseline are gone, with the four shadcn rules configured directly (owned class namespaces are the only allowance). Leaflet, Swiper, the owned stylesheets and every runtime theme now live in cascade layers beneath the utilities; dormant theme declarations that the layering would have activated were resolved to preserve the rendered pages. |
| [#1103](https://github.com/tjorim/champagnefestival/issues/1103) | Completed | 2026-10-02 | #1111 and the #1104–#1123 sub-issues | Tailwind and Base UI are the shared frontend stack and Bootstrap is gone; see [frontend UI guide](frontend-ui.md). Updated 2026-10-19 (PR #1356): generated base-vega Sidebar/Sheet, Toggle Group, Skeleton, Empty and Pagination replace remaining custom admin compositions; shared controls also cover public floor-plan selection and preview theme toggles. |
| [#1123](https://github.com/tjorim/champagnefestival/issues/1123) | Completed | 2026-10-02 | PR #1133; [current styling](frontend-ui.md#cascade-layers) | Custom views and remaining CSS exceptions: owned CSS for `MaintenancePage`, announcement seams and `ThemeSwitcher`; frozen exceptions 15 → 0. |
| [#1122](https://github.com/tjorim/champagnefestival/issues/1122) | Completed | 2026-10-02 | PR #1132; [current styling](frontend-ui.md#cascade-layers) | Owned `Alert`, `Badge` and `Spinner` primitives replace all Bootstrap importers. |
| [#1121](https://github.com/tjorim/champagnefestival/issues/1121) | Completed | 2026-10-01 | PR #1130; [current styling](frontend-ui.md#cascade-layers) | Owned `Button`, `ButtonLink` and `ButtonGroup` replace all Bootstrap buttons. |
| [#1120](https://github.com/tjorim/champagnefestival/issues/1120) | Completed | 2026-10-01 | PR #1129; [current styling](frontend-ui.md#cascade-layers) | Owned public form controls replace the Bootstrap `Form` importers. |
| [#1119](https://github.com/tjorim/champagnefestival/issues/1119) | Completed | 2026-10-01 | PR #1128; [current styling](frontend-ui.md#cascade-layers) | Owned admin Field/Input/Textarea/Select/Checkbox/Switch controls; TanStack form state and write ownership unchanged. |
| [#1118](https://github.com/tjorim/champagnefestival/issues/1118) | Completed | 2026-10-01 | PR #1127; [current styling](frontend-ui.md#cascade-layers) | Owned Card slots and semantic lists replace Bootstrap Card/ListGroup. |
| [#1117](https://github.com/tjorim/champagnefestival/issues/1117) | Completed | 2026-09-30 | PR #1126; [current styling](frontend-ui.md#cascade-layers) | Container/Row/Col and ordinary layout utilities migrated, site breakpoints preserved. |
| [#1108](https://github.com/tjorim/champagnefestival/issues/1108) | Completed | 2026-09-30 | PR #1116; [frontend guide](frontend-ui.md) | Public navigation and disclosure widgets moved to Base UI primitives. |
| [#1110](https://github.com/tjorim/champagnefestival/issues/1110) | Completed | 2026-09-30 | #1110; [icon contract](frontend-ui.md#public-interactions-and-accessibility) | Replaced Bootstrap icon font renderers with decorative Lucide SVGs, preserved labels and saved floor-plan identifiers through a finite compatibility map, removed the stylesheet/lint vendor source and obsolete icon CSS. Theme, accessibility and build checks cover the migration; package removal completed in #1111. |
| [#1109](https://github.com/tjorim/champagnefestival/issues/1109) | Planning completed; migration finished in #1111 | 2026-09-30 | #1117–#1123; [current styling](frontend-ui.md#cascade-layers) | Created the #1117–#1123 migration work. Obsolete inventories and removal gates were consolidated into current styling guidance on 2026-10-07; original findings remain in Git. |
| [#1107](https://github.com/tjorim/champagnefestival/issues/1107) | Completed | 2026-09-29 | #1107; [frontend guide](frontend-ui.md) | Replaced all Bootstrap modals with generated Base UI Dialog/Alert Dialog primitives and all react-select pickers with searchable Base UI Comboboxes; preserved form/save ownership, dismissal, focus, pending/error handling and admin/public portal themes; removed unused modal/select CSS and the react-select dependency. Component accessibility/interaction coverage and browser registration/theme/coexistence checks verify the migration. Review follow-up on 2026-09-30 preserves event drafts across prop refreshes and dirty contact settings across maintenance-mode refreshes; explicit reopen/record switches and successful-save baselines remain supported. A further review follow-up preserves distinct warning-confirmation styling through the owned semantic warning Button variant, with variant and pending-state regression coverage. |
| [#992](https://github.com/tjorim/champagnefestival/issues/992) | Completed | 2026-09-17 | PR #1015; [decision](decisions/992-live-public-render.md); infra `tjorim/apps#209` | Live metadata, JSON-LD, FAQ/schedule and published privacy content, with locale-specific 60-second caching, transactional invalidation and last-known-good fallback. Infrastructure routes the two public paths to the API with a frontend mount and static fallback on 404. #1419 hides disposable server fragments before first paint when JavaScript runs, retaining readable no-JavaScript content (Lighthouse mobile verification pending). #1418 extends rendering to English/French home and privacy paths; deploy the additive routing in `tjorim/apps#296` before releasing the new sitemap and hreflang URLs. Updated 2026-10-27 (PR #1441): the live head preloads the hero photo and the event JSON-LD publishes one `Offer` per distinct required product (price, availability) instead of a placeholder. Updated 2026-12-01 (#1801, step 3 of #1670): the two hard-coded handlers are a registry of public pages (translated slug per locale, wrong-locale redirects, hreflang) and `/sitemap.xml` is generated from it instead of `frontend/public/sitemap.xml`; the routing requirements for `tjorim/apps` are in the decision. #1801 stays open until Caddy routes the new paths. Updated 2026-12-01 (#1803, step 4 of #1670): the registry gains the previous editions pages (`/edities`, `/edities/{id}` and the English and French slugs) and the sitemap lists every published, ended, non-current edition; the new paths need the same Caddy routing in `tjorim/apps`. Updated 2026-12-01 (#1804, step 4 of #1670): the registry gains the producers and sponsors page (`/producenten`, `/en/producers`, `/fr/producteurs`), derived from the lineups of the public previous editions; its paths need the same routing (tjorim/apps#373). Updated 2026-12-02 (#1805, step 6 of #1670): the registry gains the press mentions page (`/in-de-pers`, `/en/in-the-news`, `/fr/dans-la-presse`; migration `027` `news_items`, admin-managed, published per item) and the sitemap lists it while at least one mention is published; its paths need the same routing (tjorim/apps#373), and the optional images add a fourth upload volume (`uploads/public/news`, advisory lock 1805) that needs a Caddy route and a backup change in `tjorim/apps` (tjorim/apps#374, see `docs/news-items.md`). Updated 2026-12-01 (#1802, step 5 of #1670): the registry gains the managed text pages (`/geschiedenis`, `/praktisch` and the English and French slugs; migration `025` `content_pages`, seeded as unpublished drafts) and the sitemap lists each published page; the six paths need the same Caddy routing in `tjorim/apps` (tracked in tjorim/apps#373). |
| [#1006](https://github.com/tjorim/champagnefestival/issues/1006) | Completed | 2026-09-12 | PR #1037; [decision](decisions/1006-volunteer-identity-self-service.md); [unified page decision](decisions/unified-self-service-page.md) | Volunteer self-registration and direct eID correction with checksum validation, linked identity and admin override, available on unified `/me`. Per-edition meal/dinner options and volunteer-owned selections were added on 2026-09-15. |
| [#1021](https://github.com/tjorim/champagnefestival/issues/1021) | Completed | 2026-09-11 | #1021, follows #802 and PR #1018 | Added an immutable `layout_revisions` table (geometry-only snapshot of tables/areas/room, allocations excluded) numbered per layout under a parent-row lock; REST/MCP save, list, get, compare, restore-preview, and restore endpoints matching snapshot objects by stable id; a restore preview that blocks deleting/moving an allocated table or an organization-assigned area unless the caller sets `resolve_allocations`, never itself touching registrations/organization assignments; audit events for save/restore; retry-safety documentation; and admin UI (save/list/compare/restore) alongside the pre-existing cross-date plan comparison, whose scope is now labelled explicitly in the UI. |
| [#932](https://github.com/tjorim/champagnefestival/issues/932) | Completed | 2026-09-07 | PR #1011; [decision](decisions/932-multi-worker-state.md) | PostgreSQL check-in limits and transactional live updates; per-process metrics labelled. One API worker accepted on 2026-09-08; further scaling is not planned. |
| [#934](https://github.com/tjorim/champagnefestival/issues/934) | Completed | 2026-09-07 | PR #1010; [decision](decisions/934-data-retention-and-erasure.md) | Admin anonymisation, restricted NISS/eID reads, consent capture and VPS audit-IP cleanup. Owner publication of privacy text remains separate. |
| [#941](https://github.com/tjorim/champagnefestival/issues/941) | Completed | 2026-09-07 | PR #1014; [decision](decisions/941-web-push-foundation.md) | Anonymous device-scoped push consent, subscriptions, admin test delivery and expiry/retirement. Browser rotation events remain unsupported. |
| [#942](https://github.com/tjorim/champagnefestival/issues/942) | Completed | 2026-09-07 | PR #1016; [decision](decisions/942-central-composer.md) | Announcement/push composer with dispatch-time audience, validation, confirmation and outbox results. All-subscriber targeting only; no bulk email. Updated 2026-10-19: draft create/edit dialogs with guarded dismissal and stable form baselines during polling. |
| [#936](https://github.com/tjorim/champagnefestival/issues/936) | Superseded | 2026-09-05 | #936, PR #990 | Static SEO/PWA corrections in #990; live rendering split into #992. |
| [#944](https://github.com/tjorim/champagnefestival/issues/944) | Completed | 2026-09-04 | #944; Git history | Versioned, sanitised policy drafts/publication, locale enforcement and audit trail. |
| [#937](https://github.com/tjorim/champagnefestival/issues/937) | Completed | 2026-09-03 | #937, PR #975 | QR scanning and connectivity feedback. Offline queues intentionally excluded. |
| [#945](https://github.com/tjorim/champagnefestival/issues/945) | Completed | 2026-09-02 | #945; Git history | Localised announcements with publish windows, safe links, admin preview and urgent-only live alerts. Updated 2026-10-19: create/edit dialogs with guarded dismissal, translated save failures and list refresh after saving. |
| [#935](https://github.com/tjorim/champagnefestival/issues/935) | Completed | 2026-09-02 | #935; Git history | Themed confirmations, accessible mutation feedback, translation fixes and reduced React warnings; 11 documented warnings remain. |
| [#943](https://github.com/tjorim/champagnefestival/issues/943) | Completed | 2026-09-01 | #943; Git history | Localised individual email-client actions and communication preferences; no bulk sender. |
| [#933](https://github.com/tjorim/champagnefestival/issues/933) | Completed | 2026-09-01 | #933; Git history | Capacity-safe party-size edits, order recalculation, accessibility needs and registration deadlines. The `Event.max_capacity` headcount cap this introduced was removed on 2026-09-15 (Git history) as redundant: every registration-required event now gates entry through a required purchasable product, so that product's own `stock` is the sole capacity/sold-out signal — a bare headcount cap with no product to attach it to never had a legitimate use once open (no-registration) and restricted (product-gated) events were the only two shapes. Added the same day: a per-product visitor waitlist (`POST /api/waitlist`, admin queue at `GET`/`PUT .../handled`/`DELETE /api/waitlist{,/{id}...}`) for a sold-out product — a manually-worked, oldest-first queue with no automated promotion or notification, mirroring `app.routers.contact`'s client-generated-UUID shape rather than the REST/MCP-shared services elsewhere in this codebase. |
| [#931](https://github.com/tjorim/champagnefestival/issues/931) | Completed | 2026-09-01 | #931; Git history | Bounded list APIs, server-paginated registrations, full-filter exports/bulk actions and client pagination for smaller admin datasets. |
| [#926](https://github.com/tjorim/champagnefestival/issues/926) | Completed | 2026-08-30 | #926; Git history | Removed the dead table reservation column, derived non-cancelled occupancy from registrations, and shipped a volunteer read-only floor plan linked from check-in. |
| [#927](https://github.com/tjorim/champagnefestival/issues/927) | Completed | 2026-08-30 | #927; Git history | Made the table type the single stored soft capacity source, added locked guest-capacity checks across REST/MCP assignment, preserved plan type editing, and added confirmation, audited override, and distinct overfilled styling. |
| [#928](https://github.com/tjorim/champagnefestival/issues/928) | Completed | 2026-08-30 | #928; Git history | Re-resolved admin/MCP order edits against event products, preserved clamped delivery state, and restricted volunteer edits to validated delivery counts. |
| [#929](https://github.com/tjorim/champagnefestival/issues/929) | Completed | 2026-08-30 | #929; Git history | Triggered blanket cache recovery on each server `ready` frame, before consuming later stream events, including the first connection for restored tabs. |
| [#930](https://github.com/tjorim/champagnefestival/issues/930) | Completed | 2026-08-30 | #930; Git history | Applied one shared spreadsheet-formula guard to every backend registration and volunteer CSV cell, aligned it with the frontend rule, and added export regression coverage. |
| [#922](https://github.com/tjorim/champagnefestival/issues/922) | Completed | 2026-08-30 | #922; Git history | Attached authenticated bookings at creation, added email-proven ownership claims for older unowned bookings, and made owned registrations available to the web and Pebble self-service reads without trusting OIDC email claims. |
| [#947](https://github.com/tjorim/champagnefestival/issues/947) | Completed | 2026-08-30 | #947, PR #952 | Added a durable database-backed outbox, atomic token-bound worker claims, bounded retries, delivery diagnostics and retention, plus independently supervised worker deployment wiring. |
| [#924](https://github.com/tjorim/champagnefestival/issues/924) | Completed | 2026-08-30 | #924, PR #952 | Queued confirmations for public and admin bookings and provided guests with booking references, QR/check-in access, calendar links, and order details through email and the protected guest view. |
| [#940](https://github.com/tjorim/champagnefestival/issues/940) | Completed | 2026-08-29 | #940, PR #951 | Added validated, audited public contact settings with a translated admin form and shared last-good/fallback rendering across contact, maintenance, and privacy pages. |
| [#923](https://github.com/tjorim/champagnefestival/issues/923) | Completed | 2026-08-29 | #923, PR #950 | Persisted retry-safe contact submissions before success, added best-effort organiser notification and scoped limiting, exposed an admin inbox with idempotent handling, and corrected public error surfacing. |
| [#938](https://github.com/tjorim/champagnefestival/issues/938) | Completed | 2026-08-29 | #938, PR #948 | Corrected the backend API and SMTP documentation, removed shipped event CRUD and CSV exports from the backlog, and replaced speculative implementation plans with the canonical audit link. |
| [#921](https://github.com/tjorim/champagnefestival/issues/921) | Completed | 2026-08-29 | #921, PR #948 | Split public-operation buckets, keyed QR check-in limits per registration with a high shared-IP backstop, and added same-IP event-day regression coverage. |
| [#939](https://github.com/tjorim/champagnefestival/issues/939) | Completed | 2026-08-29 | #939, PR #948 | Blocked cancelled registrations across QR, volunteer, and admin check-in paths; rotated cancellation tokens; and disabled cancelled entrance actions in the volunteer UI. |
| [#925](https://github.com/tjorim/champagnefestival/issues/925) | Completed | 2026-08-29 | #925, PR #949 | Kept the last good maintenance value, distinguished HTTP client failures from outages, backed off failed polling, added response caching, and added regression coverage. |
| [#946](https://github.com/tjorim/champagnefestival/issues/946) | Completed | 2026-09-08 | #1014, #1016; issue completion checklist | Communications epic closed after its final child implementations merged. |

## Historical context

Archived findings and acceptance criteria explain past work; they do not
limit future scope. Revise current requirements when needs change, following
[using design guidance](README.md#using-design-guidance).

The original audit reviewed `f392ab9` (`2026.8.2`). Its frontend checks were
run; backend findings were initially static analysis because that environment
had no PostgreSQL. Those results are historical evidence, not a current
repository health claim.

The original findings, specifications and implementation history remain in
Git at `88396baf3275ae40cdd907239a0df6a04baed137`. Consult them for historical
context, not as a checklist of current or future obligations. Current source contracts are indexed in [docs/README.md](README.md).

## Signage epic (#1260)

Repository implementation complete 2026-10-18; the venue rehearsal remains open.
Sub-issues #1261–#1265 are closed, as is the separate MP4 export #1349 (which does
not add video slides or audio). Decisions on the epic's open questions:

- **Urgent interrupts:** out of scope. Screens poll every 30 seconds and apply a
  new revision at the next cycle boundary (#1264).
- **Video slides:** not in scope for now (no clip slide type; may be revisited); #1349 exports a frozen one-cycle MP4 only.
- **Notice text:** one free title and one free text box, no `_nl`/`_fr`/`_en` fields.
  Organisers type any languages they want into the box and they render as typed.
  This replaced the earlier per-language stacking before the first release.

Acceptance criteria mapping:

- [x] Producers, vendors and sponsors appear without re-entry, sponsors with the translated badge; notices are added and scheduled in Content → Screen channels (#1264).
- [x] Template design (background, bound placeholders, stickers) with a draft preview through the shared renderer before publication (#1263, #1264).
- [x] Last known playlist keeps looping offline; wake lock requested behind **Start screen** and re-requested when the tab returns (#1262, implementation).
- [x] Frontend signage unit tests (26) pass; backend and E2E suites passed in the sub-issue deliveries recorded above.
- [ ] Two laptops show the same slide within about one second with one wrong clock, and screens stay awake past the OS sleep timeout. Implemented (offset from lowest-round-trip samples, tested with a wrong device clock) but still needs the physical rehearsal in [signage setup](signage-setup.md#rehearsal-required-before-event-use).


## Signage player follow-up (#1262)

Implementation status: 2026-10-15; venue acceptance remains open.

The public `/signage/{channel}` player now consumes the playlist/time API from
#1260, with a reusable canvas renderer, monotonic corrected clock, boundary
revision changes, translated start controls, wake lock and production-worker
caching. Cuts and an always-visible status dot settle the proposed display
choices. This remains partial until the multi-laptop acceptance rehearsal in
[signage setup](signage-setup.md) is completed, including actual sleep prevention
and offline reload on venue hardware. The editor can reuse `SlideRenderer`.

## Signage template editor (#1263)

Completed 2026-10-16; navigation and editing updated 2026-10-19 in PR #1356 to group templates with channels and use explicit create/edit dialogs. The layer panel now lists frontmost layers first beside the canvas, with drag/keyboard ordering and row visibility/locking. Direct placeholder choices and an add-missing action simplify setup; selected-layer properties are grouped by content, appearance and position and show only relevant fields. All layer changes remain undoable drafts until explicit save. Channel/template navigation uses generated shadcn base-vega line tabs with compact icon labels and accessible keyboard navigation; the same component/line variant is shared with Announcements and People, and public Schedule/Account retain their runtime-theme mode. The editor lives under Content → Screen channels → Screen
templates and reuses `SlideRenderer`; the schema gains backwards-compatible layer
metadata, visibility, locking, font, alignment and image-fit defaults. The
[layer contract](signage-layer-contract.md) documents geometry, required bindings,
the Arial/Georgia/monospace font list, Lucide/uploaded stickers and the decision
to keep geometry exclusively in templates. Existing organisation and slide records
provide preview content with the same translation fallback as the player.

- [x] Custom backgrounds, logo/name placeholders and stickers render with existing content.
- [x] Frontmost-first layer panel with drag and keyboard ordering, row visibility/locking, direct placeholder choices, add-missing restoration and contextual properties; 1,187 frontend unit tests and the four-case authenticated editor run (setup, existing editor flow, desktop/mobile layer controls) pass, including axe accessibility checks at both widths.
- [x] Missing required visible bindings are flagged before saving for a preview kind; the service rejects assignment and shared-template edits that violate slide requirements.
- [x] Editor and player use the same renderer and tested top-left coordinate contract.
- [x] Frontend lint, formatting, typecheck/build and the full unit suite pass. All 373 other browser cases passed in the full run; the editor case passed after correcting an ambiguous rotation-field test locator. The latest targeted suite has 12 frontend signage tests; 14 backend signage tests and backend lint/format/typecheck pass.


## Signage channels and playlist editor (#1264)

Updated 2026-10-19: channel details and slides open in the shared admin dialogs;
creation and editing have explicit titles, Save/Cancel and dirty-dismissal confirmation.
The selected channel’s playlist and export actions stay in the section.

Completed 2026-10-17. Content → Screen channels manages edition-bound channels,
public links and active flags. The playlist supports producers, vendors and
sponsors separately (existing all-organisation blocks remain supported), translated
notices and uploaded images. Compatible templates come from #1263. Explicit saves
publish each change; drag handles and arrow buttons save a complete playlist order.

The authenticated, read-only preview projects drafts with the same organisation
expansion and schedule rules as the public API, including inactive channels. It
plays through `SlideRenderer`, reports expanded duration/count, and respects slide
active flags and the selected preview instant. Local schedule inputs become
timezone-aware API timestamps. Notices are a single free title and text, typed as the organiser wants them shown
(changed 2026-10-18; the earlier per-language stacking was dropped). Public screens poll every 30 seconds, with a five-second API cache,
and apply content revisions at a cycle boundary. Urgent interruptions remain out
of scope. #1265 reuses this published channel/playlist contract for frozen PNG and offline exports; #1262's venue
hardware rehearsal remains a separate acceptance gate.

- [x] Producers, vendors, sponsors and notices can be added, reordered and timed.
- [x] Active flags and schedule boundaries filter both previews and public playlists.
- [x] Channel links can be copied and opened in the public player.
- [x] Draft playback uses the shared renderer without publishing changes.
- [x] English, Dutch and French UI, targeted unit/backend tests and authenticated Playwright/axe coverage.
- [x] Frontend lint, formatting and production build (including typecheck); 1,163 tests in the full unit run, followed by 21 focused final regression checks; all 375 Playwright cases and 1,626 backend tests pass. Backend delivery tests use both `DATABASE_URL` and `TEST_DATABASE_URL` pointed at the local test database.

See [retry safety](retry-safety.md#channels-and-playlist-editor-1264) for explicit-save
and uncertain-response handling. This records repository implementation, not a
production deployment or completion of the venue rehearsal.


## Signage exports (#1265)

Completed 2026-10-18. Channel admin downloads the currently published playlist
as a local-folder HTML player with frozen PNG slides and JSON, or as a PNG-only
ZIP. The existing renderer and epoch/duration clock are reused. Building the bundle
is justified by cold offline startup, which service-worker caching cannot guarantee.
See [setup and rehearsal](signage-setup.md#cold-start-offline-exports-1265).

- [x] Local-folder playback without network access; timing follows the system clock.
- [x] Shared-renderer 1920×1080 images, also used directly in offline playback.
- [x] Frontend lint, formatting, translation parity and production build/typecheck pass; all 1,169 unit tests and the authenticated offline export browser test pass. A pagination timeout in the first full run passed on targeted and full reruns.

This records repository implementation; the two-laptop venue rehearsal remains
required before event use.


CI follow-up for PR #1350 (2026-10-18): generated HTML is now a raw template
and player JavaScript is emitted from typed, self-contained functions. The locale
audit checks the export code without exclusions, and the exported page title uses
the translated start label. Locale audit, formatting, lint, export regression tests,
offline browser playback and production build/typecheck pass.

## Video export implementation and activation (#1349)

Application integration implemented 2026-10-18, activation/venue validation pending. [#1349](https://github.com/tjorim/champagnefestival/issues/1349)
is the separate MP4 follow-up excluded from #1265. Browser-rendered PNGs and a
frozen published duration manifest go through an authenticated background export
job to [apps#273](https://github.com/tjorim/apps/issues/273), a shared private media
worker. No server-side Chromium is required. [Travel #457](https://github.com/tjorim/travel/issues/457)
migrates its existing video derivatives to a separate profile on the same worker.

Preferred delivery order: worker contract and profiles, Travel privacy/output
parity and production cutover, then Champagnefestival MP4 activation. The contract
and worker are now available in [apps commit cbb88ec](https://github.com/tjorim/apps/commit/cbb88ec9f19d1ea3e429ad9e1e7b8679239379ad).
The adapter uses that v1 contract and remains opt-in. Review hardening for
#1352 bounds preparation to 45 minutes (including admission, upload/submit and
cleanup) and makes malformed worker responses back off without blocking other
exports; lifecycle regressions cover both cases.
The synchronized HTML and PNG exports remain independent of this service.

- [x] Shared worker v1 contract, limits and durable lifecycle available (apps cbb88ec).
- [ ] Production wiring, private storage mount and Travel parity/cutover verified.
- [x] Admin-only snapshot/upload, durable jobs, translated progress/errors and private MP4 download implemented with documented retry safety (migration `008`; `signage_video` adapter and lifecycle tests).
- [x] Local real-worker 1080p output matches PNG captures; ffprobe and frame-by-frame/Chromium checks cover cuts/final hold and one-slide output. Postgres lifecycle tests cover privacy, cancellation, restart, expiry and outages. Local encoder: ffmpeg 8.1.3; production uses the worker’s pinned 8.0.1 image and still needs rehearsal.
- [x] Local frontend/backend checks and signage admin browser tests pass (1,676 backend tests; 36 final signage checks including real encoding; 1,170 frontend tests plus capture-cancellation regression; production build, typecheck, lint and formatting).
- [ ] Representative venue tooling/playback and production pinned-encoder rehearsal pass.

The full scope and acceptance criteria remain in #1349. This section records
partial delivery and does not mark the video feature complete or change #1265's
original HTML/PNG scope.

### Organisation preparation follow-up (#1435, 2026-10-29)

Partial implementation: organisation-specific labels, identity/type/contact first,
explicit public temporary-image choice (not a private draft), upload-after-save
guidance, mounted language tabs and a saved-content manager overview precede the
existing proposal and separate logo upload. Verified-account guidance explicitly
excludes staff privileges. Laptop (1366×768) and phone (390×844) Chromium setup/contact/save and
manager-only summary/long-translation checks pass. Component and API tests cover
proposal submission, acceptance/rejection, access isolation and logo storage.
Acceptance remains open pending a single combined real-backend browser rehearsal
of create → contact → proposal → acceptance/rejection. File storage and side-by-side review contracts are unchanged.

### Admin directory recovery follow-up (#1436, 2026-10-29)

Implemented translated server-field recovery in person, member, volunteer and
booking-person forms: structured schema locations and stable phone/identity
codes identify the input, set accessible error associations and focus it while
retaining the draft. People creation uses bounded authorised directory search
to offer opening an existing record, or deliberately saving a separate person.
Shared-email creation, duplicate-row warnings, merge keeper/swap and merge
contracts are preserved. No merge consequence claims or retry-policy changes.
Regression coverage includes correction, unsupported email input, shared email
creation and existing-person suggestions. Manual browser validation was not run
for this change; #1422 outage retention and #1423 self-service scope remain
unchanged.

## First-time signage setup (#1433, 2026-10-29)

Sub-issue of #1426; original browser findings and boundaries remain in
[#1433](https://github.com/tjorim/champagnefestival/issues/1433). The setup path is
in [signage setup](signage-setup.md#first-channel-and-notice-1433).

- [x] Channel name, valid public link name and edition requirements are stated next to the fields; edition is also programmatically required. Invalid channel/slide requirements explain disabled Save/Preview actions.
- [x] The existing template editor opens inside the slide dialog with the selected slide type fixed and required placeholders already separated on the canvas. Organisation and notice compatibility still uses the existing required-binding validation; image templates may be empty because the slide supplies the artwork.
- [x] Template previews use labelled representative notice text, organisation data/logo or image artwork before real content exists. The static sample asset is preview-only, never uploaded or persisted into slides/templates.
- [x] Creating or cancelling a template returns to the retained slide draft. Saving selects the returned template without saving the slide or changing channel activity.
- [x] Existing #1420 URL state retains the selected channel across Templates/Channels. Nested template creation retains the slide context without a tab change.
- [x] Existing translated guidance distinguishes unsaved preview, saved publishing, channel/slide activity and schedules, 30-second venue polling and cycle-boundary propagation. No automatic activation was added.
- [x] Synthetic clean first-notice keyboard journeys and axe scans cover 1280×800, 1366×768 and 1440×900 in Dutch, French and English. Existing template editing/required-binding/dirty-dismiss and channel/reordering browser tests remain covered. These are local mocked-data checks; venue/device, sync, offline and export rehearsal remains separate under #1260.

The frontend unit suite, lint, formatting, typecheck/build and message parity
checks accompany this change. [Retry safety](retry-safety.md#first-use-signage-template-creation-1433)
retains explicit, non-retried template creation; uploaded-file storage and advisory
locks are unchanged.

Stacked PR validation on #1461 passes the production build, frontend lint,
formatting and 19 targeted signage unit tests. Bundle size is 2913.0 KiB total
against a 2910 KiB budget; entry/admin/eager remain within budget. No budget
was raised.


### Public offline information (#1440)

The installable public site previously failed on an offline reload. A production
worker now precaches the built shell and static assets with a content-derived
revision, and warms the active festival, FAQ, announcements and public settings.
Successful public responses retain their retrieval timestamp; stale responses
revalidate in the background. The offline notice uses the oldest saved response
timestamp, and explains that information may be outdated. External map tiles
still require connectivity; the saved venue address remains available.

- [x] One online visit enables offline reload with schedule, FAQ and venue details.
- [x] Offline public form submissions are refused with translated guidance; nothing is queued.
- [x] Changed build content changes the cache revision; activation deletes older public caches only (unit tested).
- [x] Playwright offline mode exercises the production worker, independently of MSW.

The signage cache has its own lifecycle. Authenticated APIs and all writes remain
outside the public cache; existing retry contracts remain in force.


### Actor attribution (#1660)

- [x] Audit, ledger, layout revision, policy and composer views show actor names with IDs available on demand.
- [x] REST and MCP share the actor resolver.
- [x] The audit filter offers named actors.
- [x] No additional personal data is stored in audit rows.
