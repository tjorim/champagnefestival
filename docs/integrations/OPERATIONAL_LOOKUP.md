# Authenticated Operational Lookup

Operational lookup is centralized in the backend so web, Android, and MCP
clients use the same normalization, ranking, privacy rules, and result bounds.

## Privacy Boundary

Fuzzy suggestions are only available to authenticated volunteers and admins.
Public visitor registration recovery remains exact email-based through
`POST /api/registrations/my/request`; it does not expose candidates.

## Matching Policy

| Field | Behavior |
|---|---|
| Person name | Accent-insensitive exact and substring matching, then ranked trigram suggestions |
| Authorized email | Case-insensitive exact match first, then tightly bounded trigram suggestions |
| Table visible label or ID | Deterministic normalization and substring matching only |
| Registration ID, event ID, event title | Deterministic case-insensitive matching only |
| Order product and category | Deterministic normalized matching only |
| Numeric values and quantities | Exact deterministic matching only; never fuzzy |

Person lookup uses PostgreSQL `unaccent` and `pg_trgm` over trigger-maintained
normalized columns. Authorized email suggestions use `fuzzystrmatch`
Levenshtein distance with a small maximum edit distance. The alternate name column covers common German
transliterations such as `Mueller` for `Müller`; the primary `unaccent` rules
cover diacritics and ligatures used across European names.

## REST Consumers

Android volunteer lookup uses:

```text
GET /api/volunteer/registrations?q=...&event_id=...&order_category=...&delivery_state=...&awaiting_check_in=true
GET /api/volunteer/tables/resolve?reference=Table%2012
GET /api/volunteer/table-orders?table_reference=Table%2012
```

The endpoint returns at most 20 rows unless a bounded `limit` is supplied.
Results omit email, phone, address, and identity fields.

The PWA admin person picker uses:

```text
GET /api/people?q=...&active=true
GET /api/registrations?q=...
```

This admin-only endpoint uses the same person-name and email ranking while
retaining deterministic matching for admin-only fields. The admin registration
table (`RegistrationList`) is genuinely server-paginated: text search, status,
edition, edition type/category, event, table, person, and event-date filters,
plus column sorting (`sort`/`sort_dir`), are all sent as query params and only
one page of matching rows is ever fetched — the table no longer filters a
locally held snapshot.

Unlike the volunteer endpoint above, `GET /api/registrations` defaults to 50
rows per page (an explicit `limit`, up to 1000, overrides it) whether or not
`q` is set, and returns a `{items, total, limit, page}` envelope rather than
a bare array — `total` lets a client tell when a page was truncated instead
of rendering a partial result as if it were complete.

Working-set consumers read the complete active edition only through
`fetchAllRegistrations`; historical floor-plan occupancy loads only its selected
event. List status/category/date facets and the sidebar badge use server totals
with `limit=1`, while cross-edition attendance and financial aggregates use
`GET /api/editions/stats`. They do not load the entire registration history.
See the [registration scope decision](../decisions/tanstack-db.md#registration-scope-and-shared-table-1182-2026-10-07).

## MCP Consumers

- `find_guest(name?, email?)` uses the shared PostgreSQL-backed person ranking
  and returns bounded registration references for follow-up order reads.
- `resolve_table_reference(reference)` resolves a visible table label without
  fuzzy numeric matching.
- `get_table_order_summary(table_id?, table_reference?)` accepts a visible
  reference and returns candidates instead of auto-selecting ambiguous matches.

## Count Semantics

The counts that several interfaces report come from
`backend/app/services/attendance_summary.py`. `backend/tests/mcp/test_mcp_http_parity.py`
compares them over HTTP and MCP on one synthetic edition.

| Interface | Scope | Counts |
|---|---|---|
| `GET /api/events/checkin-stats` (volunteer) | One edition, or all | Guests per event: expected and checked in |
| `GET /api/registrations/stats` (admin) | All editions | Guests per event as above. The list facets (`all`, `festival`, `active`, ...) count registrations, canceled ones included, because the list shows them |
| `GET /api/editions/stats` (admin) | Each edition | Registrations, guests, guests checked in, and money |
| MCP `get_check_in_summary` (volunteer) | One edition, by default the current festival | `total_guests`, `checked_in`, `not_checked_in` and `events` count guests; `*_registrations` and `straps_issued` count registrations |
| MCP `get_champagne_delivery_summary` (volunteer) | One edition, by default the current festival | Order lines and bottles in the category `champagne` |
| MCP `get_undelivered_champagne_by_table` (volunteer) | One edition, by default the current festival | Undelivered lines and bottles per table |
| MCP `get_table_seating` (volunteer) | One table, or the current festival | Per table: `guest_count` counts guests, `checked_in_count` counts registrations |

- Unless the table says otherwise, a canceled registration counts nowhere, also not
  its undelivered order lines. Pending and confirmed registrations both count.
- A strap is recorded once per registration, not per guest.
- A line is delivered when its delivered quantity equals the ordered quantity.

Intended differences:

- HTTP has no aggregated delivery endpoint; clients read the order lines.
- `get_undelivered_champagne_by_table` leaves out registrations without a table and
  lists a registration with several tables under its first table only.
- Reads of one registration, and the lists of registrations, include canceled ones and
  return `status`.
- MCP `check_in` needs the `admin` role and uses the admin registration update. The
  volunteer HTTP check-in does the same transition, live event and retry handling, but
  its audit details name the source (`volunteer_search`) instead of the new value.
