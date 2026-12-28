# Champagnefestival — Backend

FastAPI + PostgreSQL backend for the VIP reservation and check-in system.
Designed to run on a shared VPS alongside the [worktime](https://github.com/tjorim/worktime) backend.

---

## User stories

The table below tracks each user story against its current implementation status.

| #   | Role      | Story                                                     | Status                                                                                                                                                             |
| --- | --------- | --------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 1   | Visitor   | Get a quick overview and information about the festival   | ✅ Frontend website                                                                                                                                                |
| 2   | Visitor   | Register for special events (VIP, breakfast, …)           | ✅ `RegistrationModal` + `POST /api/registrations`                                                                                                                  |
| 3   | Manager   | Overview of all registered guests                         | ✅ Admin dashboard + `GET /api/registrations`                                                                                                                       |
| 4   | Manager   | Approve, edit, or cancel registrations                    | ✅ `PUT /api/registrations/{id}` (status, notes, pre-orders)                                                                                                        |
| 5   | Visitor   | Overview of own orders across all editions                | ✅ `POST /api/registrations/my/request` + `POST /api/registrations/my/access`                                                                                        |
| 6   | Visitor   | Show personal QR code / order identifier                  | ✅ Short-lived access links are delivered by e-mail via `POST /api/registrations/my/request`                                                                         |
| 7   | Manager   | Create / move / delete tables on the floor plan           | ✅ Hall Layout tab + `POST/PUT/DELETE /api/tables/{id}`                                                                                                            |
| 8   | Manager   | Assign guests (and their orders) to tables                | ✅ `PUT /api/registrations/{id}` (`table_id`)                                                                                                                       |
| 9   | Manager   | Mark orders as (partially) paid                           | ✅ `PUT /api/registrations/{id}` (`payment_status`)                                                                                                                 |
| 10  | Volunteer | Scan a visitor's QR or search for them to see their order | ✅ QR scan → `POST /api/check-in/{id}/lookup`; name/e-mail search via `GET /api/registrations?q=`                                                                   |
| 11  | Volunteer | Look up guests by name or table; see remaining items      | ✅ `GET /api/registrations?q=name` and `?table_id=`; delivered items tracked per `OrderItem.delivered`                                                              |
| 12  | Manager   | Keep volunteer attendance + insurance identity records    | ✅ Admin CRUD via `/api/volunteers` (stored as people with role `volunteer`; includes name, address, first/last help day, NISS, eID document number)               |
| 13  | Manager   | Manage all person types using role tags + overlaps        | ✅ Admin CRUD via `/api/people` with roles such as chairwoman, treasurer, volunteer, member, festival-visitor; one person can have multiple roles                  |
| 15  | Manager   | Quickly manage members                                    | ✅ Create/update/remove-role via `/api/members`; browse/search via `/api/people?role=member`                                                                            |
| 14  | Manager   | Group returning attendees by registration history         | ✅ `GET /api/people/{id}/registrations` groups all registrations for that person (linked by person + e-mail)                                                       |

---

**Reservation access strategy:** confirmation e-mails should contain the guest's reservation details directly. Any link back into the site should be a freshly issued, short-lived access link rather than a permanent bearer token.

---

## Architecture

```text
Static frontend (Vite build / CDN / VPS)
        │
        │  HTTPS API calls
        ▼
   VPS (shared with worktime)
   ┌─────────────────────────────────┐
   │  nginx (reverse proxy, TLS)     │
   │    /api/* → champagne:8000      │
   │    /worktime/* → worktime:8001  │
   └─────────────────────────────────┘
        │
   ┌────▼────────────────────────────┐
   │  FastAPI (uvicorn / Docker)     │
   │  PostgreSQL (asyncpg)           │
   └─────────────────────────────────┘
```

### Source layout

`app/` has `main.py` (app assembly) and one folder per layer: `routers/` (HTTP), `services/` (business logic, incl.
`services/live/` and the outbox worker), `schemas/` (Pydantic, one module per domain), `models/` (SQLAlchemy, one module
per domain), `core/` (settings, auth, limits, observability), `db/` (engine, session, SQLite compatibility), `mcp/` (the
MCP server and tools) and `middleware/`. `python -m app.services.worker`, `python -m app.services.maintenance` and
`python -m app.mcp.server` start the worker, the housekeeping command and the stdio MCP server. The full tree and the dependency rules are in
[`docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md#backend-backendapp).

---

## Setup

```bash
cd backend

# 1. Start PostgreSQL (from repo root; optional — SQLite works for development and tests)
docker compose up db -d

# 2. Install dependencies (creates .venv automatically)
uv sync

# 3. Configure environment
cp .env.example .env
# Edit .env — DATABASE_URL and OIDC_ISSUER_URL are the ones you'll usually need;
# admin endpoints return 401 until OIDC_ISSUER_URL is set
```

---

## Run

```bash
uv run alembic upgrade head          # apply database migrations (see "Migrations")
uv run uvicorn app.main:app --reload # start the development server
```

The interactive API docs are available at <http://localhost:8000/docs>.

---

## Test

```bash
uv run pytest          # SQLite by default
uv run pytest --cov    # what CI runs: fails below the `fail_under` coverage floor in pyproject.toml
```

Tests live in `tests/` and mirror `app/` (`tests/routers`, `services`, `core`, `db`, `middleware`, `schemas`, `mcp`);
tests that span several domains and the migration tests stay at the top. They run on a throwaway SQLite file by default,
so they need no container. CI also runs them on
PostgreSQL, the production database. To do the same locally, create a separate test database:

```bash
psql -h localhost -p 5432 -U postgres -c "CREATE DATABASE test_champagne;"
export TEST_DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/test_champagne
```

Tests that exercise PostgreSQL behaviour (concurrent sessions, the Alembic migrations, the ledger
trigger, LISTEN reconnects) are marked `requires_postgres` and skip on SQLite.

---

## Lint and type-check

The project uses the [Astral](https://astral.sh) toolchain for linting, formatting, and type checking.

```bash
# Lint
uv run ruff check .

# Format (check only)
uv run ruff format --check .

# Format (apply)
uv run ruff format .

# Type check
uv run ty check .
```

---

## Migrations

```bash
uv run alembic upgrade head                       # apply
uv run alembic revision --autogenerate -m "..."   # create a revision after a model change
uv run alembic check                              # fail when the models and migrations disagree (CI runs this)
```

Only SQLAlchemy model/table changes require a new Alembic revision. API-only changes do not need a
migration by themselves, but removing or replacing persisted volunteer fields such as
`people.first_help_day` / `people.last_help_day` would require one.

---

## API contract

The response models are the source of truth for the frontend's API types: `frontend/openapi.json` is generated from
them (`uv run python -m app.openapi_export`, normally via `pnpm api:generate` in `frontend/`) and
`test_openapi_snapshot` fails when it is stale. See "API contract" in the root [AGENTS.md](../AGENTS.md).

---

## Deployment on VPS

### Option A — Docker (recommended)

```bash
# Build image
docker build -t champagne-backend .

# Run migrations first (before the API container starts serving traffic).
# Use a one-off container so the API is not exposed until the schema is ready.
docker run --rm \
  --env-file /etc/champagne/.env \
  champagne-backend \
  alembic upgrade head

# Start the API container
docker run -d \
  --name champagne-backend \
  --restart unless-stopped \
  -p 127.0.0.1:8000:8000 \
  --env-file /etc/champagne/.env \
  champagne-backend
```

### Option B — systemd service

```bash
# Install uv (if not already installed)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install dependencies into a virtualenv
cd /opt/champagne/backend
uv sync --no-dev

# Create /etc/systemd/system/champagne.service:
# [Unit]
# Description=Champagnefestival API
# Wants=network-online.target
# After=network-online.target
#
# [Service]
# User=champagne
# WorkingDirectory=/opt/champagne/backend
# EnvironmentFile=/etc/champagne/.env
# ExecStartPre=/opt/champagne/backend/.venv/bin/alembic upgrade head
# ExecStart=/opt/champagne/backend/.venv/bin/uvicorn app.main:app \
#     --host 192.168.1.10 --port 8000 --workers 1 --no-proxy-headers
# Restart=always
# RestartSec=5
#
# [Install]
# WantedBy=multi-user.target

systemctl enable --now champagne
```

`192.168.1.10` stands for a private address of this host; read
[The address between nginx and the API](#the-address-between-nginx-and-the-api-option-b) and close the port before
starting the service.

### nginx reverse proxy snippet

```nginx
location /api/ {
    proxy_pass         http://127.0.0.1:8000;      # Option B: http://192.168.1.10:8000
    proxy_set_header   Host $host;
    proxy_set_header   X-Real-IP $remote_addr;
    proxy_set_header   X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header   X-Forwarded-Proto $scheme;
}
```

Set `RATE_LIMIT_TRUSTED_PROXY_IP` to the address the API sees nginx connect from, or every visitor shares one
rate limit bucket and the API's redirects use `http`: the host's private address with the systemd service (Option B,
below), and the Docker network's gateway (as shown by `docker network inspect bridge`) when nginx on the host reaches
the container of Option A.

### The address between nginx and the API (Option B)

A loopback address cannot be the trusted proxy: `RATE_LIMIT_TRUSTED_PROXY_IP=127.0.0.1` (or any `127.x`, `::1` or an
IPv4-mapped form) stops the API at startup. With nginx and the API on one host, let them talk over a private address of
that host instead:

1. Pick a private IPv4 address of the host (`10.x`, `172.16.x`–`172.31.x` or `192.168.x`; `ip -brief address` lists
   them) that does not change: a static address or a DHCP reservation.
2. Use that one address in all three places: `--host` in the service, `proxy_pass` in nginx and
   `RATE_LIMIT_TRUSTED_PROXY_IP` in `/etc/champagne/.env`. A connection from a host to its own address comes from that
   same address, so it is the peer the API sees.
3. Keep other machines away from the port. They can reach an API that listens on this address, so drop whatever does
   not come from the host itself (traffic from the host to its own address arrives on `lo`). With nftables, add this to
   `/etc/nftables.conf` and run `systemctl enable nftables && systemctl restart nftables`:

   ```nft
   table inet champagne {
     chain input {
       type filter hook input priority filter; policy accept;
       iifname != "lo" tcp dport 8000 drop
     }
   }
   ```

   Loading the stock `/etc/nftables.conf` starts with `flush ruleset`, which removes rules another tool added. On a
   host that already runs a firewall manager such as `ufw`, use that instead: deny incoming traffic by default (`lo`
   stays open) and add no rule for port 8000.
4. Check from another machine that `curl -m 5 http://192.168.1.10:8000/api/health` gets no answer.

Every process on the host connects from that address too and can therefore set the two headers, so do not run
untrusted software or give untrusted users a shell on it.

An installation that used `127.0.0.1` has to change all three places and close the port in the same step.

---

## Environment variables

| Variable           | Required | Default                                                | Description                                                          |
| ------------------ | -------- | ------------------------------------------------------ | -------------------------------------------------------------------- |
| `ENVIRONMENT`      | no       | `development`                                          | `development` or `production` — gates startup safety checks          |
| `DATABASE_URL`     | no       | `postgresql+asyncpg://localhost/champagne`             | Async SQLAlchemy URL. Local-dev override — takes precedence over `DB_HOST`/`DB_PORT`/`DB_NAME`/`DB_USER`/`DB_PASSWORD_FILE` below |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` | no | `""` | Split connection parts, combined with `DB_PASSWORD_FILE` to build `DATABASE_URL` without a plaintext password |
| `DB_PASSWORD_FILE` | no       | `""`                                                   | Path to a file (e.g. a Docker secret) containing the DB password     |
| `OIDC_ISSUER_URL`  | yes in production | `""`                                          | OIDC provider base URL (e.g. Keycloak/authentik); admin endpoints return 401 until this is set |
| `OIDC_AUDIENCE`    | no       | `""`                                                   | Expected `aud` claim in the JWT (REST API only); required when `MCP_RESOURCE_URL` is set |
| `MCP_RESOURCE_URL` | no       | `""`                                                   | Canonical public MCP URL ending in `/mcp/`; mounts MCP and is the only audience its OAuth tokens may carry (replaces `MCP_BASE_URL`) |
| `OIDC_JWKS_URI`    | no       | `""`                                                   | JWKS endpoint override; defaults to `{OIDC_ISSUER_URL}/.well-known/jwks.json` |
| `OIDC_ALGORITHMS`  | no       | `RS256`                                                | Comma-separated accepted JWT signing algorithms                      |
| `CORS_ORIGINS`     | no       | `""`                                                   | Comma-separated allowed origins, e.g. `https://champagnefestival.be` |
| `TRUSTED_HOSTS`    | yes in production | `""`                                          | Comma-separated allowed `Host` header values; empty disables Host header validation |
| `RATE_LIMIT_ENABLED` | no     | `true`                                                 | Toggles the general per-IP, per-route limiter; token-gated check-in uses its dedicated policy |
| `RATE_LIMIT_DEFAULT` | no     | `60/minute`                                            | Default rate limit string (see [limits](https://limits.readthedocs.io/en/stable/quickstart.html#rate-limit-string-notation)) |
| `RATE_LIMIT_TRUSTED_PROXY_IP` | behind a proxy | `""` | Private, non-loopback IP address of the one reverse proxy whose `X-Real-IP` header names the visitor and whose `X-Forwarded-Proto` header sets the request scheme; empty keys the limits on the socket peer and keeps the connection's scheme. Run Uvicorn with `--no-proxy-headers` (the backend image does). See [REST rate limiting](docs/RATE_LIMITING.md#client-address-behind-a-proxy) |
| `MIN_FORM_SECONDS` | no       | `3`                                                    | Anti-spam: min seconds to fill the form                              |
| `GUEST_ACCESS_TOKEN_TTL_MINUTES` | no | `30` | TTL in minutes for short-lived guest access tokens used by `/api/registrations/my/request` and `/api/registrations/my/access` |
| `METRICS_HMAC_SECRET` | no    | `""`                                                   | Shared secret for the `X-Metrics-Token` HMAC on `GET /api/metrics`; empty disables the endpoint |
| `SENTRY_DSN`       | no       | `""`                                                   | Sentry DSN for error tracking; empty disables Sentry                 |
| `SENTRY_TRACES_SAMPLE_RATE` | no | `0.0`                                              | Fraction (0.0-1.0) of transactions sampled for Sentry performance monitoring |
| `MEMBER_MAIL_PROVIDER` | no | `disabled` | Only `disabled` is supported; separate from SMTP. See [member-mail foundation](../docs/decisions/1407-member-mail-foundation.md). |
| `SMTP_HOST`        | no       | `""`                                                   | SMTP server used to deliver guest access links and registration confirmations; empty disables delivery |
| `SMTP_PORT`        | no       | `587`                                                  | SMTP port                                                            |
| `SMTP_USER`        | no       | `""`                                                   | SMTP username                                                        |
| `SMTP_PASSWORD`    | no       | `""`                                                   | SMTP password                                                        |
| `SMTP_FROM`        | no       | `""`                                                   | Sender address for transactional e-mails                            |
| `CONTACT_RECIPIENT` | no      | `SMTP_FROM`                                             | Recipient for persisted contact-message notifications               |
| `FRONTEND_URL`      | no       | `http://localhost:5173`                                | Public origin used in transactional check-in links                  |
| `OUTBOX_POLL_SECONDS` | no     | `2`                                                    | Durable worker idle polling interval                                |
| `OUTBOX_LEASE_SECONDS` | no    | `300`                                                  | Durable job claim lease for crash recovery                          |
| `OUTBOX_RETENTION_DAYS` | no   | `90`                                                   | Retention for delivered and terminally failed jobs                  |
| `RECAPTCHA_SECRET` | no       | —                                                      | Google reCAPTCHA secret (planned)                                    |

See `.env.example` for a template.

---

## API reference

> Interactive docs: `GET /docs` (Swagger UI) or `GET /redoc` (ReDoc).

### Authentication

- Admin API endpoints require a valid OIDC Bearer JWT (`Authorization: Bearer <token>`)
  whose `realm_access.roles` claim includes `admin` — see `app/core/auth.py`.
- OIDC authorization/token endpoints are discovered from `GET /api/auth/oidc-config`,
  which the frontend and Android app both call to configure their auth flow.
- Public endpoints (registration creation, check-in) do not require admin auth.

### Endpoints

| Method   | Path                            | Auth           | Description                                                                |
| -------- | ------------------------------- | -------------- | -------------------------------------------------------------------------- |
| `POST`   | `/api/registrations`             | public / optional user | Create a registration; a valid user Bearer token assigns ownership. `503 maintenance_mode` during maintenance, except for admins |
| `GET`    | `/api/registrations`             | admin          | Paginated registration list (`?q=`, `?status=`, `?event_id=`, `?table_id=`, `?person_id=`, `?edition_id=`, `?edition_type=`, `?edition_category=`, `?event_date=`, `?sort=`, `?sort_dir=`, `?limit=`, `?page=`); returns `{items, total, limit, page}` |
| `GET`    | `/api/registrations/export`      | admin          | Export one event's non-cancelled registrations as CSV                       |
| `POST`   | `/api/registrations/my/request`  | public         | E-mail a short-lived visitor access link                                    |
| `POST`   | `/api/registrations/my/access`   | public + token | View visitor registrations using a short-lived secure token                 |
| `GET`    | `/api/me/registrations`          | user           | List owned registrations with guest order and check-in details               |
| `POST`   | `/api/me/registrations/claim`    | user + access token | Claim unowned registrations after email-control proof                    |
| `GET`    | `/api/registrations/{id}`        | admin          | Get registration detail (token included)                                    |
| `PUT`    | `/api/registrations/{id}`        | admin          | Update registration                                                         |
| `DELETE` | `/api/registrations/{id}`        | admin          | Delete registration                                                         |
| `POST`   | `/api/check-in/{id}/lookup`      | public + token | Verify QR token and return guest information                                |
| `POST`   | `/api/check-in/{id}`            | public + token | Mark checked-in, issue strap                                               |
| `POST`   | `/api/contact`                  | public         | Persist a contact submission and notify the configured recipient. `503 maintenance_mode` during maintenance, except for admins |
| `GET`    | `/api/contact`                  | admin          | Paged list (`status`, `q`; `total` spans the filtered inbox), newest first |
| `PUT`    | `/api/contact/{id}/handled`     | admin          | Mark a contact message as handled                                          |
| `GET`    | `/api/settings`                 | public         | Get maintenance mode and public contact settings                           |
| `PUT`    | `/api/settings`                 | admin          | Update maintenance mode or public contact settings                         |
| `GET`    | `/api/outbox`                   | admin          | Inspect durable delivery jobs, newest first, optionally filtered by state; paged `{items, total, limit, page}` |
| `POST`   | `/api/tables`                   | admin          | Create table                                                               |
| `GET`    | `/api/tables`                   | admin          | List tables                                                                |
| `GET`    | `/api/tables/{id}`              | admin          | Get table                                                                  |
| `PUT`    | `/api/tables/{id}`              | admin          | Update table                                                               |
| `DELETE` | `/api/tables/{id}`              | admin          | Delete table                                                               |
| `GET`    | `/api/content/{key}`            | public         | Get CMS content (producers / sponsors)                                     |
| `PUT`    | `/api/content/{key}`            | admin          | Save CMS content                                                           |
| `POST`   | `/api/volunteers`               | admin          | Create volunteer profile (person with role `volunteer`)                    |
| `GET`    | `/api/volunteers`               | admin          | Paged volunteer list on the [shared list contract](#paged-list-contract) (`?q=`, `?active=`, `?sort=name\|created\|updated`, `?sort_dir=`, `?limit=`, `?page=`); returns `{items, total, limit, page}` |
| `GET`    | `/api/volunteers/export`        | admin          | Stream filtered volunteer insurance CSV (`q`, `active`, `sort`, `sort_dir`; active-only by default, `include_inactive=true` for all)                           |
| `GET`    | `/api/volunteers/{id}`          | admin          | Get volunteer detail                                                       |
| `PUT`    | `/api/volunteers/{id}`          | admin          | Update volunteer profile                                                   |
| `POST`   | `/api/volunteers/{id}/deactivate`      | admin          | End volunteering: retire the `volunteer` role (`retired_roles`) and close open periods today; role, person and periods are kept (repeat is a no-op) |
| `POST`   | `/api/volunteers/{id}/reactivate`       | admin          | Undo `deactivate`: the volunteer role counts as active again (closed periods are not reopened; repeat is a no-op) |
| `POST`   | `/api/members`                  | admin          | Create member (person with role `member`)                                  |
| `GET`    | `/api/members/{id}`             | admin          | Get member detail                                                          |
| `PUT`    | `/api/members/{id}`             | admin          | Update member                                                              |
| `POST`   | `/api/members/{id}/deactivate`          | admin          | End membership: retire the `member` role (`retired_roles`); role, person, other roles and registrations are kept (repeat is a no-op) |
| `POST`   | `/api/members/{id}/reactivate`          | admin          | Undo `deactivate`: the member role counts as active again, opening a new stretch today (repeat is a no-op) |
| `POST`   | `/api/people`                   | admin          | Create person with role tags                                               |
| `GET`    | `/api/people`                   | admin          | Paged people list on the [shared list contract](#paged-list-contract) (`?q=`, `?role=`, `?active=`, `?sort=name\|email\|created\|updated\|registration_count`, `?sort_dir=`, `?limit=`, `?page=`); returns `{items, total, limit, page}` |
| `GET` | `/api/people/counts` | admin | Full-set `{total, active, inactive, by_role}` for the intersection of `q`, `role`, `active`; omit a facet filter to obtain counts for its tabs. Roles are case-insensitive and overlapping (a person counts once in each role). |
| `GET` | `/api/people/by-email` | admin | Exact case-insensitive `email` lookup, including inactive people; optional `exclude_person_id`, standard bounded `page`/`limit` envelope. No fuzzy matching. |
| `GET` | `/api/people/export` | admin | Stream all people matching `q`, `role`, `active`, with list ordering (`sort`, `sort_dir`); ignores pagination. General contact fields and registration count, no NISS/eID. |
| `GET`    | `/api/people/{id}`              | admin          | Get person detail                                                          |
| `PUT`    | `/api/people/{id}`              | admin          | Update person + roles                                                      |
| `DELETE` | `/api/people/{id}`              | admin          | Delete person                                                              |
| `GET`    | `/api/people/{id}/registrations` | admin          | List grouped registration history for that person                          |
| `GET`    | `/api/people/{id}/email-consents` | admin         | The person's email consent history (grants and withdrawals), read-only      |
| `POST`   | `/api/people/{id}/email-consents/{key}/opt-out` | admin | Record an opt-out for a category; admins can never grant consent (repeat is a no-op) |
| `GET`    | `/api/email-categories`         | admin          | Email categories with all stored texts, the roles that may use each, and `automatic` |
| `POST`   | `/api/email-categories`         | admin          | Create a category (stable `key`, Dutch name required, optional `allowed_roles`); never automatic |
| `PUT`    | `/api/email-categories/{key}`   | admin          | Edit texts, roles and order; `automatic` is not editable                    |
| `DELETE` | `/api/email-categories/{key}`   | admin          | Delete; refused for `new_editions`, `reward_ready` and a category with consent history |
| `GET`    | `/api/me/email-preferences`     | user (bearer or visitor session) | The categories available to the people behind the caller's verified address, with state (`?locale=`) |
| `PUT`    | `/api/me/email-preferences`     | user (bearer or visitor session) | `{"consents": {"club_news": true}}`: set the wanted state of the listed categories (absolute, safe to repeat) |
| `POST`   | `/api/email-consents/confirm`   | public + token | Activate the consent behind an emailed single-use link (registration form updates option) |
| `GET`    | `/api/health/liveness`          | public         | Fast alive check — no DB hit (for load-balancer liveness probes)           |
| `GET`    | `/api/health/readiness`         | public         | DB connectivity check with 2 s timeout (for load-balancer readiness probes)|
| `GET`    | `/api/health`                   | public         | Summary with links to liveness and readiness endpoints                     |
| `GET`    | `/api/metrics`                  | `X-Metrics-Token` header | Uptime, request rate, error rate, p50/p99 latency          |

---


### Paged list contract

`GET /api/people` and `GET /api/volunteers` share one list contract
(`ListQuery` in `app/core/dependencies.py`, ordering and filtering in
`app/services/people_listing.py`), so a table can drive them with plain query
parameters and read `{items, total, limit, page}` back. `GET /api/registrations`
follows the same shape.

| Parameter  | Meaning |
| ---------- | ------- |
| `q`        | Search text; whitespace-only is treated as omitted. The same case-insensitive substring search on both endpoints: name, e-mail, phone, address, NISS, eID document number, notes and roles, plus fuzzy name/e-mail matching. |
| `page`     | 1-based page number (default `1`). May be used without `limit`. |
| `limit`    | Page size: default **50**, maximum **1000**. An omitted `limit` is never unbounded, and `0` or more than 1000 is a 422. |
| `sort`     | One of a whitelist; any other value is a 422, never a silent default. People: `name`, `email`, `created`, `updated`, `registration_count`. Volunteers: `name`, `created`, `updated`. |
| `sort_dir` | `asc` (default) or `desc`; used only with `sort`. |

- **Role history:** `Person.role_history` records when each role was held
  (`{role: [{started_on, ended_on}]}`, oldest first; no `ended_on` = in progress,
  null `started_on` = unknown, as for every role that predates the history).
  Granting a role opens a stretch, removing one closes it, `deactivate` closes it
  and `reactivate` opens a new one; `retired_roles` is the derived index of roles
  whose latest stretch has ended. Both come back on person, member and volunteer
  reads. `member_since` on `POST`/`PUT /api/members` sets the start of the current
  stretch (the generic people endpoints reject it); a new volunteer starts on
  their earliest `first_help_day`. All of it lives in `app/services/role_history.py`.
- **`active` with a `role`:** without `role` it means "not anonymised"
  (`Person.anonymised`, set only by the anonymise action). With `role` (and on
  `/api/volunteers`, which implies `role=volunteer`) it means active *in that role*:
  not anonymised and not retired from it (`Person.retired_roles`, set by the
  `deactivate` actions), so `active=false` lists people who retired the role plus
  anyone anonymised. `GET /api/people/counts` follows the same rule. Person reads
  carry `anonymised` (no `active` field); the create/update endpoints accept neither.
- **Order without `sort`:** a search (`q`) is ordered by relevance, ending in
  `name, id`; a plain list is newest first (`created_at desc, id desc`). An
  explicit `sort` always overrides relevance.
- **Deterministic paging:** every order ends in `id` (in the same direction as the
  sort), so ties never make offset paging skip or repeat a row. `name` and `email`
  sort on the unaccented, lower-cased `search_name`/`search_email` columns.
- **Indexes:** each sortable column has a composite btree ending in `id`
  (`ix_people_search_name_id`, `ix_people_search_email_id`,
  `ix_people_created_at_id`, `ix_people_updated_at_id`).
- **`total`** counts every row matching the filters (`role`, `active`, `q`), not
  just the page.
See [people aggregates and export semantics](../docs/people-aggregates.md) for
the consumer contract and synthetic sorting-scale evidence.

- **Registration counts:** every people list row has `registration_count`, counting
  all registrations (including cancelled ones) across all editions. Sorting uses
  that count and `id` in the requested direction. The correlated aggregate uses
  the existing `ix_registrations_person_id` btree; no cached counter or write
  maintenance is required. Unlike stored sort columns, the derived count itself
  has no index and sorting evaluates it across the matching set.
- **Full-set exports:** people and volunteer CSVs use the exact shared search and
  filters and list ordering, ignoring `page`/`limit`. A database cursor fetches
  batches of 250, with volunteer periods loaded only for the current batch; every
  cell is formula-safe. Volunteer exports preserve one row per help period and
  the historical active-only default: use `include_inactive=true` for an
  unfiltered list, or explicit `active=false` for inactive-only. Explicit `active`
  wins over `include_inactive`. All endpoints require admin authorization.
- **Volunteers keep their own path** rather than folding into `/api/people`: the
  response embeds help periods, the frontend readers and the MCP tools depend on
  that shape, and it is a role-restricted view of the same rows, so it takes the
  same parameters, `q` semantics and ordering rules (`volunteer` role filter
  implied). See `docs/decisions/tanstack-db.md` ("Paged list contract").
- **Members and visitors** have no list endpoint of their own: they are people, read
  with `GET /api/people?role=member` or `?role=festival-visitor`, so they get the
  contract as is.
- The MCP `list_members` and `list_volunteers` tools filter through the same code
  (`app/services/people_listing.py`), so their `q` has the same semantics as above;
  they stay unpaged.

### Error codes (#1251)

`detail` is an English diagnostic for logs, tests and MCP callers; the interface
must not render it, because Dutch and French visitors would read English. A
failure the interface can explain carries a stable `code` next to it:

```json
{"detail": "Table 'A1' does not have enough remaining seats.", "code": "table_over_capacity"}
```

- Raise `ApiHTTPException(status, code, detail)` (`app/services/errors.py`) from a
  router or service, or pass `code=` to `NotFoundError` / `ConflictError` /
  `ValidationFailedError` and let `to_http_exception` carry it. MCP adapters keep
  using the message; a `ServiceError` without a code behaves as before.
- Codes are lowercase snake_case, named for the condition (not the endpoint), and
  stable once published: add a new code rather than changing what one means.
  `rate_limited` is shared by every rate-limited route.
- Failures no rule raised with a code (an unknown route, a wrong method, a bare
  401/403, a 422, an unhandled exception) get one from their status
  (`not_found`, `unauthorized`, `validation_error`, `internal_error`, ...). The whole
  contract is in [API error contract](docs/api-errors.md).
- The frontend maps a code to a translation in `frontend/src/lib/api/apiErrors.ts`
  (`apiErrorMessage(error, fallback)`) and shows the caller's translated operation
  message (`m.admin_error_*`) when the code is missing or not yet mapped. Adding a
  backend code therefore never breaks a surface; map it in `API_ERROR_MESSAGES`
  with `api_error_<code>` messages in all three locales when it should read better
  than the generic fallback.
- Coded today: `rate_limited`, `maintenance_mode`, `registration_not_found`,
  `registration_already_cancelled`, `table_over_capacity`,
  `table_exclusive_conflict`, `checked_in_cannot_cancel`, `payment_amount_zero`,
  `payment_reversal_target_invalid`, `pebble_token_invalid`,
  `organization_not_found`, `pending_logo_not_found`,
  `organization_change_conflict`, `organization_change_not_found`,
  `organization_change_submission_reused`, and the delete guards
  `table_type_in_use`, `venue_has_editions`, `venue_has_rooms`, `venue_has_table_types`, `room_has_layouts`,
  `layout_has_tables`, `table_has_registrations`, `category_protected`,
  `category_in_use`, `event_has_registrations`, and for email consent (#1408)
  `email_category_not_found`, `email_category_exists`, `email_category_protected`,
  `email_category_in_use`, `email_category_unavailable`, `verified_email_required`,
  `consent_confirmation_invalid`, and for member mail (#1407) `member_mail_unavailable`,
  `email_category_automatic`, `email_audience_confirmation_required`, `email_audience_changed`,
  `unsubscribe_token_invalid`, and for composed messages (#1432) `composed_message_changed`. Validation errors (422) and
  uncoded errors still return `detail` alone.

### Email categories and consent (#1408)

Who may be mailed is decided by consent per **category**, given by the person themselves, never by an
administrator; sending is #1407. See [the decision](../docs/decisions/1408-email-categories-and-consent.md).
Categories are admin-managed rows (`email_categories`: stable key, name and description in nl/fr/en
with Dutch required, `allowed_roles`, `automatic`); migration `010` seeds `club_news` (members),
`new_editions` (everyone), `volunteer_news` (volunteers) and `reward_ready` (members, automatic).
Consent rows (`email_consents`) keep granted/withdrawn dates and their source, so history survives
anonymisation and merging. The caller is tied to people only through their verified email address;
`email_categories_service.person_allows` is the role rule applied when consent is given and again at
send time. The registration form's `new_editions_opt_in` only becomes consent for a verified address
(directly when signed in with it, else through the emailed link behind `/email-consent`).

## Frontend integration

The React (Vite) frontend proxies `/api/*` to the backend during development
via `vite.config.ts`. In production, Caddy routes `/api/*` requests to the FastAPI process.

Set the `CORS_ORIGINS` env var to the origin(s) of your frontend deployment so
the browser can reach the API:

```bash
# /etc/champagne/.env
CORS_ORIGINS=https://champagnefestival.be
```

---

## Product backlog

The README documents shipped behaviour; it is not a second product backlog.
Current gaps, dependencies, and preferred implementation order live in the
[product audit](../docs/product-audit-2026-08.md).

### Organization descriptions

Admin `POST /api/organizations` and partial `PUT /api/organizations/{id}` accept
nullable `description_nl`, `description_fr`, `description_en`. Each text is limited to
600 characters; leading/trailing whitespace is removed and blank text becomes null.
Whenever a French or English text exists, the Dutch text must be non-empty.
Clear the description by setting all three fields to null. Updates validate the
merged stored/requested values, so translations can be edited independently.

Descriptions are literal plain text: HTML and Markdown syntax is stored as text
and escaped by the public UI, never interpreted. Admin collection responses and
public edition organizations include all four fields. The visitor's language wins
when non-empty, otherwise the Dutch text is displayed. Descriptions appear
under organization names in the public carousel, including a conditional vendor
section when the edition payload contains vendors; floor plans and compact admin
lists remain unchanged.

The lineup (`Edition.lineup`, table `edition_organizations`) is the single statement of an
organization's part in an edition (#1654): an ordered list of entries
`{organization_id, role, sponsor_tier, position}`, read and written as one list by REST
(`lineup` on `EditionCreate`/`EditionUpdate`, `EditionOut.lineup`) and MCP
(`create_edition`/`update_edition`). The order of the list is the admin-defined display
order: requests send `{organization_id, role, sponsor_tier}` and only responses add `position`.
On update, a sponsor entry that omits `sponsor_tier` keeps its stored level (null clears it). `role` is `producer`, `sponsor` or `vendor`
(`LineupRole`); `sponsor_tier` (`main`, `partner` or `supporter`, `SponsorTier`) is only
valid on the `sponsor` role (a 422 otherwise), and a sponsor without one is untiered. An
organization appears once per lineup. A newly added organization must exist and not be archived
(a 400 otherwise); an entry already stored in the lineup may stay when its organization is
archived, so a lineup can be sent back unchanged. An organization loses its entry (and level)
when it leaves the lineup or is deleted. Omitting `lineup` on update keeps the entries; a list
replaces them all.

`organizations.type` (`producer`, `sponsor`, `vendor`) is only a default suggestion: it
pre-fills the role when an organization is added to a lineup in the admin UI and still
filters organization lists. It does not limit the roles an organization can have, and
changing it never changes an existing lineup. The public site, signage and exports derive
producer, sponsor and vendor display from the entry's `role`: edition responses return
`producers`, `sponsors` and `vendors` by role, `sponsors` ordered by level (main first,
untiered last) and then by lineup order, each with the entry's `sponsor_tier`; producers
keep lineup order and the public site sorts them by name. `EditionOut` (admin) also returns
`lineup`. `editions.co_organizer_organization_id` stays a separate relation: it applies to
editions without a lineup (such as a bourse) and names who ran the event with the vzw rather
than who was programmed at it.

MCP `create_organization` and `update_organization` expose the same fields and validation.
An organization is archived with `POST /api/organizations/{id}/archive` and restored with `/restore` (MCP
`archive_organization`, `restore_organization`); `archived_at` replaces the old `active` flag, an archived
organization stays in the lineups that name it and is not offered for new use (#1797).
Omitted/null MCP arguments leave update fields unchanged; empty text strings
clear individual translations. Clearing the Dutch text requires clearing the
translations in the same update. Admin edits are immediately live. Manager proposals and
supersession use the private review workflow below (#1193).

### Event titles, descriptions and categories (#1222)

Events keep their text per language, following the organisation pattern.
`title_nl`/`title_fr`/`title_en` hold the texts (each at most 200 characters; Dutch is
required). The description works the same way with `description_nl/fr/en` (each at most
10000 characters; all null means no description, and a French or English description needs
a Dutch one). Whitespace is trimmed and blank text becomes null. Updates validate the merged
stored/requested values, so one translation can be edited alone and an empty string
clears a translation. Create and update take these fields only; there is no
single-language `title`/`description` input and no original-language field.

Every event response carries all stored languages plus `title`/`description`
resolved for the `locale` query parameter (`nl`, `fr`, `en`) of the public
`GET /api/editions/active` (the current edition; the name is a stable URL) and `/upcoming` (MCP `get_event_schedule` takes the
same `locale`). A missing translation falls back to Dutch; with no
`locale` the Dutch text is returned, so clients that predate translations keep
working. The server-rendered home page (`/?lng=`) and its JSON-LD (`subEvent`
entries) use the same resolved text, and registration confirmation emails title
the event in the person's `preferred_language`. Admin lists, exports, audit
entries and event-day screens keep showing the Dutch title
(`Event.title`).

### Organization stands

`GET /api/editions/{edition_id}/stands` is a public, cacheable (60 s) read of where each
organization stands: an area with an `organization_id` on an event's room layout. Any
organization type (producer, sponsor, vendor, ...) can have one, in the lineup or not.
The response (`EditionStandsOut`) lists, per organization, `{event_id, date, room_name,
label}` for each stand, so an organization can be somewhere else on another day or have no
entry at all. It is built by `app/services/stands_service.py`, which loads only
organizations, layouts, rooms and areas — never tables, registrations or allocations
(asserted in `tests/routers/test_edition_stands.py`). Stands are only published while the festival is on (first
published event day through 7 days after the last, Europe/Brussels) and the list is empty
outside that window; inside it they appear as soon as they are assigned. Inactive
editions, events and organizations are excluded. The public MCP tool
`find_stand` answers "where is X?" from the same service.

`GET /api/editions/{edition_id}/plan` (#1253) is the public, cacheable (60 s) floor plan
behind the homepage's "Show on plan" button: per published event day and room, the room
geometry (`id`, `name`, `width_m`, `length_m`, `color`) and its areas (`id`, `label`, `icon`,
`x`, `y`, `rotation`, `width_m`, `length_m`, `organization_id`). It includes areas without an
organization (stage, entrance, ...) but never tables, registrations, guests, capacities,
allocations or layout ids (`EditionPlanOut`; asserted in `tests/routers/test_edition_plan.py`), uses
the same publication window as the stands and returns 404 for editions that are not current. See the
"Public floor plan subset" section of `docs/floor-plan-coordinates.md`.

### Event categories

`Event.category` is the key of an admin-managed category (`event_categories`:
`key`, `label_nl/fr/en`, `sort_order`). The labels follow the same
pattern as event titles: Dutch must have text, the others are
optional and fall back to it. The key (lowercase letters, digits, `-`, `_`; at most
50 characters) is chosen on creation and cannot change, because events store it.
Creating or moving an event to an unknown key is a 422; deleting a category that
events still use is a 409.

- `GET /api/event-categories?locale=` is public and returns every category in
  display order (`sort_order`, then `key`) with `label` resolved for `locale` plus all
  stored labels; the frontend resolves labels client-side from them.
- `POST`, `PUT /api/event-categories/{key}` and `DELETE` are admin-only and audited
  (`event_category_created|updated|deleted`). A `PUT` merges labels like an event
  update: an empty string clears a translation, the Dutch label cannot be cleared.
- MCP: public `list_event_categories(locale)`; admin `create_event_category`,
  `update_event_category`, `delete_event_category`. `create_event` and
  `update_event` take a category key.

Migration `006` creates the table with nine default categories (`tasting`, `vip`,
`party`, `breakfast`, `exchange`, `general`, `ceremony`, `social`, `other`; labels in
all three languages), normalises case/whitespace of existing values, and turns any
other value events already use into a category of its own (key derived from the
text, the text as Dutch label), logging each so its labels can be reviewed. It also
moves existing `title`/`description` into the `nl` columns. Its downgrade keeps only
the Dutch text and drops the table.

Admins can request editable machine drafts of a title or description with
`GET`/`POST /api/events/translation` (same contract as the organisation drafts, text
limited to 2000 characters and a separate rate-limit bucket); see
[the API contract](../docs/organization-description-translation.md#event-drafts-1222).

### Translated content and product categories (#1222)

Everything an administrator writes for visitors follows the organisation
description pattern: Dutch (`*_nl`) always has text, French and English
(`*_fr`, `*_en`) are optional translations, and a missing translation falls back to
Dutch, so a blank translation never hides content. An optional description needs
Dutch text as soon as it has any text. There is no original-language field: the vzw
and the festival venue are in Flanders, so Dutch is the base language. Updates validate the merged stored and
requested text; an empty string clears a translation; blank text is stored as null;
database check constraints enforce the same rule.

| Content | Fields | Notes |
| --- | --- | --- |
| Event | `title_*`, `description_*` | see above |
| Event / product category | `label_*` | see below |
| FAQ item | `question_*`, `answer_*` | a language is used only when its question and answer are both filled |
| Press mention (`news_items`, #1805) | `title_*`, `excerpt_*` | the Dutch title is required, the excerpt optional; each text falls back to Dutch on its own |
| Press kit download (`press_kit_items`, #1806) | `title_*`, `description_*` | the Dutch title is required, the description optional; each text falls back to Dutch on its own |
| Photo album (`photo_albums`, #1807) | `title_*`, `description_*` | the Dutch title is required, the description optional; each text falls back to Dutch on its own |
| Album photo (`album_photos`, #1807) | `alt_*`, `caption_*` | both optional; each falls back to Dutch on its own, and the public pages fall back to a numbered "Photo 3 of <album>" when no alt text exists |
| Announcement | `text_*`, `link_label_*` | a link needs a Dutch label |
| Composed message | `title_*`, `body_*` | a language is used only when title and body are both filled |
| Policy | `title_*`; version `content_*` | publishing needs Dutch content only (`required_locales` is gone) |
| Product | `name_*`, `description_*` | an order line keeps the name in every language |

Public reads (`/api/faq/active`, published items only, `/api/policies/{key}/current`, the edition
endpoints) take `locale` and return the text
resolved for it plus every stored language. A policy response names the language
actually served in `locale`. Emails (registration confirmations, composed messages)
use the recipient's `preferred_language`.

Event and product categories share one implementation
(`app.services.categories`): a table with a stable `key`, a label per language and a
`sort_order`; the key is immutable; deleting a category that is still used is a 409.
`GET /api/product-categories?locale=` is public, writes are admin-only and audited
(`product_category_created|updated|deleted`), and MCP has `list_product_categories`
(public) plus `create_|update_|delete_product_category`. `champagne` cannot be deleted
because delivery tracking counts bottles by it. `Product.category` references the key
(an unknown key is a 422); order lines copy the key when the order is placed.

The same migration (`006`) moves existing FAQ items, announcements, composed messages, policies
and products to Dutch (`nl`) as their original language (migration `009` later made Dutch the only
required language and dropped the `*_language` columns, copying any French or English original into
the Dutch column first and logging each table it did that for), creates
`product_categories` with `champagne`, `food` and `other` (a value products already
use is kept as a category of its own and logged), and drops `policies.required_locales`.
Its downgrade keeps only the original-language text.

Volunteer-only text is not translated into other content tables, but the volunteer poll follows the
same pattern for its question titles and option labels.

#### Volunteer poll: questions (migration `009`)

An edition's poll is a list of **questions** (`edition_poll_questions`), each of one `kind`:

- `yes_no`: "will you join x on y" (dinner on Sunday, a play in December). A volunteer answers yes or no;
  a yes also says how many people it stands for, themselves included (`people`, 1 to 10; a no stores 0).
- `meals`: "choose your meals". The question owns a list of options (`edition_poll_options`, with a
  `question_id`) and a volunteer asks for a quantity of each (1 to 20; an option left out means none),
  so they can mix dishes or take several of one.
- `single_choice`: pick exactly one admin-configured option (`option_id`); `null` clears it.
- `free_text`: a trimmed answer of up to 500 characters (`text`); blank or `null` clears it.
- `rating`: an integer from 1 (lowest) to 5 (highest), inclusive (`rating`); `null` clears it.

Questions are translated like other content (`title_nl` required, `title_fr`/`title_en`, same for
`description_*`), carry a `sort_order` (new ones go last) and their own `closes_at`. Options are `label_nl`
(required), `label_fr`, `label_en` and a `dietary_tags` list (`vegetarian`, `vegan`, `gluten_free`,
`lactose_free`, `contains_nuts`, replaced as a whole on update); meals and single-choice questions have options
(422 `poll_question_not_meals` otherwise).

- **Admin REST:** `GET/POST /api/poll-questions`, `PUT/DELETE /api/poll-questions/{id}`,
  `POST /api/poll-questions/reorder` (`{edition_id, ordered_ids}`, every question exactly once) and
  `POST /api/poll-questions/copy` (`{from_edition_id, to_edition_id}`: copies questions and their options,
  never the answers, skipping questions whose kind and Dutch title already exist in the target).
  Options: `POST/GET /api/poll-options`, `PUT/DELETE /api/poll-options/{id}`,
  `POST /api/poll-options/reorder` (`{question_id, ordered_ids}`). Question reads include the counts to
  order from: per option `total_quantity` and `volunteer_count`, per yes/no question `yes_count`,
  `no_count` and `people_total`.
- **Closing is per question:** `closes_at` is when volunteers can no longer change that answer.
  `PUT /api/poll-questions/{id}` with `closes_at: null` reopens it and a past time closes it now. A
  volunteer save on a closed question is a 409 with code `poll_question_closed`. The dietary note follows
  the meals questions: it can be saved while at least one of them is open.
- **Volunteer REST:** `GET /api/me/volunteer/poll?locale=` returns the active edition's questions in the
  language asked for (Dutch fallback) with the volunteer's own answers; `PUT /api/me/volunteer/poll/questions/{id}`
  replaces the answer to one question (`{selections: [{option_id, quantity}]}` for meals,
  `{attending, people}` for yes/no, `{option_id}`, `{text}` or `{rating}` for the new kinds); `PUT /api/me/volunteer/poll/note` sets the dietary note
  (`{note}`, at most 500 characters, an empty string clears it; `volunteer_meal_notes`).
- **Who answered what:** `GET /api/poll-questions/orders?edition_id=` lists every active volunteer (also
  those who answered nothing) and anyone else holding an answer, with their answers in question order and
  their note; MCP `list_poll_orders`. It contains volunteer names (admin only).
- **Admin entry:** `PUT /api/poll-questions/orders/{volunteer_id}?edition_id=` (MCP `set_volunteer_poll_order`)
  enters or corrects a volunteer's answers and note on their behalf, for example from an email. The body is
  `{selections, attendance, choices, texts, ratings, note, confirm_closed}`; it replaces everything the volunteer answered for the
  edition. A change to a question that has closed needs `confirm_closed: true` (otherwise 409
  `poll_question_closed`). The volunteer must have the `volunteer` role (404 `volunteer_not_found`) and
  every option and question must belong to the edition (404 `poll_option_not_found` /
  `poll_question_not_found`). The audit entry `volunteer_poll_answers_set_by_admin` records the admin as
  actor, the volunteer as subject and whether a closed question was changed. The admin dialog asks for a
  confirmation first, with a stronger one when a question has closed.
- **Deleting** an option volunteers picked is a 409 `poll_option_in_use` (with how many and how much) until
  `?confirm_selections=true`; deleting a question volunteers answered is a 409 `poll_question_in_use` until
  `?confirm_answers=true`. Confirming removes those answers and the audit entry lists them. On a closed
  question both are a 409 `poll_question_closed` regardless: reopen it first.
- Confirmed poll deletes email affected volunteers through the durable outbox by default (#1361).
  Revision `009` includes the durable `poll_deletion_notifications` snapshot table.
  REST and MCP accept `notify=false` to skip email. Each volunteer receives one translated
  snapshot of the removed answer; delivery failures do not undo deletion.
- MCP: `create_`/`update_`/`delete_poll_question`, `list_poll_questions`, `reorder_poll_questions`,
  `copy_poll_questions`, `create_`/`update_`/`delete_poll_option`, `list_poll_options`,
  `reorder_poll_options`, `list_poll_orders`, `set_volunteer_poll_order`. `update_poll_question` takes
  `closes_at` or `reopen`.

Everything that differs per kind (how answers are stored, counted, validated and shown) lives in one
`PollKind` per kind in `app/services/poll_kinds.py`; `poll_questions_service` never branches on the kind. To
add a kind, add a handler there and register it in `KINDS`, extend `POLL_QUESTION_KINDS` (and the check
constraint with a migration) and `PollQuestionKind`; `tests/services/test_poll_kinds.py` fails until they agree. On the
frontend the per-kind pieces are `Record<PollQuestionKind, ...>` maps (`utils/pollKinds.ts`,
`components/MyPollAnswers.tsx`, `components/admin/pollAnswerFields.tsx`, `PollOrdersTable`), so a new kind
fails type-checking until each says what to do with it. The REST shapes still carry kind-specific fields
(`selections`, `attendance`, `choices`, `texts`, `ratings`).

**Wire-shape decision (#1360): Option A, additive typed fields.** Existing REST/MCP readers retain
`selections`, `attendance`, `attending`, `people` and the yes/no counts without a breaking tagged-answer
migration. Each additional kind needs only one scalar on the volunteer view/request and one list on admin
entry/orders: `choices: [{question_id, option_id}]`, `texts: [{question_id, text}]`, and
`ratings: [{question_id, rating}]`. Lists default to empty, scalar reads to null. Admin entry is still a
full replacement of **all five kinds**; clients editing an edition must round-trip every answer list.
An old admin writer that omits the new lists clears those answers, so update such writers before using
new kinds. Volunteer requests must contain their kind's field (explicit null clears); mixed-kind
payloads with non-null fields from another kind are rejected. Every question reports `answered_count`; single-choice option totals count picks.

Migration `009` widens the kind constraint and stores the new answers in `volunteer_poll_choices`,
`volunteer_poll_texts` and `volunteer_poll_ratings`, each keyed by volunteer/question with cascading
foreign keys. A composite option/question foreign key prevents a choice from using another question's
option; database checks enforce nonblank text and the 1–5 scale. Free-text content is excluded from audit
details. Downgrading to `008` drops all typed poll answers and question definitions; export answers before rolling back. Migration `019` later moved these answers into one table ([below](#volunteer-poll-answer-storage-1662)).

Migration `009` turns the earlier option-only poll into this model: each edition that has options gets one
"Maaltijden" meals question holding them (closing time and all), and its downgrade drops the questions and
the yes/no answers. The poll was never released before `009`, so the API of the intermediate option-only
shape (`/api/poll-options/settings|orders|copy`, `/api/me/volunteer/poll-options|poll-selections`) no longer exists.

### Volunteer poll answer storage (#1662)

Migration `019` replaced `volunteer_poll_choices`, `volunteer_poll_texts` and `volunteer_poll_ratings` with the
one discriminated table the visitor order answers already use. `volunteer_poll_answers` is keyed by volunteer and
question and carries `kind` plus the value columns `attending`/`people` (yes/no), `option_id`, `text` and `rating`.
`ck_volunteer_poll_answers_value` allows exactly the columns of the row's kind (same style as
`ck_order_answer_value`), a composite foreign key keeps `kind` equal to the question's kind
(`uq_poll_question_kind` on `edition_poll_questions(id, kind)`), and a second one keeps `option_id` inside its
question. `volunteer_poll_selections` stays for `meals`, which is a quantity per option. Each `PollKind` in
`app/services/poll_kinds.py` filters on `kind`, so the REST, MCP and CSV shapes did not change.

The backfill copies only rows the new table can hold (matching question kind, option inside its question,
non-blank text of at most 500 characters, rating 1–5). A row that could not exist before (an attendance row on a
question of another kind, a typed row on a question of another kind) is dropped instead of failing the upgrade.
`downgrade` recreates the four tables and moves every row back, so the round trip loses nothing.

### Organization manager self-service (#1192)

Visitors and organization contacts share one emailed login at `/me`, using the
existing visitor magic-link/session endpoints and cookie. The page shows
bookings and organizations associated with that verified identity. Contacts
without email cannot obtain organization access. Access follows the current
contact email on every request; the view includes inactive organizations too.
A Keycloak bearer token with an explicitly verified matching email also
grants organization access, alongside the account’s existing role-based sections.
Staff roles alone do not grant contact access. Full both-method account
unification remains in #1209.

| Method | Endpoint | Contract |
| --- | --- | --- |
| POST | `/api/visitor-sessions/request` | `{email}`; rate-limited, generic 202 for every valid email, without revealing bookings or contact membership. |
| POST | `/api/visitor-sessions/redeem` | `{token}`; establishes the shared HttpOnly-cookie session and returns owned bookings; invalid/expired/replayed links return 401. |
| GET | `/api/visitor-sessions/status` | `{authenticated, expires_at}`; absent/expired cookie returns false; no-store. |
| POST | `/api/visitor-sessions/sign-out` | 204; revokes the shared email session and clears its cookie; safe to repeat. |
| GET | `/api/me/organizations` | Email-session cookie or OIDC bearer token required; list of `{id, name, type, website, active, description_nl, description_fr, description_en}` for current matching verified contact email (`email_verified: true` for OIDC); no verified email means an empty list; 401 without authentication; no-store. |

Uses existing SMTP/frontend URL settings and visitor credential housekeeping.
No new authentication migration is required.
See the [login decision](../docs/decisions/1192-organization-manager-login.md)
and [retry safety](../docs/retry-safety.md). Interactive schemas are at `/docs`.

### Organization proposals and admin review

Managers use the Organizations tab on `/me` to propose website and multilingual
plain-text description edits. Proposals stay private until an admin accepts them
in the admin Organizations tab. Direct admin edits supersede pending fields; managers
see the outcome and any rejection reason. Admin REST and MCP review operations
share the same service and concurrency/retry contract.

Apply migrations through `004` (the full organization rename) and configure `ORGANIZATION_REVIEW_RECIPIENT` in the environment
infra env file to notify a shared mailbox through the existing SMTP outbox worker.
Leave it unset to use only the pending list. No new Keycloak roles are needed.
See the [API and workflow contract](../docs/organization-change-review.md) and
[retry safety](../docs/retry-safety.md#organization-proposals-and-review-1193).

### Organization description draft translation (#1195)

Set `TRANSLATION_SERVICE_URL` to the self-hosted LibreTranslate base URL to enable
explicit drafts. `TRANSLATION_API_KEY_FILE` points at the mounted per-app engine
credential (missing or invalid configured file fails closed, never anonymous).
`TRANSLATION_LANGUAGES` defaults to `nl,en`; leaving the URL empty
hides the action. Admin and live manager capabilities/draft endpoints are documented
in [the API contract](../docs/organization-description-translation.md), including
90-second total deadline, identity limits, retry safety and the apps#263 production gate.

The coordinated organization domain rename requires matching API clients, storage
configuration and Caddy paths; see the [migration and deployment sequence](../docs/organization-change-review.md#terminology-and-upgrade).

## Signage channels and public playlists

Migration `008` adds edition-scoped signage channels, validated layered templates
and scheduled organisation/notice/image slides. The public clock and playlist
are `GET /api/signage/time` and `GET /api/signage/{slug}/playlist?locale=nl|fr|en`.
Admin CRUD and reorder are under `/api/signage`; uploads reuse the artwork
validation/storage pattern. See [the signage API contract](../docs/signage-api.md)
for payloads, privacy, cache validators, fixed-epoch semantics, vendor membership,
image storage/hosting and retry decisions. The player and editors remain separate
work (#1262–#1264).


## Response models (#1657)

Every route says what it returns, so `/openapi.json` is the API contract the
frontend generates its types from:

- a JSON route declares `response_model=` (a Pydantic model, or a list of one;
  never a bare `dict`, `list[dict]` or `Any`);
- a route that answers 204 declares `status_code=204`;
- a file, stream or image route spreads
  `**binary_response("text/csv", "...")` from `app/schemas/openapi_responses.py` into its
  decorator, so the document lists the media type instead of an empty JSON body.

A model describes the body the route already sends; it never changes a wire shape.
Where the real output has two sensible shapes (the volunteer table-orders lookup,
an expired video export's playlist), declare a union rather than a model that
hides one of them. `tests/test_response_models.py` fails when a route breaks
these rules.

A response model derives from `ResponseModel` (`app/schemas/base.py`), which sets
`json_schema_serialization_defaults_required`: a response field with a default is
always sent, so the document lists it as required and the generated TypeScript type
has `field: T` rather than `field?: T`. Request bodies derive from `RequestModel`
and keep their defaults optional. A schema used both as a request body and inside a
response (`Layer`, `Background`, `TableAllocation` and `PollAttendanceItem`, listed in
`tests/test_response_models.py`) keeps optional defaults, because the request side
must.

The document is committed as `frontend/openapi.json` (release version replaced by
`snapshot`). After changing a route or schema run `uv run python -m app.openapi_export`
from `backend/`; `tests/test_openapi_snapshot.py` fails while it is stale.

### Service response construction

Admin FAQ and integration-client services return the existing `FaqItemOut` and
`IntegrationClientOut` models (#1657). REST returns those models directly;
create/rotate credential routes construct `IntegrationClientCreatedOut` with the
one-time key. MCP adapters use `model_dump()` in Python mode so their dictionaries
retain datetime objects until the existing transport serializes them. Do not use
JSON mode here: that would change the adapter's timestamp representation.

The shared builders in `utils.py` and `to_volunteer_out` also return existing
output models (#1657): events/products/editions (including localized public and
admin variants), every registration projection, people/organizations, floor
plans, application settings and public FAQ. Edition lineup organizations use
`EditionItemOut`. Public HTML rendering explicitly dumps models in Python mode.
MCP adapters dump at their boundary, including models inside list envelopes;
`dump_response` retains Python date/datetime/Decimal values and omits unset
schema defaults so the adapter payload keeps its existing fields.
Fresh MCP write responses retain their historical `edition_id` projection;
private replay metadata keeps cached registration responses JSON-valued, without
that extra projection, exactly as before.
Bulk floor-plan writes dump through their existing bulk output models before
storing replay data; registration replays are validated back into `RegistrationOut`.

The independent service families also construct existing output models: layout revisions,
diffs and restore previews; payment transactions/ledger rows/totals; categories, policies,
announcements and composed messages; waitlist pages/scopes; email preferences/consents;
poll questions/options/orders and volunteer views; and stamp cards/rewards/progress.
REST returns models directly. MCP dumps preserve native timestamps, decimal payment
strings, sparse layout conflict fields and poll-order event links. Replay storage stays JSON.

Internal lookup maps, persisted snapshots, audit data, worker protocols and delete
acknowledgements retain their existing contracts. Edition scratchpads and inline route envelopes also construct their declared output models;
stamp progress remains a model between services. The unused poll-option dictionary builder
is removed. Audit MCP output uses `AuditEntryOut` while explicitly preserving its historical
ISO timestamp formatting. Specialized projections are described below.

Operational MCP discovery/seating/order/delivery summaries remain distinct transport
projections, including the minimal role-filtered registration shape. They are not REST
entity copies, and no full REST model is substituted where it would add private fields
or defaults. SSE events, browser push messages, worker/storage contracts and internal maps
remain separate from ordinary JSON route response models.

### Specialized response construction (#1657)

Organization proposals now construct `OrganizationChangeOut`; published stands and public
floor plans construct `EditionStandsOut`/`EditionPlanOut` and their nested models. Product
change previews construct `ProductChangePreviewOut`, booking and shortage models. Video
export summaries construct `VideoExportOut`, including their effective expiry/cancellation
state, and creation uses `VideoExportCreatedOut`. REST returns models; MCP adapters dump
in Python mode to preserve date/datetime values until transport serialization.

Order-question configuration returns `OrderQuestionOut`. ORM question/registration-answer
`to_out` methods validate against `OrderQuestionOut`/`OrderAnswerOut`; `as_dict` remains a
thin Python-mode compatibility wrapper for the separately migrated core event/registration
builders and the immutable-used-definition comparison. It contains no parallel field list.

Precise exclusions in this slice: proposal `proposed`/`current` are schema-declared sparse
field maps, not entities; stand organization/day maps are internal grouping indexes. Product
fingerprints, inventory snapshots, booking storage and audit details retain their internal
contracts. Video manifests, worker protocol/status/artifact metadata and persisted snapshots
remain worker/storage contracts. Delete acknowledgements remain dictionaries. MCP
`registration_base_dict` remains an intentional minimal role-filtered projection: no existing
output schema matches its exact field set and role-dependent person shape; `RegistrationOut`
would add private/full-booking fields and defaults. No new public schema is introduced solely
to type that MCP projection. Core `utils.py` builders and independent service families are
outside this slice.

## Request schema conventions

Create and update models declare their own defaults, required fields, and
nullability. Do not derive a partial update from a complete create model, or
narrow mutable fields inherited from an optional base. Keep write contracts
explicit; do not generate partial models dynamically or suppress override errors.

Reuse the constrained `Annotated` value types in `app/schemas/types.py` for fields
with the same contract. Constraints belong on the non-null value type; use
`ValueType | None = None` for optional update fields. Keep descriptions and
operation-specific defaults on the concrete model. Different domain limits need
different types, even when the underlying Python type matches.

Share normalisation and validation through a base when both operations use the
same rules. When a shared validator needs fields whose types differ between
complete and partial requests, use a generic base specialised with the exact
field types (see the translated-content schemas). Simple models do not need a
generic base solely to share field constraints. Keep operation-specific and
merged-state validation on the relevant concrete model. For example, a poll label
is required even on update, and volunteer updates distinguish omitted identity/help-period fields from
explicitly cleared values. Admin volunteer creation requires only a name, matching
creating a person with the volunteer role: identity numbers default to `null` and
help periods to `[]`. Blank identity input normalises to `null` on both create and
update. On update, omitted identity fields stay unchanged, while explicit `null`
or blank strings clear them. Omitted/null `help_periods` stay unchanged; `[]`
clears all periods, and supplied periods still require a valid start and date range.
The separate volunteer self-registration flow retains its checksum-validated identity
requirements.

Omission and explicit `null` are separate API decisions. Preserve
`model_fields_set` / `exclude_unset=True` handling, and document any intentional
change in null handling or write validation in `docs/retry-safety.md`. Tests in
`tests/schemas/test_request_schemas.py` cover create/update constraint consistency and
complete-versus-partial nullability.

## Private signage MP4 jobs (#1349)

Migration `008` adds creator-scoped frozen exports. The opt-in apps#273 adapter
uses `MEDIA_WORKER_URL`, `MEDIA_WORKER_TOKEN_FILE` and a private persistent
`SIGNAGE_VIDEO_STORAGE` shared by API replicas; blank URL disables new MP4
exports without affecting HTML/PNG. API lifespan reconciliation resumes after
restart and local expiry cleanup continues even when remote processing is
disabled. Never mount this volume into Caddy or a public upload directory.
See [API, limits and lifecycle](../docs/signage-api.md#private-mp4-exports-1349),
[setup/activation](../docs/signage-setup.md#one-cycle-mp4-exports-1349) and
[retry safety](../docs/retry-safety.md#private-signage-video-exports-1349).

#### Visitor order questions (migration `009`)

Events can collect optional **single choice**, **free text** (500 characters) and **rating** (integer 1–5)
answers once per registration/order, regardless of guest count. These reuse the volunteer poll's scalar
validation and shared frontend fields. Questions never create product lines, reserve stock or change prices.
Meals and other priced choices remain products; there are no per-guest or required questions in this version.

An administrator opens **Order questions** in an existing event's editor. This configuration saves separately
from the event. `PUT /api/events/{event_id}/order-questions` accepts `{questions: [...]}`: each question has a
client-generated stable `id`, `kind`, Dutch-required `title_nl` (optional `title_fr`/`title_en`), optional
`description_*` with Dutch fallback, `active`, and ordered `options` with their own stable IDs and translated
`label_*`. The array sets question order; options are only valid for single choice. IDs belonging to another
event/question are rejected. The response and admin event reads include inactive questions; public event
reads include active questions only. Limit: 50 submitted definitions and 200 options per question.

Definitions live in `event_order_questions` and `event_order_options`; `registration_order_answers` stores
one typed row per registration/question, with an option foreign key, bounded text or a bounded integer.
A composite question/kind foreign key and check constraint prevent mixing kinds or answer fields; a composite
option/question foreign key prevents selecting another question's option. Application validation also checks
that each question belongs to the registration's event. Used definitions are immutable, including translations
and options; changing them returns `order_question_in_use`. Deactivate the old question and add a new one.
Removing a used definition from configuration deactivates it and retains its answers; unused omitted definitions
are deleted. This preserves the meaning of answers on historical orders without storing an unvalidated JSON payload.

`RegistrationCreate`, `RegistrationAdminCreate` and `RegistrationUpdate` accept `order_answers`, for example:

```json
[
  {"question_id": "transport", "option_id": "bike"},
  {"question_id": "comment", "text": "Extra chairs, please"},
  {"question_id": "score", "rating": 5}
]
```

Every question is optional; null clears a scalar value and whitespace-only text also clears. Mixed fields,
duplicate questions, invalid values and wrong-event questions/options are rejected. Public checkout rejects
inactive questions (`order_question_unavailable`); admin corrections can still answer inactive questions.
On an admin update, omitted/null `order_answers` preserves answers, `[]` clears them, and a nonempty list
replaces all answers for that order. Existing callers therefore preserve answers when editing unrelated fields.
MCP `create_registration` and `update_registration` accept the same optional list. Question configuration is
currently REST/admin UI only.

Order reads include `order_answers` with the question definition for translated display, including inactive
questions. Visitor account reads expose answers only alongside the caller's own existing order access.
The admin booking editor can enter/correct answers; admin lists/CSV and visitor order details show them.
Event guest-list CSV adds an `Order answers` column with Dutch question/value pairs. The all-matching admin
CSV uses the interface locale. Existing CSV formula escaping applies to answer text too. Audit records include
answer counts, never answer contents. Configuration and order writes serialize under the existing event lock.

Downgrading `009` to `008` drops the new definitions and answers while preserving registrations and products. Export visitor answers before rolling back. Retry decisions are in `docs/retry-safety.md`.


## Pydantic boundary conventions

External typed write payloads reject unknown fields so misspelled or stale keys
produce a validation error instead of a successful write that drops data. This
includes nested typed write records. Keep arbitrary JSON fields (preferences,
provider data, and versioned import documents) open according to their own
contracts; do not apply a request base to response models or identity-provider
claims. Clients must send the documented request fields rather than spread an
entire response object into a write.

Use `ConfigDict` for model configuration and `SettingsConfigDict` for
`BaseSettings`. Keep environment prefixes, settings sources, and initialization
behavior specific to each application. A dependency upgrade does not require
switching settings caching APIs.

Reuse constrained `Annotated` value types when fields have the same contract.
Concrete schemas own defaults, nullability, and field descriptions. Preserve the
difference between omitted fields and explicit `null` on partial updates. Use
`EmailStr` for user-entered email addresses, while retaining stored response and
identity-provider claim formats. Declare Pydantic directly when importing it and
request its `email` extra only when email validation is used.

These conventions change validation before a write is executed; they do not
change retry, ownership, or transaction semantics.

### Member overview (#1403)

`GET /api/people?role=member` includes `last_attended` (latest checked-in capsule-exchange
**event date**, not the check-in timestamp) and `inactivity_highlight`. Sort with
`sort=last_attended` (unknown dates last in both directions); filter with
`last_attended_before` (exclusive) and `last_attended_after` (inclusive), ISO dates.
An attendance index starts with registration person/check-in/event. The inactivity threshold
subtracts calendar months from the current UTC day and clamps month-end; equality, unknown
attendance and `inactivity_exempt` never highlight. Exemption notes stay admin-only.

Settings `member_limit` (1–2147483647) and `member_inactivity_months` (1–1200) are nullable,
advisory indicators; null disables them. Membership is never automatically ended or blocked.
Member create/update accepts `inactivity_exempt` and `inactivity_exempt_note` (up to 2000
characters); MCP supports the same fields and `set_member_indicators` replaces both settings.
Current members have unique nonempty, trimmed, case-insensitive emails; retired/anonymised
members and non-members may share them. Conflicts return `409 member_email_in_use` on
create, update, role grants, reactivation and merge. Migration 010 intentionally refuses an
existing conflicting dataset; resolve duplicates with the existing merge before migrating.


### Capsule-exchange stamp cards (#1405)

Admin REST operations (also available as admin-only MCP tools):

- `GET`/`POST /api/stamp-cards/types`, `PUT /api/stamp-cards/types/{id}`:
  list/create/replace a type (`name_nl`, optional `name_fr`/`name_en`, positive
  `box_count`, translated `reward_label_*`; responses add `archived_at`). Archive rather than
  deleting types; past cards retain snapshots.
- `PUT /api/settings` with `stamp_card_type_id` selects the type for new cards;
  explicit null clears it. MCP: `select_stamp_card_type`.
- `GET /api/stamp-cards/people/{person_id}` returns cards oldest first, their
  stamps (including registration IDs), and the optional reward record.
  MCP: `get_person_stamp_cards`.
- `PUT /api/stamp-cards/rewards/{id}` with `{"handed_out": true|false}` records
  hand-out or undoes it. MCP: `set_stamp_reward_handed_out`.
- `POST /api/stamp-cards/types/{id}/archive` and `/restore` (MCP `archive_stamp_card_type`, `restore_stamp_card_type`)
  stop or resume opening new cards of a type through `archived_at`; issued cards keep their type. Both are
  convergent. A type is never deleted, and the selected type must not be archived.
- MCP `list_stamp_card_types` and `save_stamp_card_type` mirror type operations.

Admin people lists, counts and CSV export accept `reward_due=true|false`; list
rows include a `reward_due` boolean derived from outstanding rewards across all
cards. Filtering happens before pagination and does not duplicate people.

QR and manual volunteer check-in, MCP `check_in` and registration updates returning `checked_in`
include nullable `stamp_progress` (`card_id`, `stamps`, `box_count`,
`reward_earned`). Only check-ins in `capsule_exchange` editions earn stamps.
The member gate belongs to #1404; stamping does not add a second membership
check or rewrite historical attendance when membership changes. No check-in
backfill runs at migration time.

The check-in transaction locks the registration then its person; stamp creation,
completion and reward creation commit together with attendance. Uncheck removes
the stamp and any earned reward, unless handed out (`stamp_reward_handed_out`).
Missing/inactive configuration conflicts with `stamp_card_type_not_configured`
or `stamp_card_type_unavailable`. Already-open cards still accept stamps after
their type is deactivated or the selected type is changed/cleared. A full card blocks a new card until its reward is handed out
(`stamp_reward_pending`), rolling back the attempted check-in. Undoing hand-out
is refused once a newer card exists (`stamp_card_has_successor`); this prevents
reopening an older card after the next one starts. Existing stamps and snapshots
never move between cards.

See `docs/retry-safety.md` for retry decisions and
`docs/decisions/934-data-retention-and-erasure.md` for retention. OpenAPI exposes
typed request/response schemas for the REST operations.

### Volunteer-only events and linked attendance polls (migration `010`)

An event's `volunteers_only` flag is independent of `members_only`. Public
registration and waitlist endpoints refuse volunteer-only bookings and direct
volunteers to their authenticated poll; admins can still enter bookings.
When both flags are set, answering yes requires both current roles.

In an edition's volunteer poll, admins can select a volunteer-only event for a
`yes_no` question (`event_id`; nullable). The event may belong to another edition,
so a festival's poll can include a later thank-you outing. Only the active
festival edition's poll appears in volunteer self-service, as before. Each event
can have one attendance question, and the link is immutable once answers or
poll-created bookings exist. Copies of questions never copy their event links.

A yes answer creates a confirmed registration for the answering volunteer's
Person and the stated party size. Subsequent saves update that same booking;
no or an admin-cleared answer cancels it, and yes after cancellation reuses it.
These are attendance-only bookings: they do not order products or map meal
choices to products. All booking/answer writes are atomic and share booking
audit, live updates and confirmation-outbox behavior. Admin/MCP answer entry
uses the same synchronization. Closed questions keep their existing confirmation
rules. Already-checked-in or net-paid bookings refuse attendance changes until
an admin resolves those records. Independent bookings are never silently
adopted or duplicated.

Poll-created registrations expose `poll_question_id`. Manage their party size,
status and person through the poll; ordinary booking notes, payment and check-in
operations remain available. Confirmed question deletion cancels and detaches
its registrations instead of erasing their history. Remove/unlink linked polls
before deleting their event/edition or removing volunteer-only access.

REST question create/update and MCP `create_poll_question`/`update_poll_question`
accept `event_id`; MCP `clear_event` explicitly clears the link. Admin and
volunteer question responses expose the link. See the retry-safety inventory
for stable error codes, lock order and reconciliation after timeouts.

### General request rate limit

`RATE_LIMIT_DEFAULT` is enforced by a global FastAPI dependency after routing,
including nested `include_router` routes. Each worker has an in-memory fixed-window
bucket per client IP and route template; methods and different IDs of one template
share that bucket. Trusted-proxy IP resolution uses the same `get_client_ip`
helper as the purpose-specific limits. A rejection is
`{"error": "Rate limit exceeded: 60 per 1 minute", "detail": "<same text>", "code": "rate_limited"}`
(`error` is kept for existing clients). `RATE_LIMIT_ENABLED=false`
disables only this general policy.

The token-gated check-in lookup and check-in endpoints are exempt and retain their
persistent per-registration and shared-IP limits. Mounted ASGI applications do not
inherit FastAPI dependencies: `/mcp` deliberately retains its own authentication
and integration-client rate policy, without this general IP limit. Unmatched
paths and framework documentation endpoints also do not execute the dependency.

Before deploying the #1497 enforcement fix, inspect access-log request rates per
client IP and route, especially shared NATs, polling clients and integrations.
Previously included-router routes silently bypassed the general policy, so the
fix can introduce new 429s. If a staged rollout is needed, keep
`RATE_LIMIT_ENABLED=false` while measuring traffic, then configure an appropriate
`RATE_LIMIT_DEFAULT` before enabling enforcement. This switch does not provide
log-only counting; use access logs for that assessment.

Rate-limit buckets, response headers, exemptions and rollout: [REST rate limiting](docs/RATE_LIMITING.md).

## Schema values and defaults (#1653)

Migration `012` records these decisions for the operational schema.

- Event clocks use SQL `TIME` with minute precision and no time zone. REST and
  MCP use `HH:MM`, with a nullable end time. The dashboard uses native time
  inputs. Historical blank end times become `NULL`. Correct any invalid
  times or sub-minute values before migration.
- Edition months use a validated set of calendar month keys. The dashboard
  offers localised month choices. The migration normalises case, surrounding
  spaces, and full Dutch and French month names to English keys. Correct any
  other legacy labels before migrating. The database check rejects them rather
  than guessing from an edition's event dates.
- Venue coordinates are independently nullable and bounded. The migration
  interprets the historical pair `(0, 0)` as missing because those columns used
  zero defaults without recording provenance. A single zero is preserved.
  New writes can explicitly store zero, including `(0, 0)`. A map pin or
  structured-data coordinates need both values.
- Optional public contact settings store `NULL` when blank. Configure them in
  the admin settings. Existing configured values survive the migration, and
  the public API represents cleared settings as empty strings. Legacy blank
  strings are retained in people, organisations, venue addresses, notes,
  scratchpads, and layout labels. Their search, erasure, import, or editor
  contracts already use blank strings to clear or identify an absent value.
  Translated optional content continues to use `NULL`.
- People email and its derived search column use 320 characters. The stamp
  reward actor uses 255 characters. The people search trigger is restored
  in the same transaction as the type change. Downgrading requires values to
  fit the previous lengths.
- Unconditionally required Dutch content uses `NOT NULL` alongside the
  non-blank checks. Optional Dutch descriptions and links remain nullable.
  Policy versions keep conditional Dutch content so an empty draft can be
  saved before publication.
- Keep `rooms.dimensions_placeholder` because the editor still needs to warn
  about unverified dimensions until someone measures the room. Keep existing
  area icon identifiers because they are also part of persisted, immutable
  floor-plan revisions and the public plan contract. The frontend maps them to
  Lucide at render time.
- Signage channels, templates and slides and stamp-card types now have creation
  and modification timestamps. Existing rows use migration time as the
  earliest known timestamp. Stamps are immutable check-in facts and already
  store their creation time, so they have no modification timestamp.

### Stored fields nothing used (#1656)

Migration `017` and the frontend clean-up settle the issue's list. Where a field was never read by a screen,
client or rule, it is removed end to end rather than surfaced.

| Field | Decision | Notes |
| --- | --- | --- |
| `Event.sortOrder` | Already removed | The backend never had `sort_order` on events (they sort by date and start time) and the dashboard type, form and mapper no longer carry it. |
| `people.visits_per_month` | **Removed** (column, REST/MCP, schemas, mocks) | No dashboard screen, export, Android or Pebble code and no rule read it; it could only be set through REST or MCP. The pre-upgrade backup is the only way to recover stored values. |
| `push_subscriptions.categories` / `event_ids` | **Removed** (columns, request and response fields) | The public UI always sent the placeholder category `system_test` and no events, and the composer and test send target every subscriber. Targeting needs an opt-in UI and a sender design first ([push decision](../docs/decisions/941-web-push-foundation.md)); it will add its own columns then, so no groundwork is kept and no follow-up issue is needed. A subscribe body that still carries either field is rejected with 422, so a browser tab loaded before the deploy fails to subscribe until it reloads. |
| `ItemDraft.active?` | Already removed | The draft type no longer exists; forms are typed from the generated request types. |
| Mapper fallbacks that contradict the API | Already removed | There are no per-field mappers: the generated types are the client types and responses are read as they arrive (see `AGENTS.md`), so no frontend code supplies a default for a field the schema marks required. |
| `Table.event_id` | Kept, derived | Not a column: a read-only projection of the table's layout event, as the API and floor-plan code need it. |
| `Layout.edition_id` | Kept, derived | Not a column: derived from the layout's event. |
| `edition_poll_options.edition_id` | **Removed** (column, index, foreign key); the API field stays | It copied the edition of the option's question and nothing kept the two in step. `EditionPollOption.edition_id` is now a read-only projection of the question's edition, so `PollOptionOut.edition_id` and the edition filter are unchanged. |

Dropping columns cannot fail on odd legacy values (an out-of-range `visits_per_month`, malformed targeting
JSON, an option whose edition disagrees with its question), so the upgrade needs no data repair. It discards
those values. Downgrading re-adds `visits_per_month` as `NULL`, the push columns as empty lists, and the poll
option edition rebuilt from its question, which also repairs any stale copy. Take a database backup before
upgrading if the old values matter.

### Fixed vocabularies (#1652)

Define fixed scalar database vocabularies in `app/core/vocabularies.py`.
Use the same type in the request and response schemas and pass it to
`vocabulary_check` in the model. Alembic revisions keep frozen copies of
allowed values so schema replay is independent of the running application.

Revision 013 preserves valid values. It maps unrecognised organisation and
table types to the existing defaults and unsupported locales to Dutch.
Unknown audit and consent provenance and delivery outcomes are recorded as
`unknown`. Historical audit aliases `oidc` and `visitor` map to `keycloak`
and `visitor_session`. Unrecognised delivery and export states become failed.
An unsupported export profile is set to the supported profile and marked failed
so the job is never retried under a different profile. Integration clients
with unknown roles are revoked, disabled, and assigned the volunteer role.
Downgrading removes the checks. It does not undo data repairs.


### Person role periods (#1649)

`person_role_periods` stores Member and Volunteer periods, with a nullable start
for unknown dates and a nullable end for an active role. Retirement closes a
period and keeps the person in the role directory. Removing a role closes the
period and marks it removed, preserving the history while excluding that role
from lists and counts. Anonymisation excludes the person from active lists.
REST and MCP still return `roles`, `retired_roles` and `role_history` from the
periods. Staff access comes from the identity provider.

A unique index on the open membership's trigger-maintained contact key protects
case-insensitive, trimmed addresses for non-anonymised members. The triggers
release the key on retirement, removal, anonymisation or deletion and refresh
it when the address changes. The parent record remains the source of the
address.

Revision `015` prefers usable role history and falls back to the legacy
role and retirement values. It maps Dutch and French aliases for both roles,
ignores unsupported values (including Visitor and Admin), and keeps an unknown
start when a date cannot be recovered. An invalid fallback retirement date
uses the migration day. If normalisation exposes a duplicate active member
email, the previously indexed member takes priority, followed
by the oldest record and then the person ID. Other memberships with that email
are closed on the migration day or their recorded start, whichever is later.

Take a database backup before upgrading. Downgrading to `014` reconstructs the
canonical JSON fields. Recovering discarded values, original spellings or
pre-normalisation conflicts requires restoring the pre-upgrade backup.

### Booking order lines (#1650)

Migration `014` moves orders to `registration_order_lines`. Each line keeps its
booked product identifier, names, price, category, unit, quantities and
visibility. Stock sums the indexed live product references from non-cancelled
bookings. Deleting a product clears the reference and preserves the booked line.
The API derives the delivery flag from the delivered and booked quantities.

`registrations.package_snapshot` retains the frozen package rules used to
recalculate bookings. A frozen node without a corresponding booked line retains
its own metadata. Apply migration `014` with the previous application stopped,
since it reads and writes the old columns.

The backfill preserves order and normalises the legacy delivery flag, missing
translated names and pre-purchasable package rules. It discards entries without
an identifiable product or positive quantity, clamps included and delivered
quantities to the booked quantity, and uses zero when neither the line nor its
snapshot has a valid booked price. Downgrading rebuilds the JSON columns from
the canonical lines and frozen rules. A pre-migration backup is needed to recover
the original shape or discarded or repaired data.

### Product inclusions (#1651)

A product bundles other products only through `inclusions` (an empty list means
none; `null` is rejected). Each entry has `product_id`, `quantity`,
`per_quantity`, `rounding` and `basis`. A `quantity` basis counts the units
ordered of the including product. A `guests` basis counts the booking's guests
and ignores the ordered quantity, so "one bottle per two guests" stays
`floor(guests / 2)` however many tables were booked.

Migration `016` converts the former `included_product_id` +
`included_per_guests` pair into an inclusion with `basis: "guests"` (`quantity`
1, `per_quantity` N, round down), in `products` and in the frozen package rules
of booked orders (`registrations.package_snapshot`), so included quantities for
existing bookings and new orders stay the same. It then makes
`products.inclusions` non-null and drops both columns. An explicit list always
won over the pair before, so it still does; unusable entries (a half-set pair,
a target outside the product's event or the product itself, entries without a
product or positive quantities, repeated targets) are discarded or repaired
rather than failing the upgrade, and quantities are capped at the request
limit. Apply it with the previous application stopped.

Because a bundle target is now an ordinary inclusion, deleting a product that
another product still includes is refused with 409 until it is removed from that
package; it no longer silently clears the link.

Downgrading restores the pair (and a null `inclusions`) for a product or frozen
package whose only inclusion is a single guest-based one-per-N entry; any other
guest-based entry keeps its `basis`, which the previous code ignores. Pairs or
entries discarded at upgrade need the pre-upgrade backup.

### People linked to accounts (#1655)

`people.user_id` (nullable, unique, `ON DELETE SET NULL`) says which sign-in
account owns a person. It replaces `people.oidc_subject`; the admin and MCP
volunteer endpoints keep their `oidc_subject` field, which now resolves to the
subject of the linked account (setting it creates the account row if that
subject never signed in; clearing it unlinks). `app/services/person_account.py`
is the only place that reads or writes the link: `person_for_account` answers
"which person is this account", `link_person` / `unlink_person` write it, and
`link_by_verified_email` is the one inferred link. See
[the authorization model](../docs/authorization-model.md#linking-people-to-accounts).

Migration `018` adds the column and backfills it in two passes, both written so
that odd, duplicate or ambiguous legacy data leaves the link empty instead of
failing or guessing:

1. **Subject link.** Each non-blank `people.oidc_subject` maps to the account
   holding that subject; a subject that never signed in gets an account row so
   the link is not lost. Blank and whitespace-only subjects are ignored.
2. **Verified-email link.** An account that still has no person is linked to the
   one person that holds its verified email (compared trimmed and
   case-insensitively) only when that address belongs to exactly one
   non-anonymised person, no other account has the same normalised address, and
   the person is unlinked, has no national register number or eID number and
   does not hold the volunteer role. A shared inbox, an unmerged duplicate, an
   anonymised record, a person with identity documents or a volunteer stays
   unlinked; an admin merge or link resolves it. `people.email` itself is never
   trusted: only the *account's* address is verified.

Apply it with the previous application stopped. Downgrading restores
`people.oidc_subject` from the linked account's subject. It is lossy: a person
linked to an email-only account loses that link, and the account rows created for
never-seen subjects are kept (harmless).

Public bookings find or create their person in
`people_service.find_or_create_public_person` with one rule: a non-anonymised
person with the same email (trimmed, case-insensitive) **and** name (case-folded,
whitespace collapsed). The phone number is not part of the key, so a retyped
number no longer creates a second person. A person linked to the signed-in
account wins, then the oldest match. An unauthenticated booking never overwrites
a stored value (a blank phone is filled in) and the response shows the number the
visitor typed, not the stored one. Merging two people moves the duplicate's link
to the survivor, refuses two different accounts (409 `person_account_conflict`),
and anonymising a person clears its link.
