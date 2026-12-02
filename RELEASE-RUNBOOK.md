# Release Runbook

Supplement to the release process steps in `AGENTS.md`. Covers ownership, pre-release migration sign-off, post-deploy verification, and rollback procedures.

## Release ownership

| Step | Owner |
|---|---|
| Version bump + CHANGELOG entry | Author of the release PR |
| Tag push (`vX.Y.Z`) | Repository maintainer (tjorim) |
| CI green sign-off | Author confirms all checks pass in `release.yml` |
| Draft release publish | Repository maintainer (tjorim) |
| Explicit VPS deployment (independent of release publication) | Repository maintainer (tjorim) |
| Post-deploy verification | On-call volunteer / release author |
| Rollback decision | Repository maintainer (tjorim) |

## Pre-release: migration checklist

For every release that includes Alembic migrations, complete this before merging to `main`:

1. **Identify migrations** — list new revision files in `backend/alembic/versions/` not present in the previous release.
2. **Review downgrade** — confirm every new migration has a `downgrade()` function. If `downgrade()` raises `NotImplementedError` or is a no-op, document that rollback requires a database restore.
3. **Assess data loss** — note any `DROP COLUMN`, `DROP TABLE`, or destructive `ALTER` in the downgrade path. These require a pre-deploy backup before proceeding.
4. **Record downgrade command** — add a comment in the PR description or CHANGELOG entry:
   ```
   Migration rollback: alembic downgrade <previous_revision_id>
   ```
   Replace `<previous_revision_id>` with the `down_revision` value of the first new migration.
5. **Take a backup** — before applying migrations in production, snapshot the database:
   ```bash
   # Run from the VPS or a host with access to the Postgres container
   docker compose -f /opt/apps/infra/compose.yaml exec -T postgres pg_dump -c -U postgres champagnefestival > backup-$(date +%Y%m%d%H%M%S).sql
   ```

## Release notes that need a coordinated deploy

- **Migration `023` (#1798):** the public edition payloads (`/api/editions/active`, `/upcoming`) carry `is_current` instead of `active`. Installed Android apps older than this release cannot decode the edition screen's response, so ship the new APK before or together with the deploy, and avoid deploying on an event day. Stop the previous release before migrating: old code selects the renamed `active` columns.
- **Migration `024` (#1803):** additive (`editions.published`, default `false`). Existing editions stay unpublished, so the previous editions pages appear only after an organiser publishes an ended edition in the dashboard. Route the new page paths (`/edities`, `/edities/*` and the English and French slugs, listed in `docs/decisions/992-live-public-render.md`) to the API in `tjorim/apps` first; without it the pages still render client-side, but the sitemap entries and server-rendered metadata fall back to the static shell. Downgrading drops the column, which unpublishes every edition.

- **Migration `025` (#1802):** additive (`content_pages`, seeded with two unpublished drafts). Nothing becomes public until an admin writes and publishes a page in the dashboard section "Pages". Route the six page paths (`/geschiedenis`, `/praktisch`, `/en/history`, `/en/practical-information`, `/fr/histoire`, `/fr/pratique`, listed in `docs/decisions/992-live-public-render.md`) to the API in `tjorim/apps` first; without it the pages still render client-side, but the sitemap entries and server-rendered metadata fall back to the static shell. Downgrading drops the table and with it the text of both pages: take a backup first if the text should be kept.
- **Migration `026` (#1816):** the public edition payloads (`/api/editions/active`, `/upcoming`) carry `published` instead of `active` on every event. Installed Android apps older than this release cannot decode the edition screen's response, so ship the new APK before or together with the deploy, and avoid deploying on an event day. Stop the previous release before migrating: old code selects the renamed `events.active` column. Visitors see the same events and bookable events before and after.
- **Migration `027` (#1805):** additive (`news_items`, empty). Nothing becomes public until an admin adds and publishes a press mention in the dashboard section "In the news". Before images are uploaded, `tjorim/apps` must route `/uploads/news/*`, mount `uploads/public/news` writable by the API and make the backup take advisory lock 1805 and archive that directory (tjorim/apps#374, `docs/news-items.md`); route the three page paths (`/in-de-pers`, `/en/in-the-news`, `/fr/dans-la-presse`, listed in `docs/decisions/992-live-public-render.md`) to the API first, or the page still renders client-side but its sitemap entry and server-rendered metadata fall back to the static shell. Downgrading drops the table and with it every mention: take a backup first if they should be kept; the image files stay on disk.
- **Migration `028` (#1806):** additive (`press_kit_items`, empty, and the `press` text page seeded as an unpublished draft). Nothing becomes public until an admin uploads a file, publishes the download in the dashboard section "Press kit" or publishes the introduction in "Pages". Before files are uploaded, `tjorim/apps` must make the backup take advisory lock 1806 and archive the **private** directory `uploads/private/press-kit` (tjorim/apps#374, `docs/press-kit.md`); do not route that directory in Caddy, the API serves a file only while its item is published. Route the three page paths (`/pers`, `/en/press`, `/fr/presse`, listed in `docs/decisions/992-live-public-render.md`) to the API first (tjorim/apps#373), or the page still renders client-side but its sitemap entry and server-rendered metadata fall back to the static shell. Downgrading drops the table and with it every download and the introduction text: take a backup first if they should be kept; the files stay on disk.
- **Migration `029` (#1807):** additive (`photo_albums`, `album_photos` and `album_photo_renditions`, empty). Nothing becomes public until an admin creates an album, uploads photos and publishes it in the dashboard section "Photo albums", **and** the edition is published. Before photos are uploaded, `tjorim/apps` must make the backup take advisory lock 1807 and archive the **private** directory `uploads/private/photo-albums` (tjorim/apps#374, `docs/photo-albums.md`); do not route that directory in Caddy, the API serves a photo only while its album is public. Route the page paths (`/fotos`, `/en/photos`, `/fr/photos` and the album pages below them, listed in `docs/decisions/992-live-public-render.md`) to the API first (tjorim/apps#373). **Before the first album is published, publish the privacy policy paragraph about event photos** (`docs/public-documents/`); this release does not publish a policy version. Downgrading drops the three tables and with them every album, photo text and reference to a file: take a backup first if they should be kept; the files stay on disk until `python -m app.services.album_photo_files` removes them.

## Post-deploy verification checklist

Publishing a draft does not deploy the VPS. From `/opt/apps`, run
`scripts/upgrade-apps.sh champagnefestival` (or the infra deploy playbook). Both
build the latest `origin/main`, which may be newer than the published tag.
Record the previous commit and migration revision before deploying. Run these
checks after that explicit deploy completes:

- [ ] **Health endpoint** — `curl -sf https://champagnefestival.tjor.im/api/health` returns HTTP 200.
- [ ] **Frontend loads** — open `https://champagnefestival.tjor.im` in a browser; the page renders without console errors.
- [ ] **Public registration flow** — submit a test registration (use a clearly fake name) and confirm the confirmation appears.
- [ ] **Outbox worker** — confirm the separately supervised `python -m app.services.worker` service is healthy, then verify the test registration's confirmation job reaches `delivered` in `GET /api/outbox` and the email arrives.
- [ ] **Admin login** — navigate to `/admin`, click **Login**, complete OIDC auth, and confirm the dashboard loads.
- [ ] **Check-in token scan** — scan or manually enter a known check-in token; confirm guest lookup succeeds.
- [ ] **Version visible** — `curl -sf https://champagnefestival.tjor.im/api/health | jq '{version, commit}'` matches `cat /opt/apps/champagnefestival/VERSION` and `git -C /opt/apps/champagnefestival rev-parse HEAD` from the build. A release version alone does not identify the deployed commit.

If any check fails, proceed to the relevant rollback section below.

## Rollback: frontend

The frontend is served as static files from `/srv/champagnefestival` on the VPS, managed by the infra stack in `/opt/apps/infra`.

1. **Select the previous good source commit** in `/opt/apps/champagnefestival`:
   ```bash
   cd /opt/apps
   git -C champagnefestival switch --detach <previous-good-commit>
   (cd champagnefestival/frontend && CI=true pnpm install --frozen-lockfile && pnpm build)
   ```
   Caddy serves this checkout's `frontend/dist`. Use the recorded source commit;
   do not assume the previous release tag was the previous deployment.
2. **Verify** — re-run the frontend checks. Do not run the normal upgrade script
   or deploy playbook for a pinned rollback: they switch back to `origin/main`.

## Rollback: backend

The backend runs in Docker on the VPS, managed by the infra stack in `/opt/apps/infra`.

### 1. Revert the application

Images are built locally, not pulled by CalVer tags. Select the recorded
previous good commit, review migration compatibility, then build both services:

```bash
cd /opt/apps
git -C champagnefestival switch --detach <previous-good-commit>
metadata="$(python3 scripts/deployment-metadata.py --format shell)"
eval "$metadata"
docker compose -f infra/compose.yaml build champagnefestival-api champagnefestival-worker
```

If required, downgrade or restore the database using the rebuilt image before
starting old code. Then apply both services:

```bash
docker compose -f infra/compose.yaml up -d champagnefestival-api champagnefestival-worker
```

The durable outbox worker must use the same source commit as the API. The
production infra stack owns its separate supervised service; do not run it as
an in-process API task. Do not use the normal deploy commands for a pinned
rollback: they select `origin/main`.

### 2. Roll back Alembic migrations (if schema changed)

Only needed if the release included database migrations.

```bash
# Identify the target revision from the pre-release migration checklist
docker compose -f /opt/apps/infra/compose.yaml run --rm champagnefestival-api alembic downgrade <previous_revision_id>
```

> **Data-loss warning:** if the downgrade path drops columns or tables, data written since the upgrade is permanently lost. Restore from the pre-deploy backup instead:
> ```bash
> docker compose -f /opt/apps/infra/compose.yaml exec -T postgres psql -U postgres champagnefestival < backup-YYYYMMDDHHMMSS.sql
> ```

### 3. Verify

Re-run the full post-deploy verification checklist against the rolled-back version.

## Rollback: both (full revert)

If both frontend and backend must be rolled back simultaneously (e.g., a breaking API contract change):

1. Follow the backend rollback steps first to restore the API.
2. Follow the frontend rollback steps to restore the previous static build on the VPS.
3. Verify the health endpoint, frontend load, and registration flow together.
