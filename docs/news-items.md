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

## What `tjorim/apps` has to do

The directory is new, and so is the lock, so the infra stack needs a change before the first image is
uploaded (tracked in [tjorim/apps#374](https://github.com/tjorim/apps/issues/374)):

- mount `uploads/public/news` writable by the API in the persistent public volume, with
  `NEWS_IMAGE_PUBLIC_ROOT=/app/uploads/public/news` (`infra/champagnefestival.env.example`);
- route `/uploads/news/*` to that directory in Caddy with the headers of the artwork route
  (`Cache-Control: public, max-age=31536000, immutable`, `X-Content-Type-Options: nosniff`) or to the API;
- make `scripts/backup-vps.sh` take advisory lock **1805** together with 1194, 1224 and 1261 while it pins
  its snapshot, hardlink the new directory like the other volumes and include it in the archives and the
  restore check;
- route the page paths to the API (tjorim/apps#373, `decisions/992-live-public-render.md`).

Until that is done the page and the dashboard work without images; an upload would be written to a directory
the backup does not know about, so do not upload images in production before the backup change is deployed.
