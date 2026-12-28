# Champagnefestival

## What it is

The official website, reservation and check-in system for the Champagnefestival — a React/Vite frontend with a
FastAPI backend, an event-day Android app and an experimental Pebble companion. The backend's OpenAPI document is the
source of truth for the frontend's generated API types.

## Quick start

### Prerequisites

| Tool | Purpose | Install |
|---|---|---|
| Node.js (see `frontend/.node-version`) + pnpm (see `packageManager` in `frontend/package.json`) | Frontend | [nodejs.org](https://nodejs.org) / [pnpm.io](https://pnpm.io) |
| Python 3.15+ + uv | Backend | [uv install](https://docs.astral.sh/uv/getting-started/installation/) |
| Docker (optional) | Containerised backend, PostgreSQL | [docs.docker.com](https://docs.docker.com) |

Toolchain versions and coordinated rollout: [Node and pnpm toolchain](docs/toolchain.md).

### Run locally

```bash
# Backend (Terminal 1)
cd backend
cp .env.example .env          # configure DATABASE_URL + OIDC settings
uv sync                       # install dependencies
uv run alembic upgrade head   # run database migrations
uv run uvicorn app.main:app --reload

# Frontend (Terminal 2)
cd frontend
pnpm install
pnpm dev
```

- Frontend dev server: <http://localhost:5173>
- Backend API + docs: <http://localhost:8000/docs>

The frontend dev server proxies `/api/*` to the backend automatically.

### Local admin sign-in without Keycloak

Set the same `DEV_AUTH_BYPASS_TOKEN` for both processes (the value below is a
local development example):

```bash
# backend/ — Terminal 1, after configuring the database and running migrations
ENVIRONMENT=development DEV_AUTH_BYPASS_TOKEN=dev-token uv run uvicorn app.main:app --reload

# frontend/ — Terminal 2
DEV_AUTH_BYPASS_TOKEN=dev-token pnpm dev
```

Open <http://localhost:5173/admin> in your own browser; it is already signed in
as the fixed development user with admin and volunteer roles. No special login
URL, Playwright window or local Keycloak is needed. Restart Vite after changing
the variable. Omit it from both processes to use normal Keycloak sign-in.

This runs only in the Vite development server: it seeds the browser session and
adds the real bypass token to proxied API requests on the server. Production
builds and `pnpm preview` do not enable it, and the real token is not injected
into HTML. The backend refuses bypass authentication outside development.

## Development commands

```bash
# Frontend (cd frontend)
pnpm dev                 # Vite dev server
pnpm typecheck           # paraglide + api:check + tsc -b
pnpm lint && pnpm format:check
pnpm build
pnpm api:generate        # regenerate openapi.json, src/api-schema/ and src/api-client/ (needs uv)

# Backend (cd backend)
uv run uvicorn app.main:app --reload
uv run ruff check . && uv run ruff format --check . && uv run ty check .
uv run alembic upgrade head
```

The full command list, with what CI runs, is in [AGENTS.md](AGENTS.md#commands).

## Testing

```bash
(cd frontend && pnpm test)         # Vitest
(cd frontend && pnpm test:e2e)     # Playwright (see frontend/e2e/README.md)
(cd backend && uv run pytest)      # SQLite by default; PostgreSQL via TEST_DATABASE_URL
```

See [Testing in AGENTS.md](AGENTS.md#testing) for the bundle, UI-inventory and locale checks.

## Project layout

```text
champagnefestival/
├── frontend/      # React + Vite SPA (TypeScript, pnpm)  → see frontend/README.md
├── backend/       # FastAPI REST API (Python, uv)         → see backend/README.md
├── android/       # Event-day Android app
├── pebble/        # Experimental Pebble companion
├── docs/          # Contracts, decisions, product audit
├── DEPLOYMENT.md  # VPS + Caddy deployment guide
└── AGENTS.md      # Repo-specific contributor guidance
```

## Deployment and release

- Bump the version in the root `VERSION` file (CalVer `YYYY.MM.MICRO`, e.g. `2026.7.1`)
  — frontend, backend, and Android all derive from it; see "Release" in `AGENTS.md`.
- Add a matching `CHANGELOG.md` entry header: `## [YYYY.MM.MICRO] - YYYY-MM-DD`
- Push tag `vYYYY.MM.MICRO` to trigger the draft release workflow.
- Publish the generated draft release to trigger the production deploy.

See **[DEPLOYMENT.md](./DEPLOYMENT.md)** for the production VPS + Caddy setup.

## Contributing and docs

- **[AGENTS.md](./AGENTS.md)** — repository layout, commands, conventions, CI and release process
- **[frontend/README.md](./frontend/README.md)** — commands, project structure, i18n, code style
- **[backend/README.md](./backend/README.md)** — setup, tests, migrations, API overview, deployment options
- [Architecture and source layout](docs/ARCHITECTURE.md)
- [Documentation guide](docs/README.md) — operational contracts, current product work and architectural decisions
- [UI dependency and component maintenance](docs/ui-maintenance.md)


### Product notes

The UI uses **organisation** (Dutch **organisatie**, French **organisation**)
for producers, sponsors and vendors, covering companies and associations.
See the [terminology and upgrade guidance](docs/organization-change-review.md#terminology-and-upgrade).

Organisation contacts can request an emailed sign-in link at `/me`
and view their own bookings and organisations through one email session. Organisation
access follows the current contact email, using the email session or a
Keycloak token with an explicitly verified email. Keycloak remains authoritative
for staff roles. Both-method account unification is tracked in #1209.
See [manager API documentation](backend/README.md#organization-manager-self-service-1192)
and the [design decision](docs/decisions/1192-organization-manager-login.md).

Organisation contacts can propose website and description changes from `/me`;
admins review them in the Organisations tab before publication. Configure the optional
`ORGANIZATION_REVIEW_RECIPIENT` shared mailbox and run the existing outbox worker for
submission notifications. See [organization review and API documentation](docs/organization-change-review.md).

Organisation managers can upload logos for administrator review; administrators
can publish their own uploads immediately. PNG, JPEG and WebP uploads are
validated and re-encoded, and pending files stay in private storage.
See [logo upload setup, API and recovery](docs/organization-logo-upload.md) for
local directories, production volume requirements and cleanup operations.

Administrators upload each edition's flyer, hero photo and sharing image from
the edition card; they go live without a deployment and drive the maintenance
page, the Refresh hero and the home page's `og:image`/JSON-LD image. See
[edition artwork](docs/edition-artwork.md) for limits, storage and recovery.

Organisation editors can request editable description drafts from the optional
self-hosted translation service. Nothing is saved until a person saves or submits
it. See [configuration and API contract](docs/organization-description-translation.md).
