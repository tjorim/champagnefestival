# Press kit (#1806)

An admin-managed list of downloads for journalists (logos, edition artwork, press texts), shown on the public page
`/pers` (`/en/press`, `/fr/presse`). Step 7 of #1670. The page shows the managed introduction text (the content
page `press`), the published downloads in their manual order with file type and size, and a link to the contact
section. There are no detail pages and no registration anywhere on it.

## Data

`press_kit_items` (migration `028`, model `app.models.press_kit.PressKitItem`):

| Column | Notes |
| --- | --- |
| `id` | `press_<time>_<random>`, server generated |
| `title_nl` (required), `title_fr`, `title_en` | translated, at most 200 characters; a missing translation falls back to Dutch |
| `description_nl`, `description_fr`, `description_en` | optional, at most 2000 characters; each falls back to Dutch on its own |
| `file` | the managed storage name `<uuid>-<sha256>.<ext>`, **never exposed** by the API and never a URL |
| `file_type`, `file_size` | media type found by sniffing the bytes, and their length |
| `position` | manual order (0..N-1), unique through a deferrable constraint like `faq_items` |
| `published` | the one visibility flag, default `false` (Publish / Unpublish, see `frontend-ui.md`) |

The table keeps three promises itself: a blank Dutch title, a published item without a file, and a file whose
type or size is missing (or the other way round) are all refused (`ck_press_kit_items_*`).

The introduction is the managed text page `press` (`content_pages`, edited and published in the dashboard section
"Pages" like History): `content_page_defs.PRESS` has `standalone=False` because no page of its own shows it, the
press kit page does. Migration `028` seeds it as an unpublished draft (idempotent, `ON CONFLICT DO NOTHING`); the
application also creates a missing row at startup. The navigation links the page while the intro **or** at least
one download is published; with neither, the page is a 404 and not in the sitemap.

## Unpublished files are not downloadable

News images are served straight from a directory, so anything in it is public. That does not satisfy "unpublished
files are not downloadable by URL". The press kit therefore keeps its files in a **private** directory that no web
server maps to a URL, and the API is the only way to a file:

- `PRESS_KIT_ROOT` (default `./uploads/private/press-kit`) is **not** under `uploads/public`, and Caddy must not
  route any path to it.
- `GET /api/press-kit/{id}/download` (public) answers only while the item is `published` **and** has a file.
  Unpublished, unknown and file-less items all give the same `404 press_kit_item_not_found`, so a probe learns
  nothing. Unpublishing takes effect at once: the route reads `published` on every request.
- The file name in the URL is the item's id, never the storage name; the storage name is read from the database,
  must match the managed pattern and be a plain file (not a symlink) in the directory. Request data selects an item
  but never becomes a filesystem path.
- `GET /api/press-kit/{id}/file` (admin) serves the same file whether or not it is published, so an admin can check
  it before publishing (the dashboard's download button).

Responses carry `Content-Disposition: attachment; filename="<safe>.<ext>"` (the Dutch title reduced to
`[a-z0-9-]`, at most 80 characters, plus the extension of the sniffed type, so a title can never put a path, a quote
or a different extension in the header), `Content-Type` of the sniffed type, `X-Content-Type-Options: nosniff`,
`Content-Security-Policy: default-src 'none'; sandbox`, and `Cache-Control: no-cache` with the content hash as
`ETag`: a cache revalidates on every download (a `304` while published and unchanged, a `404` once unpublished).

Downloads need no Caddy route of their own: `/api/*` goes to the API. The private directory is in the apps backup
(see "In production" below).

## What a file may be

Decided by the bytes (`app.services.press_kit_files.validate`), never by the client's `Content-Type` or the file's
name; both are ignored.

| Kind | Signature | Further check |
| --- | --- | --- |
| PNG, JPEG, WebP | magic bytes | decoded far enough to be a real image (Pillow, format pinned to the signature), at most 100 megapixels |
| PDF | `%PDF-` at byte 0 | none |
| ZIP | `PK\x03\x04` at byte 0 | readable central directory and at least one entry; never extracted, so a bomb costs nothing |

Anything else is refused: SVG and HTML (script), executables, Office documents, GIF, an empty ZIP. Files are stored
exactly as uploaded (a journalist wants the original logo; image metadata is kept, so strip it before uploading what
should not be shared). At most **25 MiB**. Stable errors: `press_kit_file_unsupported_type` (415),
`press_kit_file_too_large` (413), `press_kit_file_invalid` (400, a damaged or empty file).

## API

- `GET /api/press-kit` (admin): every item, every language, in display order, with `file_type` and `file_size`.
- `POST /api/press-kit` (admin): a draft without a file. `PUT /api/press-kit/{id}`: partial update, also publish and
  unpublish (`published: true` without a file is `400 press_kit_file_required`). `DELETE /api/press-kit/{id}`.
- `POST /api/press-kit/{id}/file` (admin, multipart `file`): upload or replace.
- `POST /api/press-kit/reorder` (admin): `{ordered_ids}` naming every item exactly once; a stale or partial list is
  `409 press_kit_order_stale`, a duplicate `400`.
- `GET /api/press-kit/published?locale=nl|fr|en` (public, `Cache-Control: public, max-age=60`): published items
  with the title and description resolved for the locale, `file_type`, `file_size` and `download_url`.
- MCP: `list_press_kit_items`, `create_press_kit_item`, `update_press_kit_item` (`published` publishes or
  unpublishes), `delete_press_kit_item` and `reorder_press_kit_items`. Files need bytes, so they are uploaded in the
  dashboard.

Other stable errors: `press_kit_item_not_found` (404). The retry-safety decisions are in `retry-safety.md`.

## File storage

The files follow [`file-storage-contract.md`](file-storage-contract.md) exactly. The four rules are written once in
`app.services.file_volumes.FileVolume` (the news images use it too) and `tests/routers/test_press_kit_files.py`
tests each one for the press kit:

1. **Fresh name.** `<uuid>-<sha256>.<ext>`, opened with `xb`; uploading the same bytes twice gives two names.
2. **Write before commit, delete after commit.** `press_kit_files.add` writes in the request's session and a
   rollback removes the file again; `retire` defers deleting the previous file until the commit that dropped its last
   reference (replacing a file, deleting an item).
3. **Advisory lock 1806.** `press_kit_files.lock` (`pg_advisory_xact_lock(1806)`) is taken first by every
   transaction that writes a file or drops a reference to one: upload, delete and the reconciler. Validation happens
   before the lock, so a slow upload never holds it. Text edits, publishing and reordering change no file or reference
   and do not take it.
4. **No dot-entries.** Names never start with a dot, and the reconciler only touches names that match
   `press_kit_files.NAME`, so the backup's `.backup-snapshot/` link directory is left alone.

After a crash or a logged deletion failure, from `backend/`:

```sh
uv run python -m app.services.press_kit_files
```

removes unreferenced files; it takes lock 1806, so it cannot race an upload. After a restore, run it with the other
reconcilers (`file-storage-contract.md`, "After a restore").

## In production

The infra stack (`tjorim/apps`, deployed with tjorim/apps#374 and #376) provides what the files need:

- `uploads/private/press-kit` is a persistent volume writable by the API only, with
  `PRESS_KIT_ROOT=/app/uploads/private/press-kit`. It has **no Caddy route or mount**, and must not get one;
- the apps backup (`scripts/backup-vps.sh`) takes advisory lock **1806** with the other upload locks, archives the
  directory with the database, and the restore verification checks it.

The directory and the lock key are part of the [storage contract](file-storage-contract.md): do not move the one or
renumber the other without changing the backup. The page paths need no route of their own
([`decisions/992-live-public-render.md`](decisions/992-live-public-render.md#routing-in-tjorimapps)).
