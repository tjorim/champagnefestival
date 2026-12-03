# Press mentions: "In the news" (#1805)

An admin-managed list of press mentions, shown on the public page `/in-de-pers` (`/en/in-the-news`,
`/fr/dans-la-presse`). Step 6 of #1670. A mention is a link to an article on another site: there are no
hosted articles and no detail pages.

## Data

`news_items` (migration `027`, model `app.models.news.NewsItem`):

| Column | Notes |
| --- | --- |
| `id` | `news_<time>_<random>`, server generated |
| `title_nl` (required), `title_fr`, `title_en` | translated; a missing translation falls back to Dutch |
| `outlet` | the newspaper or site, not translated |
| `published_on` | the date of the **article**, not of the entry; the page is ordered by it, newest first |
| `url` | `http://` or `https://`, at most 2048 characters (see below) |
| `excerpt_nl`, `excerpt_fr`, `excerpt_en` | optional, at most 2000 characters; each falls back to Dutch on its own |
| `image` | optional managed path `/uploads/news/<uuid>-<sha256>.jpg` |
| `published` | the one visibility flag, default `false` (Publish / Unpublish, see `frontend-ui.md`) |

Nothing is public until `published` is true: an unpublished item is in no endpoint, page, sitemap entry or
menu link. Order is by `published_on` (then `created_at`), so reordering means editing the date.

## Addresses

The request schemas (`app.schemas.news.validate_press_url`) accept only an absolute `http(s)` address with a
host and no user name or password, with no whitespace or control characters, at most 2048 characters. A
`javascript:`, `data:`, `file:`, `mailto:`, scheme-relative or relative address is a 422, on create and update
alike. The table refuses the same through `ck_news_items_url_scheme`. The page renders each link with
`target="_blank"` and `rel="noopener noreferrer"`, and the frontend checks the scheme once more before it
renders a link.

## API

- `GET /api/news` (admin): every item, every language, newest article first.
- `POST /api/news` (admin): create; unpublished unless `published` is true. `PUT /api/news/{id}`: partial update,
  also publish and unpublish. `DELETE /api/news/{id}`: delete the item and its image file.
- `POST /api/news/{id}/image` (admin, multipart `file`) and `DELETE /api/news/{id}/image`.
- `GET /api/news/published?locale=nl|fr|en` (public, `Cache-Control: public, max-age=60`): published items with
  the title and excerpt resolved for the locale.
- `GET /uploads/news/{name}` (public): managed JPEGs only, immutable, `nosniff`.
- MCP: `list_news_items`, `create_news_item`, `update_news_item` (`published` publishes or unpublishes) and
  `delete_news_item`. Images need bytes, so they are uploaded in the dashboard.

Stable error codes: `news_item_not_found` (404), `news_image_unsupported_type` (415), `news_image_too_large`
(413), `news_image_invalid` (400), `news_image_shape` (422). The retry-safety decisions are in
`retry-safety.md`.

## Image storage

The image follows [`file-storage-contract.md`](file-storage-contract.md) exactly; the four rules are written once in
`app.services.file_volumes.FileVolume` (shared with the press kit, [`press-kit.md`](press-kit.md)),
`app.services.news_images` declares the volume and `tests/routers/test_news_images.py` tests each one:

1. **Fresh name.** `<uuid>-<sha256>.jpg`, opened with `xb`; uploading the same bytes twice gives two names.
2. **Write before commit, delete after commit.** `news_images.add` writes the file in the request's session; a
   rollback removes it again. `retire` defers deleting the previous file until the commit that dropped its
   last reference (deleting an item, replacing or clearing its image).
3. **Advisory lock 1805.** `news_images.lock` (`pg_advisory_xact_lock(1805)`) is taken first by every
   transaction that writes a file or adds or drops a reference to one: upload, clear, delete and the
   reconciler. Encoding happens before the lock, so a slow upload never holds it.
4. **No dot-entries.** Names never start with a dot, and the reconciler only touches names that match
   `NAME`, so the backup's `.backup-snapshot/` link directory is left alone.

The image is validated like the edition artwork (PNG, JPEG or WebP, at most 10 MiB and 40 megapixels, static,
EXIF-transposed, transparency flattened onto white, re-encoded as a metadata-free JPEG) with its own shape
rules: at least 240 × 120 pixels, at most three times as wide as tall and at most twice as tall as wide, scaled
down to fit 1200 × 1200.

Configure `NEWS_IMAGE_PUBLIC_ROOT` (default `./uploads/public/news`). It is a **sibling directory in the same
persistent public volume** as `uploads/public/organizations` and `uploads/public/editions`.

After a crash or a logged deletion failure, from `backend/`:

```sh
uv run python -m app.services.news_images
```

removes unreferenced files; it takes lock 1805, so it cannot race an upload. After a restore, run it with the
other reconcilers (`file-storage-contract.md`, "After a restore").

## In production

The infra stack (`tjorim/apps`, deployed with tjorim/apps#374 and #376) provides what the images need:

- `uploads/public/news` is a persistent volume writable by the API, with
  `NEWS_IMAGE_PUBLIC_ROOT=/app/uploads/public/news`;
- Caddy serves `/uploads/news/*` from it, files only: a found file is
  `Cache-Control: public, max-age=31536000, immutable`, every response carries `X-Content-Type-Options: nosniff`
  and a sandboxing `Content-Security-Policy`, and a missing file is a 404;
- the apps backup (`scripts/backup-vps.sh`) takes advisory lock **1805** with the other upload locks, archives the
  directory with the database, and the restore verification checks it.

The directory and the lock key are part of the [storage contract](file-storage-contract.md): do not move the one or
renumber the other without changing the backup. The page paths need no route of their own
([`decisions/992-live-public-render.md`](decisions/992-live-public-render.md#routing-in-tjorimapps)).
