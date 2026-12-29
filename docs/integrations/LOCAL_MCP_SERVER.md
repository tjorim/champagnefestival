# Local MCP Server — Champagnefestival

The Champagnefestival backend ships a [Model Context Protocol (MCP)](https://modelcontextprotocol.io/) server built with [FastMCP v4](https://gofastmcp.com/).

It exposes operational tools that allow desktop agents (Claude Desktop, Codex CLI, etc.) to answer event-day questions:

- Who sits where?
- What did this guest or table order?
- Which champagne orders are already delivered?
- Which tables still have undelivered champagne?
- How many guests are checked in?

Admins additionally get full write/management parity with the admin REST API — editions,
events, venues, rooms, table types, tables, layouts, areas, FAQ, announcements, the central
composer, policies, signage, the waitlist queue, settings, organizations, people, members,
volunteers, registrations, and read access to the audit trail. See
[Admin write/management tools](#admin-writemanagement-tools) below.

---

## Prerequisites

- Python 3.15+
- [`uv`](https://docs.astral.sh/uv/) (recommended) or pip
- A running PostgreSQL database with the Champagnefestival schema
- Environment variables (copy `backend/.env.example` → `backend/.env` and fill in at minimum `DATABASE_URL`)

---

## Running the MCP server locally (stdio transport)

The stdio transport is designed for **local desktop agents** such as Claude Desktop or the Codex CLI. No HTTP server is started; the agent communicates with the MCP server over stdin/stdout.

```bash
cd backend
uv run python -m app.mcp.server
```

This starts the MCP server in stdio mode without authentication enforcement. All unauthenticated tool calls resolve to the `public` role (edition/event/venue overview only). Call the `whoami` tool at any time to check which role a session is currently resolving to.

To run as a specific role (e.g., `volunteer`) in local development against a real backend, the two supported credential types are:

- **A Keycloak-issued JWT** — obtain a token from your local/dev Keycloak realm (or use `DEV_AUTH_BYPASS_TOKEN` when `ENVIRONMENT=development`, see the backend README) with the appropriate `realm_access.roles` claim, and pass it as the bearer token when connecting over the HTTP transport (see [HTTP transport](#http-transport-with-keycloak--managed-integration-client-auth) below). Stdio mode has no bearer token to attach, so this only applies to the HTTP transport. `DEV_AUTH_BYPASS_TOKEN` is accepted only when `ENVIRONMENT=development`; startup refuses any configuration using this token in all other environments (see `app.core.config.Settings.validate_production_no_dev_bypass`).
- **A managed integration-client key** — create one via the admin API/MCP tools (`create_integration_client`, admin-only) and use the raw key it returns as the bearer token over the HTTP transport. See [Managed integration clients](#managed-integration-clients) below.

---

## Available tools

| Tool | Auth required | Description |
|------|---------------|-------------|
| `whoami` | public | Resolved identity for the current session: auth source (`keycloak`/`integration`/`none`), subject, and effective role. Never returns token material. |
| `get_current_edition` | public | Current festival edition that is on now or next upcoming |
| `list_editions` | public | Past and upcoming festival editions for historical discovery |
| `get_event_schedule` | public | Event schedule for an edition |
| `get_venue_plan_summary` | public | Room names for a venue (no table counts or other numbers) |
| `find_stand` | public | Stand label, room and day per organization with a stand ("where is Bollinger?"); no tables or guests; only during the festival (+7 days) |
| `find_guest` | volunteer+ | Search guests by name or email |
| `get_guest_registration` | volunteer+ | Registration details for a specific booking |
| `get_table_seating` | volunteer+ | Who is seated at which table |
| `resolve_table_reference` | volunteer+ | Resolve a visible table number, name, or label |
| `get_table_order_summary` | volunteer+ | All orders for a table ID or visible reference |
| `get_guest_order_status` | volunteer+ | Order and delivery status for one registration |
| `get_champagne_delivery_summary` | volunteer+ | Champagne delivery stats across the edition, without canceled registrations |
| `get_undelivered_champagne_by_table` | volunteer+ | Tables with pending champagne deliveries |
| `get_check_in_summary` | volunteer+ | Guests and registrations checked in and still expected, straps issued, and guests per event; without canceled registrations |

### Admin write/management tools

Full write parity with the admin REST API, implemented in `backend/app/mcp/admin/` — one
module per resource, each mirroring its REST router's validation, cascade guards, and
audit trail. Every mutation writes an `AuditEntry` via the same `write_audit_entry` path
the REST admin routes use (readable back via `list_audit_entries`), so the audit log is
complete regardless of which surface made the change. All are `admin`-only except
`get_settings`, which is public (mirroring `GET /api/settings`).

| Resource | Tools |
|----------|-------|
| Editions | `create_edition`, `get_edition`, `update_edition`, `delete_edition` |
| Events | `create_event`, `get_event`, `update_event`, `delete_event` |
| Venues | `create_venue`, `list_venues`, `get_venue`, `update_venue`, `archive_venue`, `restore_venue`, `delete_venue` |
| Rooms | `create_room`, `list_rooms` (`venue_id` filter), `get_room`, `update_room`, `archive_room`, `restore_room`, `delete_room` |
| Table types | `create_table_type`, `list_table_types`, `get_table_type`, `update_table_type`, `archive_table_type`, `restore_table_type`, `delete_table_type` |
| Tables | `create_table`, `list_tables` (`layout_id` filter), `get_table`, `update_table`, `delete_table` |
| Layouts | `create_layout`, `copy_layout`, `list_layouts` (`edition_id`/`room_id` filters), `get_layout` (`include_tables` to also return its tables/areas), `delete_layout` |
| Areas | `create_area`, `list_areas` (`layout_id` filter), `get_area`, `update_area`, `delete_area` |
| FAQ | `create_faq_item`, `list_faq_items`, `update_faq_item`, `delete_faq_item`, `reorder_faq_items` |
| News ("In the news") | `list_news_items`, `create_news_item` (starts unpublished; `url` must be `http(s)`), `update_news_item` (`published` publishes or unpublishes), `delete_news_item` (also removes the image file; images are uploaded in the admin UI) |
| Press kit | `list_press_kit_items`, `create_press_kit_item` (starts unpublished, without a file), `update_press_kit_item` (`published` publishes or unpublishes; publishing needs a file), `reorder_press_kit_items` (the complete list), `delete_press_kit_item` (also removes the file; files are uploaded in the admin UI) |
| Photo albums | `list_photo_albums` (`edition_id` filter), `get_photo_album` (with its photos), `create_photo_album` (starts unpublished, without photos), `update_photo_album` (`published` publishes or unpublishes; publishing needs a photo), `delete_photo_album`, `update_album_photo` (alt texts and captions), `reorder_album_photos` (the complete list; the first photo is the cover), `delete_album_photo` (deleting also removes the files; photos are uploaded in the admin UI) |
| Announcements | `list_announcements`, `create_announcement`, `update_announcement` (`published` publishes or unpublishes; `clear_starts_at`/`clear_ends_at`/`clear_link_url`), `reorder_announcements`, `delete_announcement` |
| Composer | `list_composed_messages`, `get_composed_message`, `create_composed_message` (always a draft), `update_composed_message` (drafts only), `schedule_composed_message` (sends to visitors; omit `scheduled_at` to send now) |
| Policies | `list_policies`, `get_policy`, `preview_policy_markdown`, `create_policy_draft` (`source_version_number` seeds a rollback), `update_policy_draft`, `discard_policy_draft`, `publish_policy_draft` |
| Signage | `list_`/`get_`/`create_`/`update_`/`delete_` `signage_channel`, `signage_template` and `signage_slide` (`list_` uses the plural), `reorder_signage_slides`, `get_signage_playlist`, `preview_signage_playlist`. Image uploads stay in the admin UI, so image backgrounds, layers and slides can only reference an image uploaded there. |
| Signage video | `get_signage_video_capability`, `list_signage_video_exports`, `get_signage_video_export`, `cancel_signage_video_export` (your own jobs only; creating, uploading and downloading an export stays in the admin UI) |
| Waitlist | `list_waitlist_entries` (`product_id`/`event_id` filters), `mark_waitlist_entry_handled`, `delete_waitlist_entry` (visitors join through the public form only) |
| Volunteer poll (yes/no, meals, single choice, free text and rating) | `create_poll_question` (`kind` `yes_no`, `meals`, `single_choice`, `free_text` or `rating`), `list_poll_questions`, `update_poll_question` (`closes_at` or `reopen`, per question), `delete_poll_question` (`confirm_answers` when volunteers answered), `reorder_poll_questions`, `copy_poll_questions`, `create_poll_option` (meals and single-choice questions), `list_poll_options` (`question_id`/`edition_id`/`locale`), `update_poll_option`, `delete_poll_option` (`confirm_selections` when volunteers picked it), `reorder_poll_options`, `list_poll_orders` (who answered what, with names and notes), `set_volunteer_poll_order` (replace a volunteer's meal picks, yes/no attendance, `choices` (`question_id`, `option_id`), `texts` (`question_id`, `text`, at most 500 characters), `ratings` (`question_id`, `rating`, integer 1–5) and note, also after a question closed with `confirm_closed`) |
| Settings | `get_settings` (public), `set_maintenance_mode` |
| Organizations | `create_organization`, `get_organization`, `list_organizations`, `update_organization`, `archive_organization`, `restore_organization`, `delete_organization` |
| People | `create_person`, `get_person`, `update_person`, `delete_person`, `merge_people` |
| Members | `create_member`, `get_member`, `list_members`, `update_member`, `deactivate_member`, `reactivate_member` |
| Volunteers | `create_volunteer`, `get_volunteer`, `list_volunteers`, `update_volunteer`, `deactivate_volunteer`, `reactivate_volunteer` |
| Registrations | `list_registrations` (`edition_id`/`event_id`/`status`/`payment_status`/`checked_in`/`q` filters, paginated), `create_registration`, `update_registration`, `delete_registration` |
| Audit trail | `list_audit_entries`, `list_audit_resource_types` |
| Integration clients | `create_integration_client`, `list_integration_clients`, `revoke_integration_client`, `rotate_integration_client` |

A table's/area's `x`/`y`/`rotation` fields follow a documented coordinate contract
(percentage of the layout's rendered canvas, top-left origin, clockwise degrees) shared
by REST, MCP, and the web admin editor — see
[`docs/floor-plan-coordinates.md`](../floor-plan-coordinates.md).

Partial updates follow one convention throughout: an omitted keyword argument (`None`)
leaves that field unchanged. Nullable fields with no natural "clear" value (an id, not
free text) expose a sibling `clear_<field>: bool = False` parameter instead — e.g.
`update_registration(..., clear_table=True)` unassigns a table. See the docstrings on
`backend/app/mcp/admin/__init__.py` and each tool for specifics.

### Role tiers

| Role | Access |
|------|--------|
| **admin** | Full operational detail, all read tools, and all write/management tools |
| **volunteer** | Event-day operational tools; name and contact info but not sensitive fields |
| **public** | No PII; edition, event, and venue overview only, plus `get_settings` |

Roles are read from the `realm_access.roles` claim in the bearer JWT.

---

## Client configuration

### Claude Desktop

Add this to your `claude_desktop_config.json` (typically `~/Library/Application Support/Claude/claude_desktop_config.json` on macOS):

```json
{
  "mcpServers": {
    "champagne-festival": {
      "command": "uv",
      "args": [
        "--directory",
        "/absolute/path/to/champagnefestival/backend",
        "run",
        "python",
        "-m",
        "app.mcp.server"
      ],
      "env": {
        "DATABASE_URL": "postgresql+asyncpg://postgres:postgres@localhost:5432/champagne"
      }
    }
  }
}
```

Replace `/absolute/path/to/champagnefestival/backend` with the actual path on your machine.

### Codex CLI

Create or update your Codex MCP configuration (typically `~/.codex/config.toml`):

```toml
[[mcp_servers]]
name = "champagne-festival"
command = ["uv", "--directory", "/absolute/path/to/champagnefestival/backend", "run", "python", "-m", "app.mcp.server"]
env = { DATABASE_URL = "postgresql+asyncpg://postgres:postgres@localhost:5432/champagne" }
```

---

## HTTP transport with Keycloak + managed integration-client auth

For production use or when running as a network-accessible service, set the following environment variables:

| Variable | Description |
|----------|-------------|
| `OIDC_ISSUER_URL` | Keycloak realm URL, e.g. `https://auth.example.com/realms/myrealm` |
| `MCP_RESOURCE_URL` | Canonical public URL of this MCP server, trailing slash required, e.g. `https://champagnefestival.be/mcp/` |
| `DATABASE_URL` | PostgreSQL connection string |

There is no separate `app.mcp_http` module — the MCP server is mounted directly inside the
main FastAPI app (`app.main:app`) at the `/mcp` path (see `backend/app/main.py`). Run it with
the same command you'd use for the REST API:

```bash
cd backend
uv run uvicorn app.main:app --host 0.0.0.0 --port 8001
```

The MCP server is only mounted when `MCP_RESOURCE_URL` is set; `OIDC_ISSUER_URL` is required
whenever `MCP_RESOURCE_URL` is (the app refuses to start otherwise). `MCP_RESOURCE_URL` must be
canonical: HTTP(S), path exactly `/mcp/`, no query, fragment or credentials. It replaces
`MCP_BASE_URL`, which is no longer read; startup fails if only the old variable is set.

OAuth access tokens must carry `MCP_RESOURCE_URL` as their audience. A token minted for the REST API
(`OIDC_AUDIENCE`) does not authenticate MCP, nor the reverse, so web and Android tokens cannot call MCP
tools. The reverse relies on the REST audience check, so startup fails when `MCP_RESOURCE_URL` is set
and `OIDC_AUDIENCE` is empty. Managed integration-client keys are independent of both. After the identity provider starts
issuing the MCP audience, reconnect existing OAuth clients: tokens issued before the cutover are rejected. When both are configured,
`build_keycloak_auth()` (`backend/app/mcp/server.py`) builds a FastMCP `MultiAuth` that
accepts either credential type on the same endpoint:

- a Keycloak-issued JWT (`KeycloakAuthProvider`), or
- a managed integration-client key (`IntegrationKeyTokenVerifier`, see below).

Both resolve through the same role-tier logic (`ChampagneFestivalMcpBackend._resolve_role()`),
so every tool's authorization behaves identically regardless of which credential type made
the call. Bearer JWT roles are read from the `realm_access.roles` claim in the Keycloak-issued token, while managed integration-key roles are supplied as fixed synthesized claims (`{"realm_access": {"roles": [allowed_role]}}` and `auth_source: "integration"`) by `IntegrationKeyTokenVerifier`.

### Read and write scopes

Two OAuth scopes narrow what a Keycloak token may do; roles still apply on top:

| Scope | Grants |
| --- | --- |
| `champagnefestival:mcp:read` | Tools with effect `read` |
| `champagnefestival:mcp:write` | Every tool, reads included |

The check follows the tool's effect in `app/mcp/capabilities.py` and applies to listing, `search_tools` and calls, also
through `call_tool`. A token with neither scope gets 403 `insufficient_scope`. An integration key carries both: its role
is its limit.

The Champagnefestival realm issues both scopes by default (tjorim/apps#412). Tokens from before that carry neither, so
reconnect an assistant that gets the 403; `whoami` then lists both under `scopes`.

### Conflict-safe writes

Every tool that changes or deletes an existing record, and `create_payment_transaction`, requires `expected_revision`: the
`revision` the matching read returned. It is an opaque hash of the record's content (`app/services/record_revision.py`),
including the rows that go with it, for example an edition's lineup and events, a layout's tables, areas and allocations,
a booking's order and allocations, a poll question's options and answers, an album's photos. The service compares it under
the row lock. When it is stale, nothing is written and the tool returns:

```json
{"outcome": "revision_conflict", "message": "Nothing was changed: ...", "current": {"id": "...", "revision": "..."}}
```

Where the revision is not simply that of the record:

- Policy drafts: the `revision` of the draft in the `versions` of `get_policy`. Publishing needs it too, as does
  `schedule_composed_message`, so that only the text that was read goes out.
- `merge_people` takes one for each person: `expected_revision` and `expected_duplicate_revision`.
- `set_volunteer_poll_order`: the volunteer's `revision` in `list_poll_orders`.
- `save_stamp_card_type` needs it only with a `type_id`, when it replaces a type.
- A signage channel's `revision` is this hash, not the counter that the HTTP API calls `revision`.

Tools without a revision either change nothing when repeated (`check_in`, archive and restore, activate and deactivate,
single switches) or only change the order of records that must all be named (`reorder_*`). The HTTP routes do not check a
revision.

### Rate limits

Each caller (the token's subject) may send 4 MCP requests per second with bursts up to 240, unless `RATE_LIMIT_ENABLED`
is off. A call through `call_tool` counts as two. An integration key also keeps its own limit per minute.

### Managed integration clients

For long-running automation (e.g. a Home Assistant integration or a scheduled script) that
shouldn't depend on a Keycloak service account, an admin can issue a database-backed
integration-client credential instead. Each credential:

- is scoped to exactly one role tier (`admin` or `volunteer`), fixed at creation and never
  more privileged than the creating admin's own tier;
- is shown as a raw key exactly once, at creation or rotation time — only its SHA-256 hash
  is stored afterward;
- is rate-limited per minute (configurable per client, default 120/minute);
- can be listed, revoked, or rotated at any time;
- is recorded as the audit-trail actor (`integration:<client_id>`) for every mutation it makes.

Create one via the REST API (admin bearer token required):

```bash
curl -X POST https://champagnefestival.example/api/integration-clients \
  -H "Authorization: Bearer <admin-jwt>" \
  -H "Content-Type: application/json" \
  -d '{"name": "Home Assistant", "allowed_role": "volunteer", "rate_limit_per_minute": 60}'
```

The response includes the one-time `key` — save it immediately, it cannot be retrieved
again. Use it as the bearer token when connecting to `/mcp`:

```bash
curl https://champagnefestival.example/mcp \
  -H "Authorization: Bearer cfic_<the-returned-key>" \
  ...
```

Or the equivalent MCP tools (`create_integration_client`, `list_integration_clients`,
`revoke_integration_client`, `rotate_integration_client`) from an already-authenticated
admin session. Call `whoami` from the new session to confirm `auth_source: "integration"`
and the expected `role`.

### Capabilities manifest

`GET /api/mcp/capabilities` returns whether the MCP server is mounted and, when it is, the
live registered tool list with each tool's side-effect classification and access policy —
generated directly from the running server's tool registration
(`app.mcp.capabilities.get_mcp_capabilities`), so it cannot drift from what's actually callable
(example below is abbreviated — the live response includes all registered tools).

The manifest follows the shared MCP capability contract (`contract_version: 1`, tracked in
[tjorim/apps#229](https://github.com/tjorim/apps/issues/229)) used by all four apps. Each tool has:

- `name`
- `effect` — `read` or `write`. This is the same classification advertised to MCP clients as the
  standard tool annotations (`readOnlyHint` is `true` exactly for `read` tools; `openWorldHint`
  is always `false`). Write tools are `destructiveHint: false` only for `create_*`, `copy_*` and
  `bulk_create_*`; every other write, including updates, deletes and unknown future tools, is
  treated as destructive.
- `requires_confirmation` — always `false` here; no tool has a server-side confirmation step.
- `access` — app-specific policy. Champagnefestival reports `{"role": "public" | "volunteer" | "admin"}`.

`search_tools` results use the same `access` shape (`{"role": ...}`) next to `effect` and `requires_confirmation`. The former
flat `required_role` key has been removed from both the manifest and the search results; read
`access.role` instead.

```json
{
  "contract_version": 1,
  "enabled": true,
  "mount_path": "/mcp",
  "version": "2026.8.1",
  "tools": [
    {"name": "whoami", "effect": "read", "requires_confirmation": false, "access": {"role": "public"}},
    {"name": "create_venue", "effect": "write", "requires_confirmation": false, "access": {"role": "admin"}}
    // ... additional tools omitted for brevity
  ],
  "resources": [],
  "prompts": []
}
```

---

### Tool failures

Every failed tool call reaches the agent as a tool error it can act on (`app/mcp/middleware.py`):

| Failure | What the agent sees |
| --- | --- |
| Unknown tool, or one outside the caller's role or scopes (direct or via `call_tool`) | `Unknown tool 'x'. Use search_tools …` — the same text either way, so a restricted tool's existence is not revealed |
| Invalid arguments | `Invalid arguments for 'x': field: reason …` — field paths and constraint messages only, never the submitted values |
| Domain error (`MCPToolError`) | The sanitized message, unchanged |
| Anything unexpected | `Tool 'x' failed unexpectedly (ExceptionType) … request id <id>` — no exception details |

The request id is logged with the traceback (unexpected errors) or the failing field paths
(validation errors), so an operator can find the cause from the id alone. `whoami` and
`get_current_edition` are listed directly; everything else is discovered with `search_tools`.

## Delivery state note

Champagne delivery is currently tracked per order **line** (a boolean `delivered` flag), not per individual bottle. The delivery tools report:

- `delivered_lines` — number of order lines fully marked as delivered
- `pending_lines` — number of order lines not yet delivered
- `ordered_quantity` / `delivered_quantity` / `pending_quantity` — total bottle counts based on line quantity (assumes all-or-nothing per line)

Partial delivery tracking (e.g., 4 of 6 bottles delivered on a single line) is planned in [issue #435](https://github.com/tjorim/champagnefestival/issues/435).

---

## Development

### Running the test suite

```bash
cd backend
# Start a PostgreSQL test database (if not already running)
docker compose up db -d

uv run pytest tests/mcp/test_mcp_server.py -v
```

`tests/mcp/test_mcp_server.py` (role resolution, tool registration, and the read-only tools)
uses mocked database sessions and does not require a running PostgreSQL instance.

`tests/test_mcp_admin_*.py` (one file per `app/mcp/admin/` module) exercise the admin
write tools against a real database, same as the REST router tests — set
`TEST_DATABASE_URL` (see the backend README) and run:

```bash
uv run pytest tests/mcp/admin/test_mcp_admin_venues.py tests/mcp/admin/test_mcp_admin_registrations.py -v
```

### Adding new tools

**Read-only tools:**
1. Add a method to the mixin of its domain in `backend/app/mcp/tools/` (`public.py` or `event_day.py`; they extend
   `ChampagneFestivalMcpBackend` in `backend/app/mcp/server.py`).
2. Register it with `register_tool(backend.your_new_method)` in `create_mcp_server()`.
3. Add unit tests in `backend/tests/mcp/test_mcp_public_tools.py` or `test_mcp_event_day_tools.py`.

**Admin write tools:**
1. Add the implementation to the relevant module under `backend/app/mcp/admin/` (or a new
   module, for a resource not yet covered), reusing the REST router's Pydantic schemas
   (via `validate_with_schema`) and private helper functions rather than re-deriving their
   validation/business logic — see `backend/app/mcp/admin/__init__.py` for the module-wide
   conventions and `venues.py` for a worked example.
2. Add a thin method to the matching domain mixin in `backend/app/mcp/tools/` (for example
   `venue.py`) that calls `self._require_admin()` (or leaves it out, for a REST endpoint with no auth
   dependency, like `get_settings`) and delegates to it with `self._actor()`.
3. Register it with `register_tool(backend.your_new_method)` in `create_mcp_server()` (`backend/app/mcp/server.py`).
4. Add tests in `backend/tests/test_mcp_admin_<module>.py` against a real database, and a
   role-gating/delegation spot-check in `backend/tests/mcp/test_mcp_server.py`'s
   `TestAdminToolWiring`.

Visitor order questions are configured per event through admin REST
`PUT /api/events/{event_id}/order-questions` and the event editor's **Order questions** panel.
They support single choice, free text (500 characters) and rating (1–5), once per order.
MCP `create_registration` and `update_registration` accept optional `order_answers` entries with
`question_id` and one of `option_id`, `text` or `rating`. Updating with an omitted/null list preserves answers;
`[]` clears them and a provided list replaces them. Used question definitions are preserved, and an admin
can correct answers even after a question is deactivated. This information never changes product prices or stock.
