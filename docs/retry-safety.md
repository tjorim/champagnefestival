# Write-operation retry safety

Network timeouts are ambiguous: the caller cannot know whether a write committed.
Every new or changed write operation must therefore make an explicit retry-safety
decision during implementation. This document is the inventory and contract for
writes that browsers, event-day clients, MCP callers, or automation may retry.

An idempotency key is an opaque retry token. It is never a credential, does not
grant access to a stored response, and does not replace normal authorization.

## Registration column preferences

Registration column visibility replaces the localStorage value with the complete
saved user choices. Repeating the same save is retry safe because it writes the
same value; no automatic retries are performed. Temporary defaults for empty
columns are derived only for rendering and are not included when saving another
column choice.

## Response-model migration (#1657)

The admin FAQ and integration-client services now return existing output models;
MCP adapters dump them in Python mode to preserve their previous dictionaries and
datetime values. This changes response construction only. FAQ create/update/reorder
and credential create/rotate remain **not retry safe**; FAQ deletion and credential
revocation retain the convergent-state-only contract below. No replay storage or
automatic retry is introduced.

## Supported strategies

- **Natural-key upsert:** repeated application of the desired state converges on
  one resource selected by a stable business key.
- **Client-generated resource ID:** the caller chooses the resource identity and
  repeats a create with that identity.
- **Optimistic concurrency:** a version or precondition prevents a stale repeat
  from overwriting newer state.
- **Server-side replay:** the server stores the result against an opaque,
  client-supplied key and returns it for an identical retry.

If none is implemented, the operation is **not retry safe**. Clients must first
reconcile state with a read and must not blindly retry it. Calling this out is a
deliberate decision, not an implicit idempotency guarantee.

## Member-mail transport foundation (#1407)

`MemberMailProvider.send` is **not retry safe** by contract and performs no
automatic retries. Only the disabled adapter ships; it returns `disabled`
without any side effect. The delivery key is an integration requirement, not
implemented provider deduplication. A future adapter must document and test
provider replay/reconciliation before durable outbox retries are enabled.
`accepted` does not mean delivered; `unknown` must be reconciled rather than
blindly resubmitted. See the [foundation boundaries](decisions/1407-member-mail-foundation.md).

Composer `email` channel: `composer_message_email` jobs (one per frozen recipient) have a single
attempt and are **not retry safe**; no outcome other than `accepted` is ever resubmitted, and a job
reclaimed after a lost worker (`attempt_count > 1`) is recorded as uncertain instead of sent again.
Scheduling follows the existing composer strategy (row lock plus state check). Dispatch is convergent
(a sent message is a no-op). `POST /api/mail/unsubscribe` is **convergent and safe to repeat**: it
ends the open consent for the signed category and a repeat changes nothing. `email_suppressions` writes
are convergent (the first reason is kept). The `reward_ready_email` job is single-attempt and not retry safe on the same terms as composer email; its dedup key (`reward-ready:{reward id}`) makes queuing it convergent. The composer UI uses `retry: false` for scheduling and sends `expected_email_audience`, so a stale confirmation is refused rather than sent; an ambiguous schedule request is reconciled by re-reading the message state.

## Inventory

| Operations | Callers | Decision |
| --- | --- | --- |
| Bulk create rooms, table types, tables, and layouts (`POST /api/*/bulk`; MCP `bulk_create_*`) | REST and MCP automation | **Server-side replay.** The REST routers and MCP adapters call the same service functions and accept the same `idempotency_key`. |
| Record a payment transaction (`POST /api/registrations/{id}/transactions`; MCP `create_payment_transaction`) (#1019) | Admin browser and MCP automation | **Server-side replay**, scope `payments.record_transaction`, same `check_idempotency_key`/`record_idempotency_key`/`commit_with_idempotency_guard` primitive as the bulk-create operations above, with the same 72-hour replay window, actor isolation, payload-hash conflict, and concurrent-first-use serialization via the unique `(scope, key)` constraint. Actor labels are resolved on both the original response and replay from current records and excluded from the stored replay payload. A client-generated `idempotency_key` is required to make a retry after a timeout safe — without one, an ambiguous submission could book or refund the same money twice, since each call always appends a new, immutable ledger row rather than converging on an existing one. |
| Admin creates a booking (`POST /api/registrations/admin`, optional `idempotency_key`) and adds a person from the booking dialog (`POST /api/people`) (#1431) | Admin browser | **Booking: server-side replay when a key is sent**, scope `registrations.admin_create`, same `check_idempotency_key`/`record_idempotency_key`/`commit_with_idempotency_guard` primitive, 72-hour window, actor isolation and payload-hash conflict as the payment ledger. The replay response is stored in its serialized `RegistrationOut` form and staged in the booking's own transaction, so a replay returns the first booking and writes no second booking, audit entry, confirmation job or live event; the same key with a different body is a 409. Without a key (MCP, the poll registration flow, older clients) the create stays **not retry safe**. The browser dialog sends one key per distinct request body and keeps it across retries after a failed attempt (`retry: false`, no automatic retry); editing the draft creates a new key, so an edit after an ambiguous result can still book twice and the organiser should check the person's bookings first. The completion step never re-submits: it only opens the existing booking. **Person: not retry safe, but a retry cannot duplicate.** `POST /api/people` keeps its server-generated identity and its documented decision. The dialog creates the person only on an explicit "Add and select", selects the returned person at once and keeps that selection when the booking later fails, so retrying the booking reuses the person. After an ambiguous person create the dialog's duplicate check (same email or phone) offers the first person instead of creating another. There is no composite create-person-and-booking endpoint. Tested in `backend/tests/routers/test_registrations_admin.py` and `frontend/tests/features/admin/registrations/RegistrationCreateModal.test.tsx`. |
| Public and volunteer registration check-in | Event-day Android, browser, and volunteer clients | **Natural-key upsert.** Registration ID is the stable key; checked-in and strap-issued flags only converge from false to true. A repeat returns the current registration and reports that it was already checked in. The strict bucket is per registration, so one guest's retries do not consume another registration's allowance; a separate shared-IP abuse ceiling can still reject unrelated registrations when the venue-wide ceiling is exceeded. |
| Updates (`PUT`), including registration party-size/table assignment/over-capacity confirmations, table-type capacity changes, registration order/delivery updates, application settings, venue details/coordinates, FAQ reorder, and volunteer poll option labels | Browser, volunteer, and MCP admin clients | **Not retry safe.** They currently have no version precondition; clients must read and reconcile after an ambiguous result. Seating writes use row locks to preserve capacity decisions, and an over-capacity confirmation is separately audited, but replay can still produce a second audit entry or overwrite newer state. Registration party-size/order updates re-resolve authoritative product data and preserve delivery counts, while volunteer delivery updates change only delivery counts. Clients must reconcile before retrying; optimistic concurrency is preferred if automatic retries are added. The Android guest screen sends volunteer delivery and wristband updates once, one at a time and with absolute values, and reads the registration again after a failure (`RegistrationDetailViewModelTest`). |
| Edit an edition's lineup entries (`PUT /api/editions/{id}` with `lineup`; `POST /api/editions`; MCP `create_edition`/`update_edition`) (#1226, #1654) | Admin browser and MCP admin clients | **Not retry safe for concurrent edits, convergent for a repeat.** The lineup (an ordered list of `{organization_id, role, sponsor_tier}` entries) is written as one whole value with no version precondition, so repeating the same request after an ambiguous result reaches the same state, but a second admin's reorder, role or level change made in between is silently overwritten; reconcile via a fresh `GET /api/editions/{id}` before retrying. Omitting `lineup` keeps the stored entries, so a retried request that only changes other fields cannot reset them. Nothing is advertised as automatically retryable. |
| Every MCP tool that changes or deletes an existing record, including `restore_layout_revision`, `merge_people`, `publish_policy_draft`, `schedule_composed_message` and `set_volunteer_poll_order`, and `create_payment_transaction` (#1889) | MCP admin clients | **Revision precondition.** `expected_revision` is required and compared under the row lock (`app/services/record_revision.py`); a stale one writes nothing and returns `outcome: "revision_conflict"` with the current record. For these tools this replaces every "no version precondition" caveat in this document; the HTTP routes keep it. Tools without a revision (archive, restore, activate, deactivate, single switches, reorders) keep their own decision. A repeat after an ambiguous result is safe: if the first attempt was committed and changed the record, the repeat gets a conflict that shows the result. A payment retried with the same `idempotency_key` is replayed before the revision is checked, so it keeps its original revision. |
| Update an edition's scratchpad (`PUT /api/editions/{id}/scratchpad`) | Admin browser | **Not retry safe, same reasoning as application settings above.** A full overwrite of `Edition.scratchpad` with no version precondition — a *repeated* PUT after an ambiguous result is itself convergent (same content in, same content out), but a concurrent second admin's edit can be silently lost. Deliberately its own lightweight resource rather than folded into `PUT /api/editions/{id}` (`EditionUpdate`), so editing it never requires fetching or resubmitting the much heavier full edition payload. |
| Deletes, account/token revocation, and integration-client revocation | Browser and MCP admin clients | **Natural resource key, convergent state only.** Repeating reaches the same absent/revoked state, although the response can change to not-found. Callers needing the original response must reconcile. An integration client is revoked when `revoked_at` is set (the separate `is_active` flag was removed in #1796), so a repeated revoke returns 409 "already revoked" and leaves the first revocation time unchanged; revoked clients stay rejected and cannot be rotated. |
| Anonymise a person (`POST /api/people/{id}/anonymise`) | Admin browser | **Natural resource key, convergent state only.** The pseudonym is derived from the stable person ID, so repeating it after an ambiguous result reaches the same anonymised row rather than a second, different rewrite. Refuses (409) a person with a NISS/eID on file every time, not just the first call — that refusal is not itself retryable into success. |
| Create a policy draft (`POST /api/policies/{key}/draft`) | Admin browser | **Not retry safe.** Server-generated version ID and `version_number`. A retry after an ambiguous result either creates a second, unwanted draft or — if the "one open draft per policy" partial unique index already rejected a concurrent duplicate — cleanly 409s instead of silently duplicating; callers must read `GET /api/policies/{key}` and reconcile before retrying rather than assume success or failure. |
| Edit a policy draft (`PUT /api/policies/{key}/draft`) and discard it (`DELETE /api/policies/{key}/draft`) | Admin browser | **Not retry safe (edit); natural resource key, convergent state only (discard).** The edit has no version precondition — the same general-`PUT` caveat above applies: reconcile via a fresh `GET` before retrying rather than blindly resubmitting stale content. Discard converges to "no open draft" and repeating it after the draft is already gone or already published simply 404s. |
| Publish a policy draft (`POST /api/policies/{key}/draft/publish`) | Admin browser | **Natural resource key, convergent state only — safe to retry after an ambiguous result, but not safe to resubmit deliberately.** The policy row lock plus the partial unique indexes on `(policy_key)` for `status='draft'`/`status='published'` (see #944) mean a retry can never double-publish or double-supersede: if the first attempt actually committed, the retry finds no open draft left and 404s cleanly instead of corrupting state. It is not a blind-repeat-safe operation in the idempotency-key sense — a deliberate second publish requires a new draft — but an ambiguous network result never needs anything beyond checking `GET /api/policies/{key}` before deciding whether to create another draft. |
| Contact submission (`POST /api/contact`) | Public browser | **Client-generated resource ID.** The browser retains one UUID for an attempt; repeating it returns success without inserting another message or sending another notification. A fresh form submission gets a fresh UUID. During maintenance mode non-admins get `503 maintenance_mode` before anything is written, also on a replay. |
| Mark contact message handled (`PUT /api/contact/{id}/handled`) | Admin browser | **Natural-key upsert.** The first call records `handled_at`; repeats preserve that timestamp and return the same handled state. The admin inbox (#1425) disables the row's button from the click until the request fails, so a repeated click sends one request; a failure stays on that message and the button is offered again, and nothing retries automatically. Tested in `frontend/tests/features/admin/content/ContactMessagesManagement.test.tsx`. |
| Waitlist submission (`POST /api/waitlist`) | Public browser | **Client-generated resource ID**, same shape as contact submission above — one UUID per attempt, `ON CONFLICT DO NOTHING` on `id` so a retry after an ambiguous result never creates a second queue entry. The maintenance-mode refusal of the contact form applies here too. |
| Mark waitlist entry handled (`PUT /api/waitlist/{id}/handled`) | Admin browser | **Natural-key upsert.** Same shape as marking a contact message handled — the first call records `handled_at`, repeats preserve it. The waitlist queue (#1425) disables the row's button the same way and keeps a failure on that entry. The action only records that staff made contact: it sends no message, reserves no stock and promotes nobody, so the manual oldest-first policy is unchanged. Tested in `frontend/tests/features/admin/registrations/WaitlistManagement.test.tsx`. |
| Delete a waitlist entry (`DELETE /api/waitlist/{id}`) | Admin browser | **Natural resource key, convergent state only.** Repeating reaches the same absent state; a retry after the entry is already gone 404s rather than erroring. The admin queue (#1425) asks for confirmation naming the person, product and event before sending the request, keeps the dialog open with the error on failure, and treats a 404 (already removed) as success, because the absent state is what the delete was after. Nothing retries automatically. Tested in `frontend/tests/features/admin/registrations/WaitlistManagement.test.tsx`. |
| Replace a volunteer's own answer to one poll question (`PUT /api/me/volunteer/poll/questions/{id}`) and dietary note (`PUT /api/me/volunteer/poll/note`) | Volunteer browser (self-service) | **Convergent replace, safe to retry.** Each write replaces only rows keyed by the caller's own `volunteer_id` and that one question (the meal picks of a meals question, or the single yes/no answer with an absolute `people` count), so repeating the same body after an ambiguous result always lands on the identical state — it can never touch another volunteer's answers or duplicate one (each option appears once with an absolute quantity, so a repeat never adds up). After the question closes a retry gets the 409 `poll_question_closed` instead of changing anything. The same full-replace pattern as `replace_help_periods` and registration `allocations` (see below). |
| Claim by verified OIDC email (`POST /api/me/registrations/claim-verified-email`) | Signed-in browser | **Convergent, safe to blindly retry.** Every booking always collects an email regardless of sign-in state, so an unowned registration under an OIDC account's own `email_verified: true` claim is almost always the same person, not a separate identity to prove — but never linked without the caller explicitly confirming first (`GET /api/me/registrations/claimable` previews the match; nothing is written until the caller clicks confirm). Reuses the same existing-owner-protected `claim_unowned_registrations_for_email` the manual claim uses: a repeated call with the same email links nothing new once already claimed. No dedup needed. The same write may also link the caller's account to the one unambiguous person holding that address (`person_account.link_by_verified_email`, #1655): it only ever sets `people.user_id` from `NULL`, so a repeat finds the existing link and writes nothing (no second audit entry). |
| Admin assigns a registration to a volunteer (`POST /api/registrations/{id}/assign-volunteer`) | Admin browser | **Convergent, safe to blindly retry.** Same existing-owner-protected `claim_unowned_registrations_for_email`-style write, admin-triggered instead of self-service: 409s if the registration is already linked to anyone, no-ops on a repeated call once linked. The ownership check and the write itself happen under a `SELECT ... FOR UPDATE` lock on the registration row (`populate_existing=True` so the already-loaded router object is refreshed rather than read stale from the identity map) — closes a race where two concurrent assignments to different volunteers could both observe `user_id IS NULL` and the later commit would silently win; now exactly one of two concurrent callers gets 409. It resolves the volunteer's account through `people.user_id` (#1655); no volunteer link means 422, as before. |
| Visitor magic-link request (`POST /api/visitor-sessions/request`) | Public browser | **Not retry safe with the same requested email.** Same shape as the guest-access-token request above: a new request for the same email overwrites (not appends to) the one outstanding link — a deliberate replace, not append-only replay storage — and the response is generic regardless of match, so a caller cannot distinguish "already had a link" from "sent a new one." A deliberate repeat is harmless (the visitor just gets a fresh link and the old one stops working), but that is a product property of this specific write, not a general idempotency guarantee. |
| Visitor magic-link redemption (`POST /api/visitor-sessions/redeem`) | Public browser | **Not retry safe with the same link.** The link is consumed atomically with `VisitorSession` creation (and any currently-unowned registration matching the verified email being claimed onto that session's user) — a concurrent-redemption row lock guarantees only one of two simultaneous replays can win. After an ambiguous response, the browser must reconcile through `GET /api/visitor-sessions/status` (or a fresh `GET /api/me/registrations`, since the resulting session cookie is already set either way) rather than replay the token — a second redemption attempt with the same link cleanly 401s once the first one committed. |
| Visitor session refresh (any authenticated `GET`/`POST` while a visitor-session cookie is presented) | Public browser | **Convergent — safe to retry.** Every dependency resolution that accepts the cookie extends the sliding 7-day idle window (`VisitorSession.expires_at`, capped by the never-extended 30-day `hard_expires_at`) as a side effect; repeating the same authenticated request extends the same way each time, with no additional state created. Sign-out (`POST /api/visitor-sessions/sign-out`) is likewise convergent — deleting an already-deleted session is a no-op. |
| Single creates, layout copy, people merge, registration creation, Pebble token creation, and integration-client creation/rotation | Browser, public clients, and MCP automation | **Not retry safe.** Server-generated identity or an external side effect makes blind retry unsafe. Use server-side replay or a client-generated resource ID before adding automatic retries. Secret-returning operations must not gain replay storage without a separate security review. |
| Admin table writes through the tables collection (#1165): create (`POST /api/tables`), update (`PUT /api/tables/{id}` for name, table type, position and rotation) and delete (`DELETE /api/tables/{id}`) | Admin browser | **No client-side retry; decisions unchanged.** The collection's `onUpdate` and `onDelete` handlers send one `PUT`/`DELETE` per changed row with `retry: false` and never resubmit. Because the outcome of a failed or ambiguous `PUT` is unknown, the handler refetches the table list before the optimistic change is rolled back, so the operator sees the server's state instead of replaying a stale write. The `PUT` is not retry safe (no version precondition; a repeat carrying the same absolute values converges, but could overwrite a concurrent edit). Create stays **not retry safe** (server-generated id) and is applied as a direct write only after the response arrives, so an ambiguous create is never shown as success. Delete stays **natural resource key, convergent state only**; it is optimistic through `onDelete` and rolls back after a refetch if the server refuses, and the layout editor blocks it up front for a table that still holds bookings (the server rejects that delete). Moving a write behind a collection handler does not add retry safety; the handlers (explicit `refetch()`) are tested in `tests/lib/collections/adminTablesCollection.test.ts`. |
| Admin people, member and volunteer writes (#1179/#1181): `POST /api/people`, `/api/members`, `/api/volunteers`; `PUT` on their `/{id}` endpoints, `DELETE /api/people/{id}`, and `POST /api/members/{id}/deactivate` / `reactivate` and `POST /api/volunteers/{id}/deactivate` / `reactivate`; `POST /api/people/{id}/merge/{duplicate_id}` | Admin browser | **No client-side retry (`retry: false`); decisions unchanged.** Creates and merge remain **not retry safe** (server-generated identity or cascading side effects) and non-optimistic. Updates remain **not retry safe** (no version precondition); deleting a person remains **natural resource key, convergent state only**, with responses potentially changing to not-found. The dedicated `deactivate` / `reactivate` actions (`deactivate` formerly `DELETE`; nothing is deleted) are **convergent and safe to repeat**: they target an existing person by key and move it to a final state that a repeat does not change (no second audit entry, no error). Update/delete/end mutation callbacks optimistically patch Query pages, refetch before rollback on failure, and invalidate lists, counts and person details on settlement. Failed refetches retain the pre-write snapshot; concurrent optimistic writes are reapplied instead of erased by another write's rollback. Requests for the same person persist in order. Session fences and query-instance checks discard late callbacks after sign-out or replacement. Ending volunteering (`POST /api/volunteers/{id}/deactivate`) retires the `volunteer` role (`retired_roles["volunteer"]` records the day; the role, the person's other roles and the `anonymised` marker are untouched; help periods only cover the days around one festival, so they do not decide who is still a volunteer) and closes any still-open help period today (or on its first day if it has not started), keeping the person, their help periods, registrations and check-ins; a repeat call changes nothing and writes no second audit entry, so it converges. Ending a membership (`POST /api/members/{id}/deactivate`) likewise retires only the `member` role. Retiring closes the role's current stretch in `role_history`, reactivating opens a new one starting today (so a reactivation followed by a repeat opens no second stretch), and `member_since` on the member `POST`/`PUT` sets the start of the current stretch to an absolute day, so repeating that write is idempotent as well. `POST /api/volunteers/{id}/reactivate` and `POST /api/members/{id}/reactivate` remove that retirement (closed help periods are not reopened); they are convergent too: a repeat is a no-op with no audit entry, while an unknown person or one without the role is a not-found. Erasing a person and their registrations is `DELETE /api/people/{id}` alone. Merge reconciles registrations and organizations from the server. Cache callbacks and request ordering do not add retry safety or prevent another administrator's lost update. Tested in `tests/features/admin/people/usePeopleMutations.test.tsx`, `tests/features/admin/shell/useAdminPeopleActions.test.tsx` and `tests/features/admin/people/PeopleScreens.test.tsx`. |
| Admin venue, room, table type, layout and area writes through the venue-group collections (#1183): create (`POST /api/venues`, `/api/rooms`, `/api/table-types`, `/api/layouts`, `/api/layouts/{id}/copy`, `/api/areas`), update (`PUT /api/venues/{id}`, `/api/rooms/{id}`, `/api/table-types/{id}`, `/api/areas/{id}` for the organization assignment) and delete (`DELETE` on the same resources and `/api/layouts/{id}`), plus the optimistic area canvas edits (`PUT /api/areas/{id}` for position, rotation, size and label) | Admin browser | **No client-side retry; decisions unchanged.** Every mutation keeps `retry: false`; moving the write behind a collection adds no retry. Creates stay **not retry safe** (server-generated id): the row is written into the collection only after the response arrives, so an ambiguous create is never shown as success. Venue, room, table type and area-assignment updates stay **not retry safe** (no version precondition) and are applied as a direct write of the server's row after the response, never optimistically. Deletes stay **natural resource key, convergent state only**; the local cascade (venue to rooms, layouts, areas and tables; layout to areas and tables) mirrors what the server did and is followed by an explicit refetch. The area canvas edits go through the areas collection's `onUpdate` handler: one `PUT` per changed area, an explicit `refetch()` on success, and a refetch before the optimistic change is rolled back after a failure, so the operator sees the server's state instead of replaying a stale write (a repeat carrying the same absolute values converges, but could overwrite a concurrent edit). A table-type capacity change refetches the tables collection because a table's capacity comes from its type. Every write captures the session fence before its request and checks it before the local write and the follow-up refetch, so a response that arrives after sign-out is dropped. Tested in `tests/features/admin/venue/adminVenueCollections.test.ts` and `tests/features/admin/shell/useAdminVenueCollections.test.tsx`. |
| Admin organization writes through the organizations collection (#1184): create (`POST /api/organizations`), update (`PUT /api/organizations/{id}`), archive and restore (`POST /api/organizations/{id}/archive` and `/restore`, including each item of a bulk archive) and delete (`DELETE /api/organizations/{id}`), made from the admin organisations list (`useOrganizationActions`), and the contact repoint that follows a people merge (`POST /api/people/{id}/merge/{id}`, already **not retry safe**) | Admin browser | **No client-side retry; decisions unchanged.** Every mutation keeps `retry: false`; moving the dashboard's copy behind a collection adds no retry. Creates stay **not retry safe** (server-generated id): the row is written into the collection only after the response arrives, so an ambiguous create is never shown as success. Updates stay **not retry safe** (no version precondition); archives and restores are **convergent** (see the archive and restore row below), and all are applied as a direct write of the server's row, never optimistically; a bulk archive sends one `POST` per organization and writes only the ones that succeeded. Deletes stay **natural resource key, convergent state only**; the local delete only touches a row the collection still holds. After a people merge the duplicate's organization contacts are repointed locally to mirror what the server did and the organizations are refetched, also when the merge request fails (it may have committed), so the operator sees the server's state. Every write captures the organizations session fence before its request and checks it before the local write and the refetch, so a response that arrives after sign-out is dropped. Tested in `tests/lib/collections/adminOrganizationsCollection.test.ts`, `tests/features/admin/shell/useAdminSignOutCache.test.tsx`, `tests/features/admin/shell/useAdminPeopleActions.test.tsx` and `tests/features/admin/organizations/OrganizationsManagement.test.tsx`. |
| Archive and restore venues, rooms, table types, organizations and stamp card types (`POST /api/venues/{id}/archive` and `/restore`, the same for `/api/rooms`, `/api/table-types`, `/api/organizations` and `/api/stamp-cards/types`; MCP `archive_*` and `restore_*`), and an order question's `archived` flag in `PUT /api/events/{id}/order-questions` (#1797) | Admin browser and MCP admin clients | **Natural resource key, convergent state.** Each call targets an existing row by id (an unknown id is a 404) and moves it to a final state, `archived_at` set or `NULL`; the row is locked while it changes. Archiving an archived row keeps its first `archived_at`, and restoring a row that is not archived changes nothing; a repeat writes no second audit entry (`<resource>_archived`, `<resource>_restored`) and returns the current row, so repeating after an ambiguous result is safe and concurrent callers converge on the last operation. Order questions are saved as part of the whole list, which stays **not retry safe for concurrent edits, convergent for a repeat**: the server keeps the first archive time of a question that stays archived, so saving the same list again returns the same rows. Clients keep `retry: false` and nothing retries automatically. Tested in `backend/tests/routers/test_archiving.py`, `backend/tests/mcp/admin/test_mcp_admin_archiving.py`, `backend/tests/test_order_questions.py`, `frontend/tests/features/admin/venue/VenueManagement.test.tsx`, `frontend/tests/features/admin/organizations/OrganizationsManagement.test.tsx`, `frontend/tests/features/admin/people/StampCards.test.tsx` and `frontend/tests/features/admin/editions/OrderQuestionsEditor.test.tsx`. |
| Publish and unpublish FAQ items, announcements and signage channels and slides (`published` in `PUT /api/faq/{id}`, `PUT /api/announcements/{id}`, the signage channel and slide writes and their create bodies; MCP `update_faq_item`, `update_announcement`, `update_signage_channel`, `update_signage_slide` and the matching `create_*` tools), and making an edition current (`is_current` in `POST`/`PUT /api/editions`; MCP `create_edition`/`update_edition`) (#1798) | Admin browser and MCP admin clients | **Convergent state, safe to repeat; not safe for concurrent edits of the same row.** `published` and `is_current` are absolute values on a row named by id, so repeating a request after an ambiguous result reaches the same state. Publishing an announcement that is already published keeps its first `published_at` and writes no second `announcement_published` audit entry; unpublishing keeps `published_at` as the record of the last publication. Making an edition current ends the current edition of the same type in the same transaction (audited as `edition_deactivated` with the reason `superseded_by_activation`), and two simultaneous requests for one type end in a 409 from the `uq_editions_current_type` index, so a retry after a conflict reads the edition first. The field was named `active` before migration 023; the old name is refused (422), so a stale client fails loudly instead of silently ignoring the change. Clients keep `retry: false` and nothing retries automatically. Tested in `backend/tests/routers/test_publication_vocabulary.py`, `backend/tests/routers/test_announcements.py`, `backend/tests/routers/test_editions.py` and `frontend/tests/features/admin/content/FaqManagement.test.tsx`. |
| Add, edit, publish, unpublish and delete a press mention, and set or clear its image (`POST /api/news`, `PUT`/`DELETE /api/news/{id}`, `POST`/`DELETE /api/news/{id}/image`; MCP `create_|update_|delete_news_item`; #1805) | Admin browser and MCP admin clients | **Create and image upload are not retry safe; the rest converge.** `POST /api/news` (and `create_news_item`) has a server-generated id and no idempotency key, so a repeat after an ambiguous result adds a second mention (an unpublished draft unless `published` is sent); the dashboard reads the list again before a deliberate second create and the mentions are told apart by their title and date. `PUT /api/news/{id}` (and `update_news_item`) names the row, every field is an absolute value (`published` included) and an omitted field is left alone, so repeating it reaches the same state; two admins editing one mention last-write-win per field (the row is locked for the write, there is no version precondition). `DELETE /api/news/{id}` converges on the mention being gone (a repeat is a 404) and removes its image file after the commit. `POST /api/news/{id}/image` publishes a file with a fresh name (`<uuid>-<sha256>.jpg`) and deletes the previous one after the commit, so a repeat leaves exactly one live file (concurrent uploads serialise on the item row and advisory lock 1805) but creates another URL and audit entry; `DELETE /api/news/{id}/image` converges on no image and a repeat changes and audits nothing. Files are written before the commit and removed again on rollback; crash leftovers are removed by `python -m app.services.news_images` (`docs/news-items.md`). The address must be `http(s)` (422 otherwise) and the Dutch title, outlet, date and address cannot be cleared. Each call writes a `news_item_created|updated|deleted|image_updated` audit entry. The dashboard saves a new mention and then uploads its image as a second request: when the upload fails the mention stays saved and the dialog keeps editing it, so saving again updates it instead of adding another. The dashboard and MCP keep `retry: false`/no retry and nothing retries automatically. Tested in `backend/tests/routers/test_news.py`, `backend/tests/routers/test_news_images.py`, `backend/tests/mcp/admin/test_mcp_admin_news.py` and `frontend/tests/features/admin/content/NewsManagement.test.tsx`. |
| Add, edit, publish, unpublish, reorder and delete a press kit download, and upload or replace its file (`POST /api/press-kit`, `PUT`/`DELETE /api/press-kit/{id}`, `POST /api/press-kit/reorder`, `POST /api/press-kit/{id}/file`; MCP `create_|update_|delete_|reorder_press_kit_item(s)`; #1806) | Admin browser and MCP admin clients | **Create and file upload are not retry safe; the rest converge.** `POST /api/press-kit` (and `create_press_kit_item`) has a server-generated id and no idempotency key, so a repeat after an ambiguous result adds a second draft (always unpublished, without a file, appended at the end); the dashboard reads the list again before a deliberate second create and items are told apart by title. `PUT /api/press-kit/{id}` names the row, every field is an absolute value (`published` included) and an omitted field is left alone, so repeating it reaches the same state; publishing needs a file (`400 press_kit_file_required`) and two admins editing one item last-write-win per field (the row is locked for the write, there is no version precondition). `DELETE /api/press-kit/{id}` converges on the item being gone (a repeat is a 404) and removes its file after the commit. `POST /api/press-kit/reorder` carries the complete list and is an absolute assignment, so repeating it converges; a list that is stale (an item added or deleted meanwhile) is refused with `409 press_kit_order_stale` and changes nothing, and the dashboard reloads before the admin tries again. `POST /api/press-kit/{id}/file` stores a file with a fresh name (`<uuid>-<sha256>.<ext>`) and deletes the previous one after the commit, so a repeat leaves exactly one live file (concurrent uploads serialise on the item row and advisory lock 1806) but writes another audit entry; there is no endpoint that removes a file without deleting the item. Files are written before the commit and removed again on rollback; crash leftovers are removed by `python -m app.services.press_kit_files` (`docs/press-kit.md`). The type, size and content checks run before the lock and the transaction, so a refused upload (400/413/415) changes nothing. The public `GET /api/press-kit/{id}/download` and `/published` are reads: safe to repeat, revalidated on every request (`ETag`, `Cache-Control: no-cache`) and a 404 as soon as the item is unpublished. Each call writes a `press_kit_item_created|updated|deleted|file_updated` or `press_kit_items_reordered` audit entry. The dashboard saves a new item and then uploads its file as a second request: when the upload fails the item stays saved and the dialog keeps editing it, so saving again updates it instead of adding another; reordering sends the complete order in one request. The dashboard and MCP keep `retry: false`/no retry and nothing retries automatically. Tested in `backend/tests/routers/test_press_kit.py`, `backend/tests/routers/test_press_kit_files.py`, `backend/tests/mcp/admin/test_mcp_admin_press_kit.py` and `frontend/tests/features/admin/content/PressKitManagement.test.tsx`. |
| Add, edit, publish, unpublish and delete a photo album, upload, edit, reorder and delete its photos (`POST /api/photo-albums`, `PUT`/`DELETE /api/photo-albums/{id}`, `POST /api/photo-albums/{id}/photos`, `PUT`/`DELETE /api/photo-albums/{id}/photos/{photo_id}`, `POST /api/photo-albums/{id}/photos/reorder`; MCP `create_|update_|delete_photo_album`, `update_|delete_album_photo`, `reorder_album_photos`; #1807) | Admin browser and MCP admin clients | **Creating an album is not retry safe; every photo upload is retry safe per file; the rest converge.** `POST /api/photo-albums` (and `create_photo_album`) has a server-generated id and no idempotency key, so a repeat after an ambiguous result adds a second draft (always unpublished, without photos); the dashboard reads the list again before a deliberate second create and albums are told apart by title and edition. **`POST /api/photo-albums/{id}/photos` is a natural-key upsert on the content of the file:** the album's photos are unique on `(album_id, source_sha256)`, the SHA-256 of the uploaded bytes, so uploading the same bytes to the same album again returns the **existing photo with `200` instead of `201`**, writes no file, changes nothing and writes no audit entry, whatever the outcome of the first attempt was (a request whose response was lost, a browser tab that retried, the same file chosen twice). Concurrent repeats serialise on advisory lock 1807 and the album row, so exactly one photo and one set of files results (tested on PostgreSQL with three concurrent uploads). One request carries one file, so a multi-file upload has a result per file: the dashboard sends two requests at a time, lists each file as uploaded, already in the album or failed with the translated reason, and offers "Try again" for a failed file on its own; nothing retries automatically, and a file over the per-photo limit is not even sent. A refused upload (400/413/415) is decided before the lock and the transaction and changes nothing, and an upload over the edition's budget is refused with `413 photo_edition_budget_exceeded` before any file is written. A photo that was deleted and uploaded again is a new photo. `PUT /api/photo-albums/{id}` and `.../photos/{photo_id}` name the row, every field is an absolute value (`published` included) and an omitted field is left alone, so repeating them reaches the same state; publishing needs a photo (`400 photo_album_empty`) and two admins editing one record last-write-win per field (the album is locked for the write, there is no version precondition). `POST .../photos/reorder` carries the complete list and is an absolute assignment, so repeating it converges; a stale list (a photo added or deleted meanwhile) is `409 photo_order_stale` and changes nothing. `DELETE` of an album or a photo converges on it being gone (a repeat is a 404) and removes its files after the commit. Files are written before the commit and removed again on rollback; crash leftovers are removed by `python -m app.services.album_photo_files` (`docs/photo-albums.md`). The public reads (`/published`, `/api/album-photos/...`) are safe to repeat and revalidated with the content hash (`ETag`). Each call writes a `photo_album_created|updated|deleted`, `album_photo_added|updated|deleted` or `album_photos_reordered` audit entry. The dashboard and MCP keep `retry: false`/no retry. Tested in `backend/tests/routers/test_photo_albums.py`, `backend/tests/routers/test_photo_album_files.py`, `backend/tests/mcp/admin/test_mcp_admin_photo_albums.py` and `frontend/tests/features/admin/content/PhotoAlbumsManagement.test.tsx`. |
| Edit a managed text page and publish or unpublish it (`PUT /api/content-pages/{key}`, History and Practical information; #1802) | Admin browser | **Convergent state, safe to repeat; not safe for concurrent edits of the same row.** The request names the page by its stable `key` (an unknown key is a 404, and no create or delete exists, so a repeat can never add a second page). Every field is an absolute value, `published` included, so repeating the request after an ambiguous result reaches the same state and returns the page; a field left out is left alone, and an empty translation clears it. Two admins editing one page last-write-wins per field (the row is locked for the write, there is no version precondition), so the dashboard reads the page again before a deliberate second edit. Each call writes a `content_page_updated` audit entry naming the fields changed. Publishing a page whose Dutch text is empty is refused (400, `content_page_body_required`) and changes nothing. Visitors see the change within about a minute (the render cache is invalidated in the same transaction, and the public pages and endpoints carry `Cache-Control: public, max-age=60`). The dashboard keeps `retry: false` and nothing retries automatically. Tested in `backend/tests/routers/test_content_pages.py` and `frontend/tests/features/admin/content/ContentPagesManagement.test.tsx`. |
| Publish and unpublish an edition in the public archive of previous editions (`published` in `PUT /api/editions/{id}` and `POST /api/editions`; MCP `create_edition`/`update_edition`) (#1803) | Admin browser and MCP admin clients | **Convergent state, safe to repeat; not safe for concurrent edits of the same row.** `published` is an absolute value on an edition named by id (an unknown id is a 404), so repeating the request after an ambiguous result reaches the same state and returns the current edition; each call writes an `edition_updated` audit entry whose `fields_changed` includes `published`. Publishing changes nothing a visitor sees until the edition has ended and is no longer current, and unpublishing or making the edition current removes it from the archive within about a minute (server renders are invalidated in the same transaction, and the public endpoints and pages carry `Cache-Control: public, max-age=60`). Clients send only the flag, keep `retry: false` and nothing retries automatically. Tested in `backend/tests/routers/test_past_editions.py`, `backend/tests/mcp/admin/test_mcp_admin_editions.py` and `frontend/tests/features/admin/editions/EditionPublish.test.tsx`. |
| Save a layout revision (`POST /api/layouts/{id}/revisions`; MCP `save_layout_revision`) (#1021) | Admin browser and MCP automation | **Not retry safe.** Server-generated revision ID and `revision_number`, the latter computed under a row lock on the parent `Layout` (mirrors `policies_service.create_draft`'s version numbering). A retry after an ambiguous result creates a second, distinct revision rather than converging on the first — reconcile via `GET /api/layouts/{id}/revisions` before retrying. |
| Restore a layout revision (`POST /api/layouts/{id}/revisions/{revision_number}/restore`; MCP `restore_layout_revision`) (#1021) | Admin browser and MCP automation | **Not retry safe.** Restoring mutates existing tables/areas in place and deletes/recreates others under a row lock on the parent `Layout`; a blind retry after an ambiguous result would re-apply the same snapshot on top of whatever state the first (possibly successful) attempt — or an intervening edit — left behind, rather than reconciling with it. Clients must read the current layout (`GET /api/layouts/{id}?include_tables=true`) and reconcile before retrying rather than resubmit. The preceding restore-preview read (`POST .../restore/preview`) is not itself a write and is safe to repeat. |
| Outbox enqueue within registration creation | Backend transaction | **Natural resource key.** The unique `registration-confirmation:{registration_id}` key permits one confirmation job per registration, and the job is committed atomically with the registration. This does not make registration creation itself retry safe because a repeated create receives a new registration ID. |
| Outbox enqueue within a visitor booking change/cancellation request | Backend transaction | **Natural resource key.** The unique `contact-notification:{submission_id}` key permits one notification job per client-generated submission UUID, committed atomically with the stored `ContactMessage`. A replay of the same submission finds the message already inserted and does not enqueue a second job. |
| Outbox delivery attempts | Supervised worker | **At-least-once delivery.** A lease and atomic `SKIP LOCKED` claim prevent concurrent workers from owning the same live attempt, and expired claims recover after a crash. A process failure after SMTP accepts a message but before the result commits is inherently ambiguous and can cause a duplicate email; consumers must tolerate duplicates. Retries are bounded and use exponential backoff before terminal failure. |
| Web Push subscribe (`POST /api/push/subscriptions`) | Public browser | **Natural-key upsert.** `endpoint` is the browser-chosen stable key; a repeat (deliberate or ambiguous-response retry) upserts the same row rather than creating a duplicate. `consent_at` is set only on first creation and never overwritten, so a resubscribe cannot backdate consent; `locale`/`last_seen_at` do refresh on every call, which is the intended "renew my preferences" behaviour, not a retry hazard. |
| Web Push unsubscribe (`POST /api/push/subscriptions/unsubscribe`) | Public browser | **Natural-key upsert, convergent state only.** Deletes by `endpoint`; repeating after the row is already gone is a no-op that still returns 204. |
| Web Push admin test-send (`POST /api/push/test`) | Admin browser | **Not retry safe.** Each call enqueues a fresh outbox job under a unique `web-push-test:{subscription_id}:{random}` deduplication key, so a repeat — deliberate or after an ambiguous response — always sends another test notification rather than replaying the first. Acceptable here because the caller is an authenticated administrator manually triggering a one-off diagnostic, not an automated or public client; the outbox delivery attempt for that job is itself at-least-once per the entry above. |
| Volunteer identity registration (`POST /api/me/volunteer/register`) (#1006) | Authenticated OIDC volunteer browser | **Convergent, safe to blindly retry.** The very first thing this checks is whether the calling subject is already linked; if so, it returns that existing identity unconditionally, ignoring whatever the retry resubmits. So once a first attempt actually commits, a retry after an ambiguous result — same payload or not — converges on the same record rather than creating a duplicate or erroring. A first-time registration either creates a brand-new `Person` or, if one already exists with the exact same NISS *and* eID and isn't linked to anyone yet, links to it instead of duplicating it (preserving admin-imported history) — the candidate-match lookup runs under `SELECT ... FOR UPDATE`, so two subjects racing to claim the same unlinked record can't both win (CWE-367): one links, the other 409s. Both identifiers are checksum-validated (mod 97) before anything is written — that's what lets this trust the volunteer's own submitted data instead of matching against a pre-existing admin-entered record; see docs/decisions/1006-volunteer-identity-self-service.md. |
| Volunteer eID correction (`POST /api/me/volunteer/eid-correction`) (#1006) | Authenticated OIDC volunteer browser | **Convergent, safe to blindly retry.** A direct write to the caller's own already-linked `Person.eid_document_number`, checksum-validated (mod 97) first, same trust model as registration above. Writing the same value twice is a no-op the second time — no client-generated ID or dedup table needed. See the correction contract in docs/decisions/1006-volunteer-identity-self-service.md. |

The check-in lookup `POST` does not mutate application state and is outside
this write inventory.

Cancelling a registration rotates its check-in token only on the transition
into `cancelled`; repeating the same cancellation does not rotate it again.
This makes that side effect convergent, but does not change the broader `PUT`
decision above: registration updates are not advertised or automatically
retried without first reconciling the current resource.

## Bulk-create replay contract

The four bulk-create operations share the implementation in
`backend/app/services/idempotency.py`, regardless of whether they are reached
through REST or MCP:

1. The first successful `(operation scope, key)` request stores the canonical
   request hash, authenticated actor, and response in the same transaction as
   the created records.
2. The same actor, key, scope, and payload replays the stored response without
   executing the write again.
3. Changing the payload produces a conflict. Reuse by another actor also
   produces a conflict rather than disclosing the first actor's response.
4. Concurrent first uses are serialized by the database uniqueness constraint;
   the losing request receives a conflict and can retry to obtain the replay.
5. A key is guaranteed to replay for **72 hours from the first successful
   request**. At or after expiry it is treated as a new request and may execute
   again. Production cleanup deletes expired rows daily under
   `tjorim/apps#177`; the application does not run a local cleanup scheduler.

Callers should generate high-entropy values, retain them only for the retry
window, and reuse a value only for byte-equivalent intent. Tests for a replayed
write must cover identical replay, payload mismatch, actor isolation, the
concurrent-first-use conflict, and both sides of the 72-hour boundary.

## Preferred communication language

Public registration creation writes the explicitly selected communication language when it creates a new person. It preserves an existing person's preference unless the authenticated user already owns a registration for that person. Registration creation remains non-retryable: a client retry could create a duplicate registration, and the UI does not retry it automatically. An authorized owner's preference update is last-write-wins and transactionally committed with that registration.

`PUT /api/me/communication-preference` assigns one validated scalar value to every person attached to the authenticated user's registrations. Repeating the same request has the same resulting state, so the operation is idempotent and safe for a deliberate user retry. A repeated request that finds the value already applied creates no duplicate audit entry. The UI does not retry it automatically and reports success only after the response succeeds.

# Data retention scheduled jobs (#934)

`audit_entries.actor` is blanked to `""` 30 days after `timestamp` for rows written with `auth_source="token"` (a client IP recorded on a token-gated action such as guest check-in, which has no OIDC subject to record instead — see `write_audit_entry`'s `auth_source` parameter). This runs as a VPS-scheduled SQL job (`champagnefestival-redact-audit-entry-ips.sql`, `tjorim/apps#192`) on a daily systemd timer, not as in-process application code; nothing external retries it in the sense the rest of this inventory covers. The job's own `actor <> ''` guard makes a repeat run a no-op. It blanks every `auth_source="token"` row unconditionally rather than additionally pattern-matching for IP-shaped values — that `auth_source` is set only by this codebase's own writers, always paired with `get_client_ip`'s output (see `AuditEntry.actor`'s docstring), so there is no other value it could hold that would need protecting against, and blanking `get_client_ip`'s own "unknown" fallback is harmless since it was never personal data either. The two other sweeps this decision considered — `idempotency_keys` and `reservation_access_tokens` cleanup — already existed as the same kind of VPS-scheduled job before this work (`tjorim/apps#177`); see the idempotency contract above for the former. `reservation_access_tokens` itself was dropped in #1044 (migration `001`, squashed there along with every other still-unreleased migration — see that migration file's docstring), so its cleanup job in the infra stack is now a no-op against a missing table and should be retired there.

Person anonymisation (`POST /api/people/{id}/anonymise`, see the inventory table above) is the one write in this decision that *is* a normal client-facing operation, admin-triggered rather than swept automatically.

# Central composer writes (#942)

Composed-message create/update (`POST`/`PUT /api/composer[/{id}]`) are **not
retry-safe**, the same category as announcement create/update above — no
idempotency key, admin client does not auto-retry. The composer form disables
submission and ignores submit events while saving; this prevents overlapping
browser submissions, but does not make creates idempotent. Create and merged
updates validate complete locale pairs and push payload size before persisting.

Update takes the same row lock as scheduling before it checks the `draft` state, so an
edit cannot commit over a message that was just scheduled; it is then refused with `409`.
This changes no retry behaviour.

Scheduling revalidates content before changing state or enqueueing a job.
The admin UI displays scheduling failures and does not automatically retry.

The schedule request also carries `expected_updated_at` (#1432), the `updated_at`
of the saved message the administrator reviewed in the send confirmation. Under
the same row lock, a draft saved since then is refused with `409
composed_message_changed` before any state change or enqueue, so the reviewed
text is what goes out. The field is optional (the MCP schedule tool requires `expected_revision` instead),
adds no new write, and does not change the retry strategy: the check is a
read-only precondition, and a refused request leaves the draft untouched.

Schedule/send (`POST /api/composer/{id}/schedule`) is **natural resource key,
convergent state only**. The message's `draft -> scheduled` transition and the
outbox enqueue happen in one transaction under the message row's own lock: a
retried *ambiguous* request either finds the transition already applied (state
is no longer `draft`, cleanly 409s) or, if the first attempt never committed,
applies it exactly once. A *deliberate* second call after a confirmed success
is rejected outright — this is not blind-retry-safe in the idempotency-key
sense, but an ambiguous network result never needs anything beyond reloading
the message before deciding whether to schedule again. The actual send
(`app.services.composer_delivery.deliver_composer_message_dispatch`, run by the outbox
worker) is itself convergent: it checks `state == "scheduled"` before doing
anything and no-ops if the message is already `sent`, so duplicate worker
execution (a recovered expired lease, #947's own retry) cannot create a second
announcement or double-enqueue the push jobs — each per-subscriber push job's
`deduplication_key` (`composer-push:{message_id}:{subscription_id}`) is a
second backstop against the same race.

Per-subscriber push delivery (`app.services.composer_delivery.deliver_composer_push`)
follows #941's admin test-send precedent exactly: at-least-once via the
outbox's lease/backoff, retiring the subscription on a 404/410 response
instead of retrying it.

# Announcement writes (#945)

Announcement create, update/publish/unpublish, reorder, and delete operations are
**not automatically retry-safe**. They commit their audit record atomically with
the state change, but do not accept an idempotency key. The admin client therefore
sets mutation retries to `false`; after an ambiguous response, an administrator
must reload the list before deciding whether to repeat the action. Reorder accepts
the complete ordered ID set and applies it in one locked transaction, so it cannot
leave a partial order. Create serializes its internal display-position allocation
with a transaction-scoped advisory lock; this prevents concurrent valid creates
from colliding, but does not make a client retry idempotent.


# Product inventory and package changes (#802)

Product creation/deletion and registration creation remain **not automatically
retry-safe**: no idempotency key is added. Reload after an ambiguous response.
Product and registration updates use absolute values, but may produce fresh audit
entries and notifications when repeated; clients must not automatically retry.

All product inventory edits and registration create/update/delete operations take
the event row lock before registration locks. Reservations are derived from
non-cancelled order quantities (including free items), so repeating an absolute
quantity/status update cannot increment a separate reservation counter. Existing
shortages may shrink; new reservations cannot worsen them. The concurrent last-unit
booking integration test verifies that only one booking succeeds.

`POST /api/products/{id}/preview` is read-only and rolls back its transaction.
Updates affecting existing package contents/prices or introducing a stock shortage
require its fingerprint, covering product configuration and booking/payment state.
A changed booking or configuration rejects a stale preview with 409. Shortages
also require explicit acknowledgement. The product, affected snapshots/totals,
audit records and notifications commit together. The fingerprint is a freshness
check, not an idempotency key; after an uncertain save, reload and preview again.
Tests cover a preview leaving stock unchanged and a competing booking invalidating
its fingerprint.

Migration `014` stores booked quantities and delivery progress in child rows.
Order edits and product updates commit these rows with the booking, totals, audit
records and notifications. A volunteer delivery update locks the same booking
row before reading and changing its lines. An identical delivery update is a
no-op when the values are still current. Clients still must reconcile before
retrying after an ambiguous result because a newer delivery update could be
overwritten.

Registration notes are replaced as one value. Legacy `accessibility_note` request
input merges into notes for older callers; the response contains only notes.
`amount_paid`/`payment_status` are derived from the payment ledger (#1019, see
below) rather than settable directly; order reductions preserve the booking's
net paid total and expose overpayment as `refund_due` for a manual refund
transaction. Tests cover recorded payment preservation and booked-price
quantity changes.

Visitor booking change/cancellation requests use a client-generated submission
UUID. Replaying the same `POST /api/me/registrations/{id}/request` returns success
without creating another inbox item or audit entry. Organiser notification is
enqueued through the durable outbox exactly once, atomically with the stored
message (see the outbox enqueue inventory entry above); a replay does not enqueue
a second delivery job, and a transient delivery failure is retried by the outbox
worker's at-least-once, exponential-backoff delivery rather than being silently
dropped or left dependent on the client retrying the request. A request never
changes booking status, quantities, allocations or payment state.


# Product availability and visibility (#1020)

Replacing `Product.active` with `purchasable` (a single boolean covering both
standalone order availability and visitor visibility — a
`purchasable=False`, "hidden", product can still be an inclusion target of
another product, but is never orderable directly and never named to a
visitor, standalone or bundled) adds no new write endpoint: it is one more
field on the same `POST /api/products`, `PUT /api/products/{id}`, and
`POST /api/products/{id}/preview` writes the #802 section above already
covers, plus the equivalent MCP tools (`create_product`/`update_product`/
`delete_product`, following the same no-retry-key convention as the other
admin MCP CRUD tools). The retry-safety decision is unchanged: **not
automatically retry-safe** — reload after an ambiguous response rather than
resubmitting a create or update.

A `purchasable` change is now treated as a contents change for the existing
preview flow: `change_product` compares `purchasable` before/after alongside
`inclusions`, so a change that
would show or hide this product's line in another package's visitor-facing
summary for an *existing* booking requires the same fresh-preview-fingerprint
round trip as an inclusion or price edit — `update_existing_contents` must be
set and the save must carry the `preview_token` from a preview computed after
the change, or the save 409s as stale. This is the same freshness check
described above, not a new idempotency mechanism: after an uncertain save,
reload and preview again rather than resubmitting the prior request.

Enforcement of the resulting `purchasable` value (only a purchasable product
is newly orderable standalone; a required product must be purchasable, a
constraint enforced at the schema, service, and database-check-constraint
layers) happens inside the same locked, transactional write as before — a
repeated identical request either commits once or is rejected consistently,
but is still not advertised as safe to retry automatically. There is no
longer a "disabled" state that blocks new bundling — a hidden product can
always be newly bundled into a package.


# Event plans and physical allocations (#802, second increment)

Layout create/copy now require an event and room; `(room_id, event_id)` is unique.
These writes still have no automatic retry: after an ambiguous response, reload
plans to find the result. Copy creates fresh table/area identities and never copies
allocations. Bulk layout creation retains its tested idempotency-key replay.
Event and room locks serialize plan creation against deletion/venue changes.
Room venue changes are rejected while plans exist; event venue changes must keep
all its rooms compatible. These absolute updates retain the no-automatic-retry
policy because audit entries and notifications may be repeated.

Registration `allocations` replaces the complete allocation list. REST and MCP
share the same service, lock the event, then the booking, then sorted table rows,
and commit allocations, quantities, stock effects, audit and notifications in one
transaction. Allocation replacement does not itself reserve or release product
stock. Cancellation clears allocations; reducing booked quantities must include
any necessary allocation adjustment. Table move/delete takes a table lock and
rejects allocated tables. Package changes cannot invalidate existing allocations.

No automatic retry is enabled for these writes. Repeating an allocation list
cannot add duplicate allocation rows, but may repeat audit/live effects. After an
ambiguous save, reload the booking and reconcile. The explicit capacity override
is a new confirmed request following a rejected save, not a blind retry, and
cannot override exclusivity. Tests cover split occupancy, exclusive claims,
partial assignment with unchanged stock, cancellation, copy isolation, atomic
rejection and concurrent claims on the last available seats.

The combined admin booking editor submits guest count, status, purchased
quantities, notes and the complete allocation list in the same absolute update.
It has no automatic retry. A table-quantity reduction cannot be submitted while
more tables remain allocated than purchased; the administrator chooses the
released allocation first. The backend validates and commits the quantity,
derived stock reservation, and allocation replacement in one transaction. After
an ambiguous response, reload the booking before editing or submitting again.
Recording a payment or refund is a separate, ledger-append write (#1019, see
the inventory entry above) rather than part of this absolute update — see the
next section.

# Payment ledger (#1019)

`POST /api/registrations/{id}/transactions` (mirrored by the MCP tool
`create_payment_transaction`) appends one immutable `PaymentTransaction` row —
a payment or refund — against a booking. There is no `kind` field: a
positive amount is a payment, a negative one is a refund, and that sign is
the only distinction stored. A refund never rewrites a prior entry; it's a
new row, optionally linked via `reversed_transaction_id` to the entry it
reverses. A reversal must be a negative amount against a positive payment on
the same booking, and the refunds linked to one payment can never total more
than it (`payment_reversal_amount_invalid`); this is checked under the booking
lock, so it does not change the retry strategy. A PostgreSQL trigger (`payment_transactions_append_only`,
`app.db.payment_ledger`) rejects UPDATE/DELETE against the table
unconditionally — the append-only contract holds even against a bug, a
future migration, or a direct psql session, not just against
`payments_service`'s own code path. The one bypass is `SET LOCAL
champagnefestival.allow_ledger_mutation = 'on'`, scoped to one transaction,
for administrative full-table resets (the test suite's between-test
cleanup) rather than a second database role. Every append recomputes
and stores `Registration.amount_paid`/`payment_status` from the ledger's sum
(`app.services.payments_service.sync_registration_payment_fields`), which also
runs whenever `amount_due` changes, so those two columns — and everything that
reads them (CSV exports, edition/person totals, the `RegistrationOut` schema)
— stay in sync with the ledger without every reader needing to join it
directly. `GET /api/registrations/{id}/transactions` returns the full
chronological ledger; every reported total (booking, edition, or person) is
traceable back to these rows.

Deleting a booking with recorded ledger entries is rejected (409):
`payment_transactions.registration_id` is `ON DELETE RESTRICT`, so a booking's
payment history cannot be silently lost by deleting the booking.

`payment_transactions` is created directly in migration 001 (no production
data predates it, so there was nothing to backfill from a prior mutable
`amount_paid` total — every booking's ledger simply starts empty).

### Admin form draft preservation (2026-09-30)

Event form hydration and application-settings refreshes preserve unsaved drafts.
The settings save still sends one explicit `PUT /api/settings` with `retry: false`;
its success handler only updates the local pristine baseline when the user has
not entered newer edits during the request. No automatic retry, write queue,
version precondition or server retry-safety guarantee is added. Ambiguous write
outcomes still require reading and reconciling as documented for updates above.

### Registration live-event collection patching (2026-10-05)

`patchAdminRegistrationLiveEvent` applies a live event to the in-memory TanStack DB
registrations collections through `writeUpsert`/`writeDelete` and now awaits the
applied-receipt promises those direct writes return (`resetAdminRegistrationsCollection`
awaits its `writeBatch` too). This is a local cache write, not a server write: no
request is sent, so there is nothing to retry-protect. Upserting the fetched row or
deleting a key by ID converges on the same state when repeated. A failed write
rejects the returned promise, and `LiveUpdatesProvider` responds by invalidating the
registrations query so the collection refetches from the server. No retry, queue or
server contract is added.

## Shared AdminDataTable action adapters (#1180)

The shared table introduces no API writes. Confirmed row-action adapters and
select-all-matching callbacks are invoked once per explicit activation, with no
automatic retry. A failed confirmation stays open and an explicit second attempt
is possible; adapters must reconcile ambiguous failures before permitting a repeat
unless the underlying write has a documented implemented retry strategy. Export
adapters read the full server-filtered set rather than writing displayed rows.

## Edition-scoped registration reads (#1182, 2026-10-07)

Registration and person writes retain the strategies above: registration PUTs
and person edits are not automatically retried, and payment transactions retain
the client-generated idempotency key. Cache reconciliation now invalidates the
registrations prefix (active-edition collection, server pages, historical event
occupancy and check-in stats) and edition statistics. Creating a registration
only inserts into the matching active-edition cache. Recording payment or
assigning a table to a historical booking first reads that registration by id;
this read does not change the write's retry safety or advertise a retry.

### Organization descriptions (#1191)

The existing admin REST and MCP create/update operations now accept description
texts (Dutch required). Retry decisions are unchanged: creates are **not
retry safe** (server-generated IDs), and updates are **not retry safe** (no version
precondition; replay may overwrite a newer edit). No automatic retry is added.
Updates validate the merged description before changing any organization fields or
writing an audit entry; an invalid description (a translation without Dutch text) makes no change.
Clearing uses explicit nulls in REST, or empty strings for all populated texts and
the Dutch text in MCP. Tests cover partial updates, invalid transitions,
and explicit clearing through both adapters.

## Shared emailed account login (#1192)

Organization contacts reuse the existing visitor request, redemption and sign-out
writes documented above, including their implemented retry decisions. A
single `/me?token=…` link establishes the email session; eligible bookings are
claimed as before and current contact records determine organization access.
No separate manager authentication writes or credentials remain; proposal writes
use that shared identity and are documented under #1193 below.

`MyAccountPage` owns the shared sign-out action; the bookings section has no
standalone sign-out implementation or alternate session controls. The button
performs one request per click with retries disabled.
Only a successful 204 clears both booking and organization views. A failed or
ambiguous response retains those views and reports an error; the caller can
reconcile with session status. Repeating sign-out is convergent and safe.
A session generation fences late responses from the revoked session. This is
covered by `MyAccountSession.test.tsx`; backend shared-session revocation is
covered by `test_my_organizations.py` and existing visitor tests.

### Account linking and unified sign-out (#1209)

Linking is a convergent side effect of resolving a bearer token with an
explicitly verified email, not a client-advertised write: repeating it finds
the accounts already joined and changes nothing, so it is safe to repeat and
is never retried specially. Concurrent logins serialize on the user rows and
recover from unique-constraint races. Each change writes an `account_linked`
audit row exactly once because the second attempt finds nothing to do.

`AuthContext.logout` sends `POST /api/visitor-sessions/sign-out` (convergent,
see above) once, without retries, before leaving for the IdP. A failed response
aborts the IdP redirect and retains the cached views; the user may press the
button again. Tests: `test_account_unification.py`, `adminCacheAuth.test.tsx`.

`GET /api/me/organizations` accepts the shared cookie or an OIDC bearer token
with an explicitly verified email. Cookie reads refresh the same sliding
idle deadline within the fixed hard cap. The OIDC path uses the existing
user-provisioning dependency (unique-subject, convergent creation) and never
links accounts or moves bookings. It introduces no business write or new
credential. Both-method canonical account linking remains in #1209.

## Organization proposals and review (#1193)

- `POST /api/me/organizations/{id}/changes`: **Client-generated resource ID with
  stored replay**. Required UUID `submission_id` identifies an immutable submitted
  payload and actor. Under the organization lock, replaying the same ID/payload/actor
  returns its current recorded outcome, even after replacement or review; a
  different payload/actor/organization returns 409. Audit and notification enqueue
  happen only on first creation and commit atomically. The browser retains the ID
  while retrying unchanged form data; changing the data creates a fresh proposal.
  Automatic mutation retries are disabled. After leaving/reloading the form,
  reconcile the manager history before submitting again.
- `POST /api/organizations/changes/{id}/decision` and MCP
  `decide_organization_change`: **Terminal-state replay** under the organization lock.
  The same accept/reject returns the persisted result without a second live
  update, email or audit. A repeated rejection keeps the original reason.
  The browser sends reason text only for rejection; acceptance sends `null`.
  An opposite decision, replaced ID or fully superseded ID fails with 409/error.
  A partially superseded proposal applies only the fields still pending.
- Direct admin organization updates remain **not retry safe**, with no version
  precondition: they may overwrite a newer live edit or supersede a newer manager
  proposal. Existing browsers/MCP callers must read and reconcile after ambiguity.
  Supersession and the live edit are atomic; no automatic retry is introduced.
- Outbox delivery uses the existing leases/backoff. One submission enqueues one
  job; SMTP itself cannot promise exactly-once delivery after an ambiguous result.

Tests cover recorded submission replay, one notification job, repeated decisions,
replacement, partial/full supersession and concurrent opposite decisions.

### Organization logo uploads and review (#1194)

`POST /api/me/organizations/{id}/logo` deliberately replaces the one pending
proposal with a new proposal ID on every successful upload, retaining its other
pending fields. Repeating an upload converges to one pending logo and removes
the previous private file, but creates another history/audit entry. No automatic
retry: after an ambiguous outcome refresh the proposal history before uploading
again. A text-only replacement also deletes the replaced private logo.

`POST /api/organizations/{id}/logo` publishes immediately under the same validation
and storage rules. A repeat leaves one live logo and retires the previous
managed file, but creates a fresh URL/audit event. No automatic retry; refresh
the organization after an ambiguous outcome. Direct REST/MCP image edits and
organization deletion now clean up managed files and pending logos after commit.

The existing decision API/MCP retains its proposal-ID replay contract: repeating
accept/reject returns the recorded outcome without another copy, audit or
cleanup. Opposite/obsolete decisions return conflict. Files are created before
commit, obsolete files deleted afterward, and new files removed on rollback.
Crash leftovers/deletion failures are removed by the lock-protected
[reconciliation command](organization-logo-upload.md). There is no distributed
filesystem/database atomic commit; reconciliation is the recovery strategy.

Upload decoding occurs before the shared storage lock. Managers undergo an
unlocked ownership preflight and a fresh ownership check under the lock before
any file/proposal is created. Revocation during decoding therefore rejects the
write without creating files; the retry and audit contracts remain unchanged.

### Organization description draft translation (#1195)

`POST /api/organizations/translation` and
`POST /api/me/organizations/{id}/translation` persist no description, proposal,
notification or audit record. Repeating a request is content-safe, consumes the
identity rate limit and service CPU, and may return a different draft. The client
never automatically retries; the user can explicitly request another draft.
A process-wide single-flight limit rejects bursts instead of queuing them. Saving
or submitting the resulting text retains the existing organization write contracts.
The backend uses a five-second connection timeout and 90-second total deadline.
Redirects, ambient proxies and automatic retries are disabled. An unavailable
configured credential file or an engine authentication failure becomes a sanitized
failure; it never triggers an anonymous retry. The key is sent only in the native
JSON body to the configured private engine.
See [API, configuration and limits](organization-description-translation.md).

### Event translations and categories (#1222)

Event category writes (`POST`/`PUT`/`DELETE /api/event-categories`, MCP
`create_|update_|delete_event_category`) are admin-only and have no client-side
retry (`retry: false`). A create is a **natural-key insert**: the key is chosen by the
caller, so a repeat returns a 409 for the existing key and changes nothing. An update
merges the requested labels into the stored ones, so repeating the same values
converges; it is not guarded by a version precondition, so a concurrent edit by another
administrator can be overwritten. A delete converges on the category being gone (a
repeat returns 404) and is refused with a 409 while events use it.

Publishing or unpublishing an event (`published` in `PUT /api/events/{id}` and
`POST /api/events`; MCP `update_event`/`create_event`; #1816) is a **convergent absolute
value on a row named by id**: repeating the request after an ambiguous result reaches the
same state and returns the event, an unknown id is a 404, and each call writes an
`event_updated` audit entry whose changed fields include `published`. Unpublishing keeps
the registrations. It is not safe for concurrent edits of the same event. The dashboard
sends only the flag and keeps `retry: false`; nothing retries automatically. The field was
named `active` before migration `026`; the old name is refused (422). Tested in
`backend/tests/routers/test_event_publication.py` and
`frontend/tests/features/admin/editions/EventPublish.test.tsx`.

Other event writes keep their current decisions: `POST /api/events` (and MCP
`create_event`) is **not retry safe** (server-generated identity) and non-optimistic;
`PUT /api/events/{id}` (and `update_event`) is **not retry safe** (no version
precondition); deletes keep their current behaviour. The new per-language title and
description fields and the fixed category do not change that. An update replays
harmlessly only when it sends the same values, because it merges requested fields into
the stored text and validates the result; a repeated clear (`""`) converges. The admin
form has `retry: false` for events. `POST /api/events/translation` persists nothing,
consumes the identity rate limit in its own bucket, and is never retried
automatically; see [API, configuration and limits](organization-description-translation.md#event-drafts-1222).

### Edition artwork (#1224)

`POST /api/editions/{id}/artwork/{slot}` publishes a new file with a fresh
content-addressed URL and deletes the slot's previous file after commit, so it is
**not retry safe**: a repeat after an ambiguous outcome converges on one live file
(the last writer wins, and concurrent uploads serialise on the edition row and the
artwork advisory lock, leaving exactly one file) but creates another URL and audit
entry. The browser sends it with `retry: false`; after an ambiguous result reload the
edition, which shows the live URL, before uploading again. `DELETE
/api/editions/{id}/artwork/{slot}` **converges**: the slot ends empty and a repeat
returns the unchanged edition with no audit entry or file change. Files are written
before the commit and removed on rollback; leftovers from a crash are removed by
`python -m app.services.edition_artwork` ([details](edition-artwork.md)). There is no
optimistic version check, so a concurrent upload by another admin silently replaces
the other's image.

### Translated content and product categories (#1222)

FAQ items, announcements, composed messages, policies and products keep
the write contracts documented for them above; the per-language text fields
(required Dutch plus optional `_fr`/`_en`) change **what** is sent, not how a repeat
behaves. Every update validates the merged stored/requested text and treats an empty
string as "clear this translation", so a repeated update with the same values
converges. Creates keep their server-generated identities and stay **not retry safe**;
policy and composed-message sends keep their natural-key/outbox protections. No client
adds an automatic retry for any of them (`retry: false`).

Product category writes (`POST`/`PUT`/`DELETE /api/product-categories`, MCP
`create_|update_|delete_product_category`) follow the event category decisions above:
admin-only, no client-side retry, a **natural-key insert** (a repeated create 409s), a
label merge that converges for the same values but is not version-guarded, and a
delete that converges on the category being gone (404 on repeat). A delete is also
refused with a 409 while products use the category, and always for `champagne`, which
delivery tracking depends on. Creating or moving a product to an unknown category key
is a 422.

## Organization domain rename (#1190)

Renamed endpoints/tools retain the write strategies above, without aliases.
Do not blindly retry non-idempotent writes across rollout; SMTP remains
at-least-once, including across Message-ID changes. See [upgrade guidance](organization-change-review.md#terminology-and-upgrade).

## Signage (#1261)

All writes require `require_admin` and create transactional audit entries with
unchanged actor/request attribution on every execution. A PostgreSQL advisory
transaction lock serialises signage writes. No REST or other shared surface
advertises automatic retries. The MCP tools listed below (2026-10-20) call the same service functions, so every
row here applies to them unchanged; there is still no mobile write adapter.

| Operation | Retry decision |
| --- | --- |
| `POST /api/signage/channels`, `/templates`, `/slides` | Do not automatically retry after an uncertain response. Generated IDs have no idempotency key; template/slide retries create duplicates. Channel slugs are unique, so duplicate create conflicts (409); read by slug/list to reconcile. |
| `PUT /api/signage/{channels,templates,slides}/{id}` | Full replacement converges sequentially, but may overwrite another administrator's intervening changes. No automatic retry. Each execution adds an audit entry and advances channel edit metadata; the public content revision stays stable for the same cycle. Tests exercise repeated replacement. |
| `DELETE /api/signage/{channels,templates,slides}/{id}` | State-idempotent deletion; repetition returns 404. Channel slides cascade; referenced templates return 409. No automatic retry; re-read after an uncertain response. |
| `POST /api/signage/channels/{id}/reorder` | Complete ordered ID list, assigned under the shared transaction lock. Sequential identical calls converge; concurrent calls serialize, last writer wins. It may overwrite an intervening reorder, so no automatic retry. Tests cover repeat and invalid duplicate IDs. |
| `POST /api/signage/assets` | Do not automatically retry: uploads use unique immutable names and each successful request retains a separate asset for reuse. Transaction rollback removes new files; a lost successful response requires a new upload. No replay cache or background cleanup is introduced. |

Concurrent duplicate creates intentionally remain distinct (templates/slides/assets)
or conflict on slug (channels); there is no deduplication promise to test. Concurrent
replacement/reorder calls are deliberately last-writer-wins under the database
lock, rather than safe for unattended replay. Audit rows participate in the same
transaction as state changes, including failed reference/conflict rollbacks.

### MCP parity for content, signage and the waitlist (2026-10-20)

Admin MCP tools now cover the REST admin endpoints for announcements
(`create_|update_|reorder_|delete_announcement`), the composer
(`create_|update_|schedule_composed_message`), policies
(`create_|update_|discard_|publish_policy_draft`), signage
(`create_|update_|delete_signage_{channel,template,slide}`, `reorder_signage_slides`,
`cancel_signage_video_export`) and the waitlist queue
(`mark_waitlist_entry_handled`, `delete_waitlist_entry`). They call the same service
functions as the REST routes, so each keeps the retry decision documented for its REST
operation: no tool is advertised as retryable and none retries on its own. Differences
worth knowing:

- `update_signage_{channel,template,slide}` read the stored document, merge the provided
  fields and save it as a whole, so the read-merge-write is **not** version-guarded:
  a concurrent edit between the read and the write is overwritten (last writer wins).
  Reconcile with the matching `get_` tool before repeating an uncertain update.
- `update_announcement` and `update_composed_message` merge inside the service under the
  same rules as REST; the `clear_*` flags send an explicit `null`, so repeating one converges.
- `schedule_composed_message` shares the REST route's in-process rate limit
  (`composer-schedule`, 10 per window per actor) and its row-lock plus outbox protection;
  a repeat after success is rejected because the message is no longer a draft.
- Signage image uploads and video-export creation, slide upload, submission and download
  need file bytes and stay browser-only; `cancel_signage_video_export` converges on the
  job being cancelled and is scoped to the job's creator, like the REST route.
- The waitlist tools do not write audit entries, matching the REST routes.

### Waitlist and contact queue reads (#1425)

`GET /api/waitlist` and `GET /api/contact` now return the shared paged envelope
(`{items, total, limit, page}`) with `status` (`unhandled`, `handled`, `all`), `q`, and, for
the waitlist, `event_id` and `product_id`; `GET /api/waitlist/scopes` lists the events and
products that have entries for the filter options. They are reads, so repeating them is
always safe. `total` counts the whole filtered queue, not the page. The MCP
`list_waitlist_entries` tool is unchanged: an unpaged list, oldest first.

### Volunteer poll management (2026-10-20)

Admin writes on the volunteer poll (REST `/api/poll-questions...` and `/api/poll-options...`, MCP
`*_poll_question`, `*_poll_option`, `reorder_*`, `copy_poll_questions`) have no version precondition and no
automatic retry.

| Operation | Retry decision |
| --- | --- |
| `POST /api/poll-questions` (create) | **Not retry safe.** Server-generated ID and next `sort_order`; a repeat adds a second, identical question. Read the list before retrying. |
| `PUT /api/poll-questions/{id}` (texts and `closes_at`) | Whole-value merge: repeating the same body converges; a concurrent edit between is overwritten (last writer wins). Closing is an absolute `closes_at` (or `null` to reopen): "close now" sends the current time, so a repeat re-closes at a later instant and the question is closed either way. |
| `DELETE /api/poll-questions/{id}[?confirm_answers=true]` | **Natural resource key, convergent state only.** Repeating 404s once it is gone. Without confirmation an answered question is refused with 409 `poll_question_in_use`, and a closed one with 409 `poll_question_closed`, so a retry can never remove volunteers' answers that the first call did not name. |
| `POST /api/poll-questions/reorder` | Complete ordered ID list assigned under a lock on the edition row: identical repeats converge, concurrent calls serialize (last writer wins). A stale list that misses a newly added question is rejected (400), not applied. |
| `POST /api/poll-questions/copy` | **Convergent, safe to retry.** Questions whose kind and Dutch title already exist in the target are skipped, so a repeat creates nothing (an empty list is returned). Serialized with other writes by the same edition row lock. |
| `POST /api/poll-options` (create) | **Not retry safe.** Server-generated ID and next `sort_order` within the question; a repeat adds a second, identical option. Read the list before retrying. |
| `PUT /api/poll-options/{id}` | Whole-value merge: repeating the same body converges; a concurrent edit between is overwritten (last writer wins). `dietary_tags` replaces the list. |
| `DELETE /api/poll-options/{id}[?confirm_selections=true]` | **Natural resource key, convergent state only.** Repeating 404s once it is gone. Without confirmation a picked option is refused with 409 `poll_option_in_use`, and a closed question refuses it with 409 `poll_question_closed`, so a retry can never remove picks that the first call did not name. |
| `POST /api/poll-options/reorder` | Same as question reorder, scoped to one question's options. |
| `PUT /api/poll-questions/orders/{volunteer_id}` (admin enters a volunteer's answers; MCP `set_volunteer_poll_order`) | **Convergent replace, safe to retry.** Same full-replace as the volunteer's own saves, keyed by the one volunteer under a row lock, so repeating the same body lands on the same picks, yes/no answers and note. It overwrites whatever the volunteer or another admin saved in between (last writer wins). A change to a closed question needs `confirm_closed: true`, so a retry cannot slip a change into a closed question without that explicit flag; each execution adds an audit entry naming the admin and the volunteer. |

### Signage template editor (#1263)

The editor uses the existing signage writes without automatic retries. Creating a
new template (`POST /api/signage/templates`) and uploading artwork (`POST
/api/signage/assets`) allocate new identities and are not retry-safe: after an
ambiguous failure, reload the template list before creating again. Updating an
existing template (`PUT /api/signage/templates/{id}`) replaces the document;
repeating the same payload preserves its content but creates another audit entry
and advances affected channel revisions. The editor disables writes while a
request is pending. No write is advertised as automatically retryable.

Layer drag/arrow ordering, row visibility/locking, direct layer additions and
**Add missing placeholders** only change the local draft and its undo history.
They make no API write until the existing explicit template save; reordering does
not call the channel playlist reorder endpoint. The save and upload retry decisions
above therefore also cover the revised layer panel (2026-10-19).

### Channels and playlist editor (#1264)

Channel and slide creation, replacement, deletion, reorder and uploads use the
operations above with no automatic write retries or offline queue. Controls are
disabled while requests are pending. After an uncertain response, reload and
reconcile saved state before retrying. Reorder sends complete saved membership.

`POST /api/signage/preview` is an authenticated, read-only projection of submitted
channel and slide drafts at a timezone-aware instant. It uses the public playlist
expansion and scheduling rules, allocates no persisted identities, writes no audit
entries and never publishes changes. It returns `Cache-Control: no-store`.
Repeating it is safe; the editor requests it explicitly without automatic retries.

### Signage exports (#1265)

Offline bundles and slide-image ZIPs read the public playlist and render/download
files entirely in the browser. They make no server writes and do not publish editor
drafts. There is no automatic retry; repeating the action is safe and creates a
new snapshot/download, which may reflect newer published content.

## Shared request field constraints (2026-10-17)

Create and update request schemas reuse constrained value types without changing
write retry strategies, defaults, or omission/null semantics. Table and room name
updates now enforce the same 1–200 character limit as creation; invalid names fail
request validation before a write. This does not introduce automatic retries or
change the existing retry-safety decisions for those operations.

### Private signage video exports (#1349)

- Snapshot creation persists a creator-scoped `Idempotency-Key` and frozen
  playlist under the signage transaction lock. Same channel/locale/key replays
  the same job; a changed selection conflicts. Tombstones never allocate new
  worker jobs. No browser write is automatically retried; after uncertainty,
  inspect the export list. The mounted UI retains its key for another attempt.
- Preparations have a fixed 45-minute creation-based deadline. Expired
  preparations are excluded from admission immediately, reject upload/submit,
  and are cancelled/cleaned automatically. Retries never renew that deadline;
  submitting before it passes preserves the existing 24-hour artifact lifecycle.
- PNG `PUT` slots accept the same byte hash while preparing and reject changed
  pixels or a closed job. The immutable index determines order and the recorded
  playlist determines durations. Files fsync before upload metadata commits;
  resending the same bytes repairs an interrupted file/metadata commit without
  another slot. All slots must be committed before submit is accepted.
- Submit persists the payload digest/state once under a row lock. Repeated
  submit (including after completion/expiry) returns the same job and never
  creates another encode. The background dispatcher alone retries worker
  submission with its persisted app-job ID/digest. Lost acknowledgements and
  restarts resolve to the same worker ID; 409 admission-in-progress/temporary
  failures back off. Malformed worker response shapes also commit backoff and
  yield to other jobs instead of rolling back the scheduling update. Explicit
  remote rejection fails the job. There is no local
  fallback after an uncertain remote request.
- Worker ID commits before result use. App bytes are downloaded with finite
  size/time limits and a verified hash, then readiness commits; only a later
  pass ACKs worker outputs. Polling, download and ACK retries cannot duplicate
  readiness or publish drafts/content. Artifact expiry/missing files give a
  recoverable expired job, never an automatic fresh encode. After 24 hours only
  bodyless uncertain-submission lookup is allowed, stopping before the worker's
  seven-day tombstones can disappear. App identity tombstones are retained.
- Local cleanup has its own elected batch loop, independent of remote outage
  backoff. A durable `local_cleaned` flag and row locks keep failed cleanup
  retryable without racing an in-flight capture or artifact download.
- Cancellation is a monotonic flag; repeating it is harmless, including on
  terminal jobs. It revokes downloads and queues remote cancel/ACK. Channel
  deletion nulls the job FK, giving the same denial/cleanup behavior. Role and
  creator checks run on every request. A revoked admin's job still expires.
- Snapshot/upload/submit/cancel retry behavior, restart/lost-ACK recovery,
  reconciler contention, private download, expiry, deletion and revoked access
  are exercised in `backend/tests/routers/test_signage_video.py`; browser capture and
  rediscovery are in `frontend/e2e/signage-video.authenticated.spec.ts`.

### Signage editor dialogs (2026-10-19)

Channel, slide and template create/edit dialogs retain the existing endpoint and
retry decisions above. Each Save makes one POST (new) or PUT (existing), with
no automatic retry; pending saves block dismissal and additional submission.
Cancel, Escape and backdrop dismissal make no write request and ask before
discarding changed fields. Artwork uploads remain immediate, separate writes;
cancelling an editor does not remove an already uploaded asset. Browser coverage
checks create/edit requests, closing after save and discarding unsaved edits.

### Announcement and composer editor dialogs (2026-10-19)

The announcement and composer dialogs keep the POST/PUT retry decisions above:
creates and updates have no idempotency key and are never retried automatically.
Save disables submission, field editing and dismissal until the request completes.
A failure keeps the draft and a translated error in the dialog; a successful
response closes it and refreshes the list. Cancel, Escape, close and backdrop
dismissal make no write request and ask before discarding dirty fields. The
editor snapshots its target and initial values, so a list refetch cannot silently
change them. Publishing, reordering, deletion and confirmed composer scheduling
retain their existing endpoint semantics. Targeted tests cover correct create
and update requests, overlapping-submit prevention, pending dismissal, failed
saves without retries and draft preservation during refetch. Browser tests cover
guarded dismissal, focus return, translated fields and desktop/mobile layouts.

### Dirty-draft dismissal for record editors (#1428)

The event, edition, content item, person, member, volunteer and manual
registration editors now share the announcement dismissal policy: dismissing a
dirty draft asks before discarding it and a pending save blocks dismissal. This
adds no write, changes no request and retries nothing; the existing create and
update strategies of those editors are unchanged, and a failed save still keeps
the draft for a deliberate retry. See the dismissal policy in
[the frontend guide](frontend-ui.md).

### Optional admin volunteer details (2026-10-19)

`POST /api/volunteers` (including MCP `create_volunteer`) now permits omitted/null
identity numbers and omitted/empty help periods, matching the People volunteer
role flow. It still creates a new person with a generated ID and audit entry, so
creates remain non-optimistic and must not be automatically retried. `PUT` and MCP
updates retain their partial semantics: omitted identity fields are preserved;
explicit null/blank identity values clear them (MCP uses blank strings to clear).
Omitted/null periods are preserved; `help_periods: []` explicitly removes all
periods. The full-list replacement converges sequentially, but lacks a version
precondition and writes an audit entry; client retry remains disabled and callers
must reconcile after uncertain responses. Clearing periods does not retire the
volunteer role or erase its role history. REST/MCP regressions cover adding, preserving
and clearing optional details. Self-service identity contracts are unchanged.

### Shared shadcn controls (2026-10-19, PR #1356)

Sidebar navigation, toggle-group filters, loading skeletons, empty-state layout
and pagination change presentation, local selection and read queries. Their
migration adds no API write or automatic retry. Existing empty-state actions
keep their domain handlers, and all create/update/delete operations keep their
existing pending guards and retry decisions.


### Additional volunteer poll kinds (#1360, 2026-10-20)

The existing question/option create, update, reorder, copy and delete decisions above also apply to
single choice, free text and rating. Creating a question or option still allocates an ID and is not
retry-safe; the UI does not automatically retry any poll write.

Volunteer `PUT /api/me/volunteer/poll/questions/{id}` replaces one scalar value (`option_id`, `text`,
or `rating`) under the same Person row lock. Explicit null clears; whitespace-only text also clears.
Repeating the same request converges without duplicate answers (volunteer/question primary keys), and a
closed question rejects the write. Admin `PUT /api/poll-questions/orders/{volunteer_id}` and MCP
`set_volunteer_poll_order` fully replace `choices`, `texts`, and `ratings` alongside the existing lists;
omitted lists clear those answers. Repeating converges, last writer wins, each execution adds an audit
entry, and changing a closed question requires `confirm_closed`. Single-choice option deletion uses the
same in-use/closed guards and confirmation as meals. Lifecycle tests cover repeated writes, clearing,
closed-question correction and wrong-question options; migration tests cover uniqueness and constraints.

### Visitor order questions (2026-10-20)

- `PUT /api/events/{event_id}/order-questions` is a **convergent full configuration replace** under the event
  row lock shared with checkout. The browser creates question/option UUIDs once in its draft and retains them
  on failure, so replaying the same body updates the same rows rather than creating duplicates. Array order is
  absolute. Omitted unused definitions are deleted; omitted used definitions are deactivated, and used wording,
  kinds and options cannot change. Each execution records an audit entry and invalidates public rendering.
  Concurrent edits are last writer wins; there is no version precondition or automatic retry. Reload before
  replacing another administrator's changes. Tests repeat configuration and verify stable IDs and retained answers.
- Public `POST /api/registrations` and MCP registration creation retain their existing **not retry-safe**
  decision. The maintenance-mode refusal (`503 maintenance_mode`) happens before anything is written and
  changes neither decision. Optional `order_answers` are validated and inserted atomically with the booking; they do not add
  idempotency to order creation. After an ambiguous result, look up the order before submitting another one.
  Admin `POST /api/registrations/admin` is the exception when the caller sends `idempotency_key` (#1431):
  see the Inventory table.
  The person a public booking belongs to is found by `people_service.find_or_create_public_person` (#1655): the
  same email and name reuse one person whatever phone is typed, so a repeat after an ambiguous result no longer
  creates a second person (it still creates a second booking). Reuse never overwrites a stored value.
- Admin `PUT /api/volunteers/{id}` with `oidc_subject` (and MCP `update_volunteer`) links or unlinks the
  volunteer's account (#1655): linking the account the volunteer already has, or unlinking an unlinked one, is a
  no-op, so a repeat converges; linking an account that belongs to another person is 409 `person_account_conflict`.
  `POST /api/people/{id}/merge/{duplicate_id}` moves the duplicate's link to the survivor, or refuses with the same
  409 when both are linked to different accounts; it keeps its existing not-retry-safe decision.
- Admin `PUT /api/registrations/{id}` / MCP `update_registration` replaces `order_answers` only when a list is
  provided; omitted/null keeps them, `[]` clears. Repeating the same list converges under the existing event/
  registration locks and primary key `(registration_id, question_id)`. Concurrent corrections are last writer
  wins and each execution is audited (answer counts only). There is no automatic retry. Tests cover replacement,
  omission, clearing, inactive-question correction, event scope and typed constraints. Monetary and inventory
  calculations do not use question answers.

### Volunteer poll deletion notifications (#1361)

REST and MCP question/option deletes accept `notify` (default `true`), independently
of the required confirmation for existing answers. A confirmed delete snapshots one
translated email per affected volunteer with an email address and enqueues it in the
same transaction as deletion. The worker sends only after commit; SMTP failure leaves
the deletion committed and retries through the durable outbox. `notify=false` and
unanswered items enqueue nothing. Each snapshot contains the removed answer and labels,
with the person's preferred language and Dutch content fallback. Snapshots have no
foreign key to the deleted poll records.

Deletes are not replayable successes: repeating a successful delete returns 404 and
queues no further mail. Jobs use `poll-deletion:{resource_id}:{volunteer_id}` unique
keys. Delivery is at-least-once: an ambiguous SMTP success or lost worker lease can
result in another email, with the same Message-ID. Clients must not automatically
retry the delete. Notification snapshots include the recipient and removed answer, so
they are kept only while delivery can still be retried or inspected: housekeeping
deletes each snapshot in the same transaction as its terminal (`delivered` or
`failed`) outbox job once `OUTBOX_RETENTION_DAYS` has passed. Pending jobs keep
their snapshot.

## Local UI review-record tooling

`frontend/scripts/ui-maintenance.mjs record` uses a recoverable local write plan,
not HTTP replay or a second network fetch. `ui-record-store.mjs` publishes the
exact before/after pair before atomic file replacements. A failed or interrupted
second write leaves the journal; the next maintenance command finishes the
saved pair before hash validation. Run these commands serially. Live owners and
independent file edits stop recovery without overwriting those edits. See
[UI maintenance recovery](ui-maintenance.md#interrupted-review-record-saves).
Regression tests inject a second-write exception and process exit, then verify
check/retry succeeds and the journal is removed.

### Member overview and unique emails (#1403)

- Member create (REST `POST /api/members`, MCP `create_member`) remains a non-idempotent
  create without automatic retry. Nonempty emails are case-insensitively unique among current
  members; a repeated create with that email returns `409 member_email_in_use`, rather than
  claiming an existing member is the result of this request. Empty-email creates can duplicate.
- Member/person updates and member reactivation validate the resulting current membership.
  The database unique index on open member periods also covers concurrent writes, with the same stable
  conflict code. Role updates, retirement, reactivation and merge lock the affected people on PostgreSQL
  before reading the periods they will change. Each role has at most one open period. Replaying an
  exemption flag or note update assigns the same values and can add audit entries. Reactivation
  remains a no-op when already active. Clients do not automatically retry these operations.
- People merge checks the surviving email and combined role state, excluding the duplicate being
  deleted; the duplicate releases its email inside the same transaction before adoption. Conflicts
  roll back everything. A successful replay still returns 404 for the removed duplicate; merge has
  no automatic retry or deduplication guarantee.
- Settings updates assign the two nullable indicators (null disables, omission preserves). MCP
  `set_member_indicators` replaces both indicators, including nulls. Replaying converges on the
  same settings but can add audit entries; no automatic retry is enabled. Neither indicator blocks
  adding or reactivating members, and no retirement or reminder is triggered.


### Members-only events (#1404)

`members_only` on event create/update follows the existing event write strategy:
create is not automatically retried; setting the same flag again converges. Turning
it on keeps all existing registrations, ownership, payments and waitlist entries.
Only subsequent public registration and waitlist submissions require a valid
visitor cookie and a current member with the session's verified email. Admin
registration creation remains exempt. The submitted contact fields cannot select
a different member: bookings use that member's Person and session User; waitlist
contact details come from the member record.

Registration creation remains non-idempotent and must not be automatically
retried. Waitlist submission retains its submission UUID conflict/no-op strategy;
retries recheck membership and may be refused after membership/session expiry.
The membership gate performs no write before accepting the identity, apart from
the existing session idle-time refresh. It introduces no automatic retries.


## Capsule-exchange stamp cards (#1405)

- QR check-in, MCP `check_in`, and registration updates that set `checked_in`
  add/remove the stamp in the registration transaction. A unique registration
  on `stamps` makes repeated attendance converge; a person row lock serializes
  different registrations for one member. A unique reward per card prevents
  duplicate rewards. New cards use the oldest incomplete card first, or snapshot
  the selected active type. No type selected is a stable conflict and rolls back
  the check-in. Retrying a check-in immediately is safe; replaying an old check-in
  after an intentional uncheck is a new attendance correction, not response replay.
- Reward hand-out and un-hand-out (`PUT /api/stamp-cards/rewards/{id}`, MCP
  `set_stamp_reward_handed_out`) converge by reward ID under the same person lock.
  Repeating the current state preserves the hand-out time and actor. There is no
  version precondition: **do not automatically retry** a stale request after an
  intervening opposite action. Read current state after an ambiguous timeout.
- Card-type creation (`POST /api/stamp-cards/types`, MCP `save_stamp_card_type`
  without `type_id`) uses a server-generated ID and is **not retry safe**. Reconcile
  by listing types; do not blindly retry. Type replacement (`PUT`, MCP with ID)
  and selecting/clearing the settings type are absolute updates without version
  preconditions: they converge if repeated immediately but can overwrite newer
  edits; **no automatic retry**.
- A full card blocks opening another card until its reward is handed out
  (`stamp_reward_pending`); the attempted check-in rolls back. Before hand-out,
  unchecking removes the reward and reopens the same card. Unchecking any stamp
  on a handed-out card fails with `stamp_reward_handed_out`. Hand-out can be undone
  only before a newer card opens (`stamp_card_has_successor` otherwise), so an
  older card cannot reopen after the next card starts. Existing stamps never move
  between cards. Person merges preserve existing snapshots and attendance.
- Stamped registrations cannot be reassigned or deleted until unchecked
  (`registration_has_stamp`). People with cards must be anonymised rather than
  deleted (`person_has_stamp_cards`). Person merge transfers cards with their
  registrations and preserves snapshots; its existing no-automatic-retry contract
  is unchanged.

## Volunteer-only events linked to attendance polls (2026-10-24)

- Event create/update (REST and MCP) includes `volunteers_only`. The existing
  create/update retry contracts apply; no new automatic retry is enabled.
  Public booking and waitlist submissions refuse volunteer-only events with
  `volunteer_event_poll_required`; volunteers use their authenticated poll.
  Admin-created bookings remain possible. If `members_only` is also enabled,
  a linked poll's yes answer requires both current roles.
- A `yes_no` poll question can link one volunteer-only event via `event_id`
  (REST and MCP; MCP `clear_event` unlinks before use). One event has at most one
  linked question. Linking/unlinking is refused once answers or poll-created
  registrations exist (`poll_event_link_locked`). Question create remains a
  server-generated-ID create with no automatic retry. Absolute link updates
  have no version precondition and must not be blindly retried after timeout.
  Copying questions clears event links and retains its existing repeat-safe
  kind/title deduplication. No historical answers are backfilled.
- Volunteer answer PUT and admin/MCP answer replacement commit the answer and
  registration changes together. Lock order is question(s), event(s), existing
  registration(s), then volunteer; events/registrations are sorted for multi-row
  changes. The unique `(poll_question_id, person_id)` prevents duplicate bookings.
  Yes creates one confirmed registration or updates its party size; no or
  clearing an admin answer cancels it. Yes after no reuses the same registration.
  Registration inventory checks, audit entries, confirmation outbox and live
  notifications use the shared booking service in the same transaction.
  Poll answers do not choose products: these are attendance bookings, with no
  purchased items. Meals remain separate poll choices.
- Repeating the same desired attendance converges without adding bookings or
  re-enqueuing creation confirmations. This is state convergence, not a cached
  response: replay after an intentional later answer may change attendance
  again. Clients keep their existing no-automatic-retry policy.
- A changed answer affecting a checked-in or net-paid booking is refused with
  `poll_registration_locked`, rolling back the whole answer replacement.
  Admins must resolve check-in/payment first. An existing independent active
  booking is not silently adopted or duplicated (`poll_registration_exists`).
  Direct edits to a poll-created booking's person, attendance status or party
  size, and direct deletion, are refused (`poll_registration_managed`); use the
  poll so its answer and booking remain consistent.
- Confirmed poll deletion cancels its bookings, detaches their poll reference,
  and preserves the booking history. A protected booking prevents the entire
  deletion. Event/edition deletion or removing volunteer-only access requires
  linked polls to be removed/unlinked first (`event_linked_to_poll`), including
  polls owned by another edition that reference an event in the deleted edition.
  This guard rejects before any deletion; retry guidance is unchanged. Existing
  question-deletion confirmation and closed-question rules still apply. Deletion
  has no response replay: after an ambiguous timeout read state; do not retry
  the old confirmation against changed state.

## Stamp card admin screens (#1406)

The browser sends card-type creation/update, default-type settings changes and
reward hand-out/reversal only after an explicit action, with no automatic write
retries. Creation has no idempotency key; updates have no version precondition.
After an ambiguous result, refresh and reconcile before resubmitting. Reward
writes use the existing convergent absolute `handed_out` state under the person
lock (#1405); the confirmation stays open on errors and successful writes refresh
member cards, list badges and filtered totals. No optimistic hand-out is shown.
Card-type errors preserve the editor draft; background reads do not reset it.

Manual volunteer check-in now invokes the same stamp service in the attendance
transaction as QR/admin check-in. Repeated requests reuse the registration's
stamp and return its progress; configuration/reward failures roll back attendance.
The browser still sends it once (`retry: false`), and same-registration repeat and
rollback behavior are covered by stamp-card integration tests.

## Email categories and consent (#1408)

Design and rules: [decision](decisions/1408-email-categories-and-consent.md). The browser sends
none of these writes automatically (`retry: false`) and reports success only after the response.

- **Set preferences** (`PUT /api/me/email-preferences`): **convergent, safe to retry.** The body
  is an absolute wanted state per category, never a toggle. A category that already matches writes
  nothing and audits nothing; granting opens at most one record (a partial unique index allows one
  open record per person and category, and the people for the address are locked while it runs).
  Every key is validated before anything is written, so a rejected request changes nothing.
- **Registration form updates option** (`new_editions_opt_in` on `POST /api/registrations`): the
  registration itself is **not retry safe** (as before; each success creates a booking). The option
  is **convergent**: an open consent is never duplicated or revoked by an absent checkbox, and the
  confirmation request replaces its pending row and is not sent again to the same person within an
  hour. The confirmation mail is best effort after the commit; if it is lost the visitor ticks the
  option again (after the hour) or uses the preferences screen.
- **Confirm a consent link** (`POST /api/email-consents/confirm`): **not retry safe with the same
  link, by design.** The link is consumed in the transaction that grants the consent (row lock on
  the pending request), so a replay gets a 404 `consent_confirmation_invalid`; it must not
  re-grant a consent the person has withdrawn since. After an ambiguous response, sign in and read
  the preferences screen instead of replaying the token.
- **Record an opt-out** (`POST /api/people/{id}/email-consents/{key}/opt-out`): **convergent.**
  Ends the open record and cancels a pending confirmation; with nothing open it changes and audits
  nothing. There is no admin write that grants consent.
- **Email category create / update / delete** (`/api/email-categories`): create is a natural-key
  insert (409 `email_category_exists` on a repeat, so a lost response is reconciled by a read);
  update replaces the supplied fields under a row lock but has **no version precondition**, so a
  concurrent edit by another administrator can be overwritten; delete is convergent apart from
  the second call returning 404. The admin UI sends each once and reports errors from their codes.
- **Housekeeping** removes expired pending confirmations; a repeat finds nothing to do.
- **Merge** moves consent history under the existing merge transaction; see the people entry above
  (merge stays not retry safe).
- **Removed write field:** `PersonUpdate` (REST and MCP) no longer accepts `marketing_opt_in`; an
  old client sending it gets a 422. Opt-outs go through the endpoint above.

## Deferred OIDC runtime (#1417)

The public auth facade loads the OIDC runtime before forwarding sign-in,
sign-out or silent-renewal requests. Each invocation is forwarded once; loading
failure rejects it without replaying it. A later, user-initiated invocation
retries the failed import and is then forwarded once; the earlier rejected call
is never replayed. Existing redirect/session operations
remain **not automatically retry safe**: no write retry, token revocation retry
or visitor-session sign-out retry was added. Sign-out still requires successful
visitor-session revocation before wiping caches and starting the IdP redirect.


## Admin attendance correction (#1427)

The registration row menu's **Undo check-in** uses the existing registration
`PUT` with the absolute payload `checked_in: false`; the entrance button sends
`checked_in: true`. No toggle or automatic retry is introduced. Immediate repeats
converge, including stamp removal and the cleared check-in timestamp. After an
ambiguous timeout, reconcile live state before deciding whether to repeat: a
stale correction could overwrite another operator's intentional attendance change.
Undo preserves strap issuance and fulfilment; it does not undo those separate
operations. Existing stamp reward restrictions can reject the correction, with a
translated error and the original attendance retained. Backend coverage lives in
`test_registrations_admin.py` and `test_stamp_cards.py`; frontend coverage in
`useAdminRegistrationActions.errors.test.tsx` and the registration list tests.

The web check-in page disables attendance/strap/fulfilment controls while offline
and guards their handlers. Its three mutations use `networkMode: "always"` with
`retry: false`: a connection lost after activation fails immediately rather than
pausing a write for replay on reconnect. This changes no server retry strategy
and adds no offline queue. Reconnecting requires a deliberate new action.

The #1427 follow-up groups booking details, seating, the common booking-save
control and separately saved payment transactions. Payloads and server retry
strategies are unchanged. Field errors explain the existing guest/product limits;
allocation guest counts are checked against the existing 0–20 API bound before
submission. A failed/disabled validation does not submit a write. No automatic
retry, draft restoration or payment-flow change is introduced here.

Admin check-in/undo, strap issuance and fulfilment now use the dedicated
`updateEntranceMutation`: `networkMode: "always"`, `retry: false`, and an explicit
`navigator.onLine` guard before HTTP. An offline attempt rejects rather than
becoming a paused mutation, so reconnect cannot replay an entrance decision.
Buttons/quantity inputs disable offline in both registration rows and details;
the mutation boundary still guards stale/programmatic activations. Ordinary
booking edits and payment transactions retain their existing strategies.
`handleCheckIn` returns an acknowledgement boolean for guest-specific visible/live
feedback; refused or ambiguous failures never generate a success announcement.
Tests cover all four absolute entrance payload forms with the Query online manager
offline, prove no request/replay on reconnect, and verify the real browser controls
and success/undo announcements.

### Volunteer identity and answer feedback (#1423, 2026-10-28)

Identity registration/correction retain their existing write contracts and never retry
silently. Validation failures preserve form values. Poll writes remain serial across
questions and the dietary note because each response contains the whole poll; controls
pause until the response settles, preventing overlapping stale replacements. Failed
instant answers expose a deliberate retry of the same replacement payload. Text and
note drafts remain editable after failure and use their existing Save button to submit
the current draft. No automatic retry is enabled. A lost response can mean the write
committed; repeating the same answer replacement is safe under the existing poll
contract, subject to the server checking the deadline again.

## Preparation editor layout (#1429)

Event and product editors now group translations and keep their explicit actions
outside the scrolling body. This changes presentation only: event creates/updates,
product creates/updates, preview tokens and shortage confirmation keep their existing
request payloads and retry policies. No autosave or automatic write retry is added.
An ambiguous failure still requires reading current state before another save.

### Organisation setup clarity (#1435)

The explicit temporary-image action only sets the local draft's required `image`
value to the shipped `/images/organization-placeholder.svg`; it sends no request.
Saving still uses the existing non-retried organisation create/update operations
above. Creating is not retry safe; refetch after an ambiguous result before
creating again. Logo upload remains a separate operation after creation, with
its existing lock, fresh-name and acceptance rules. Manager text submissions keep
their existing submission ID and review contract. No automatic retry was added.

### Admin directory field recovery (#1436)

Person/member/volunteer create and update requests, including booking-person
creation, retain their existing write contracts and `retry: false`. Validation
failures focus the relevant input without clearing the draft; correcting and
saving is a deliberate new attempt. Unexpected/outage failures retain the
operation fallback and draft (the outcome may be uncertain). Existing-directory
suggestions are authorised read-only searches. Choosing an existing person in
People opens that record for editing; it does not create, merge, or retry a write.
Shared-email creation remains allowed for non-members. No automatic retry or
new idempotency guarantee is introduced.

### First-use signage template creation (#1433)

The slide dialog can open the existing template editor with compatible starter
placeholders. Saving still uses the explicit, non-retried `POST
/api/signage/templates`; it allocates an identity and is not retry-safe. The
returned template is selected locally without saving the slide or activating the
channel. Cancel returns to the unchanged slide draft. There is no automatic
retry, upload, or additional server write in this path; ambiguous failures retain
the existing template-creation recovery rule above. Sample artwork is a static
preview-only asset and never enters the uploaded-file storage lifecycle.

### Public offline mode (#1440)

The public service worker caches only GET responses for its built shell and an
explicit public-information API allowlist. It never caches, queues or replays
writes. Registration, contact and waitlist submissions refuse known-offline
attempts before fetch with translated guidance; the public page also blocks form
submission while offline. Reconnecting does not submit any retained draft.
Existing submission IDs and ambiguous-failure recovery rules still apply when
a connection fails during an online submission. No automatic write retry is added.

## General rate-limit dependency (#1497)

Every FastAPI operation, including writes on included routers, now passes the
process-local general IP/template limit before endpoint execution. A rejection
returns the existing 429 error body without executing the write. This adds no
automatic retry or idempotency guarantee: clients must continue to follow each
operation's documented retry policy, especially after an ambiguous earlier
attempt. Token-gated check-in retains its separate policy; the `/mcp` mount uses
its own authentication and integration-client limits.

### General REST throttling

A general rate-limit 429 occurs before the route handler and carries Retry-After
and no-store semantics. Changing an ID or HTTP method does not create a fresh
route-template allowance. This rejection causes no handler write; it does not
prove that an earlier timed-out write failed. Existing idempotency keys or
reconciliation rules still govern retries. Mounted MCP policies stay separate.

## Generated people and check-in client types (#1657)

The person forms, booking person picker and volunteer check-in/delivery controls now read generated response fields directly. Their existing write URLs, bodies, idempotency strategies and `retry: false` decisions are unchanged. No automatic retry is added: person creation still needs reconciliation before retry; check-in keeps its server-owned already-checked-in result, and delivery updates continue to send absolute delivered quantities.

## Generated event, product and edition responses (#1657)

The frontend reads event/product/edition and nested registration write responses directly as generated
API records. Request methods, payloads and retry policy are unchanged: this migration adds no automatic
retry. In particular, event/product/edition creation and artwork upload remain unsafe to blindly retry
after an ambiguous response; reconcile with a read. Updates/deletes keep their existing endpoint strategy.

### Shared response-model construction (#1657)

The response-builder migration changes no write's mutation, locking, transaction,
notification, idempotency scope, request hash or retry policy. Events/products/editions,
registrations, people/members/volunteers, organisations, floor plans and settings
retain their documented decisions above. No new retry is advertised or enabled.
Bulk room/table-type/table/layout creation explicitly dumps its existing output
model in Python mode before the existing replay JSON conversion, preserving stored
date/timestamp representation. Admin registration creation still stores JSON-mode
`RegistrationOut` and now validates replayed data into that model. Private replay
metadata preserves MCP's existing JSON-valued cached response (which omits the
fresh response's extra `edition_id`); it is never serialized or exposed in OpenAPI. The existing
bulk and registration idempotency tests cover duplicate prevention, matching
replays and conflicts; MCP/REST parity tests cover the response boundaries.

## Remaining generated frontend responses (#1657)

Content/organisation and poll writes, volunteer identity and answers, email preferences and unsubscribe,
push subscription responses, settings, policies and signage now use generated response records. Their
HTTP methods, URLs, payload shapes and existing retry decisions remain unchanged. No automatic write
retry is introduced. Create/copy/upload operations still require reconciliation after an ambiguous
failure; absolute answer/preference/status updates retain their existing endpoint-specific policy.
The new regression test pins the organisation payload while checking that its response is preserved.
MSW fixture corrections add required response fields only; they do not change production retry semantics.

## Specialized backend response models (#1657)

Organization proposal submit/decision, order-question configuration, product update/preview
and signage export create/upload/submit/cancel only change response construction. Existing
transaction boundaries, locks, proposal submission IDs, decision replay, product preview
fingerprints/confirmation and export idempotency keys remain unchanged. Preview still rolls
back; no write gains automatic retry. Ambiguous writes retain their existing reconciliation
and endpoint-specific retry requirements. Nested question/answer serialization does not
change stored definitions, answer validation or checkout locking.

## Independent service response models (#1657)

This response-only migration leaves each write's transaction, lock, side effects, request
shape and retry decision unchanged. It adds no automatic retries or new safety promise.

- Payment append/reversal keeps its existing scoped idempotency key, request hash,
  booking lock and atomic JSON replay storage. First-use and cached responses now
  validate as `PaymentTransactionOut`; the stored amount remains a decimal string.
- Announcement/category/email-category create, policy draft creation/publication,
  composer draft creation/scheduling, stamp-card type creation and layout revision save/restore keep their existing
  reconciliation requirements after ambiguous failures; model construction does not
  make these operations safe to blindly repeat. Update/reorder/delete behaviour is
  unchanged, including existing conflict checks and acknowledgements.
- Waitlist handled timestamps remain convergent; consent preference updates/opt-out and stamp reward
  hand-out retain their existing convergence rules. Stamp check-in still operates
  inside its caller's transaction. Poll answer/note replacement, question/option
  create/update/reorder/copy and linked registration changes keep their current
  lock order, conflict rules and existing retry decisions.
- Organisation proposal submission/decision keeps its existing submission identity
  and decision convergence. Video export cancel retains its existing state transition
  and creator scope. Video creation/upload/submission keeps its existing idempotency key, indexed slide upload and state checks; this response migration changes none of those retry decisions. No worker protocol or file lifecycle changes.

The existing integration tests exercise these write paths and payment replay/races;
response parity tests additionally pin nullable translations, native timestamps,
localisation fallback, decimal strings and composer counts/snapshots.

## Final response-model consolidation (#1657)

Scratchpad writes, stamp/check-in transitions, policy render previews, email confirmations
and member opt-out retain their existing transaction, locking, payload and retry decisions.
Only response construction changes; no write is retried automatically. Stamp progress stays
a model between services and is serialized only by the existing REST/MCP boundary.

## Generated fixture contracts (#1657)

The final frontend fixture pass changes test data and static checks only. The venue-plan
edition reader now names its generated response type without changing its request or
response handling. No production write payload, retry decision or automatic retry changes.

## Venue coordinates, edition months and event clocks (#1653)

Venue create accepts omitted coordinates. REST updates accept explicit
`null` to clear a coordinate, while MCP updates use `clear_lat` and
`clear_lng`. Edition writes validate and normalise month keys, and event
updates reject an explicit null start time. Settings writes persist a cleared
contact value as SQL NULL and continue returning an empty string. These changes
add no replay protection. Creates can duplicate records, and repeated updates
can write another audit entry or overwrite a newer edit. Clients continue to
send these writes without automatic retries.


## Registration service consolidation (#1663)

- Public registration creation still allocates a new booking ID for every successful request. Its
  confirmation job and live update commit with that booking. Consent confirmation mail is sent after
  commit. Clients reconcile before retrying an ambiguous create.
- QR and volunteer check-in and admin attendance updates share the same registration row lock and
  transaction for the timestamp, stamp, audit and live update. A repeat against the same state keeps
  the first timestamp, does not duplicate an existing stamp and adds no audit entry or live update. A repeat can still create a missing stamp when the booking has become eligible (for example after an edition type change), without changing the timestamp or strap. A retry after a separate
  undo can check the guest in again. The general admin update keeps its existing read-and-reconcile
  contract for ambiguous results.
- Volunteer entrance details continue to accept absolute strap and delivery values. Clients must
  reconcile after an ambiguous result because another update can commit between attempts.


# Retiring the single product inclusion (#1651)

`included_product_id` and `included_per_guests` are no longer part of the product
create and update writes (REST or MCP); `inclusions` is the only way to bundle a
product, and `null` is rejected. This removes request fields and adds no endpoint
or key, so the decisions above stand: product create, update, preview and delete
are **not automatically retry-safe**. `DELETE /api/products/{id}` now answers 409
while another product still includes the target, in every case, so a repeated
delete of an included product is refused consistently rather than clearing the link.


# Removing unused stored fields (#1656)

The write strategies above stand. The writes only lose request fields, and no endpoint or key is added:

- Person and member create and update (REST and MCP) no longer take `visits_per_month`. Creates still
  duplicate records on a repeat, and a repeated update still rewrites the same absolute values and writes
  another audit entry, so they stay **not automatically retry-safe**.
- `POST /api/push/subscriptions` no longer takes `categories` or `event_ids` (a body with either is
  rejected with 422). It remains a natural-key upsert on `endpoint`; a repeat refreshes `locale` and
  `last_seen_at` only, and `consent_at` is still set once.
- Poll option create and the question copy no longer write an edition on the option; the edition comes
  from the question. Their strategies are unchanged.


# Android: handing over everything at once

"Everything handed over" on a guest's card sends one `PUT /api/volunteer/registrations/{id}` with the full ordered
quantity of every item as its absolute delivered value. The decision for volunteer entrance details stands: the app
**never repeats it automatically**. After any answer, a failure included, it reads the table again, because the write
may have arrived even though its answer did not.
