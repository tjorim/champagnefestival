# Photo albums and the public gallery (#1807)

Photo albums per edition, shown on the public pages `/fotos` (`/en/photos`, `/fr/photos`) and `/fotos/<album>`. Step 7 of
#1670, and the only piece of it that publishes pictures of people. An admin creates an album for an edition, uploads
photos (the server resizes them and strips their metadata), writes alt texts and captions in Dutch, French and English,
puts the photos in order and publishes the album. Previous edition pages link to their albums.

## Decisions

| Question | Decision |
| --- | --- |
| Where do the files live? | The existing uploads volume on the VPS, in a **private** directory (`uploads/private/photo-albums`) behind the storage contract (`services/file_volumes.py`). Object storage (Cloudflare R2, Backblaze B2) is a later option that needs work in `tjorim/apps`; the file layer is one module (`album_photo_files`), so the backing store can change without touching callers |
| What is kept? | **Resized renditions only**: WebP at up to three widths (480, 960 and 1920 px, never wider than the source). The original upload is **discarded** after processing |
| Is metadata kept? | No. Every rendition is built from the decoded pixels alone: EXIF (GPS position, camera, software), XMP, comments and the embedded colour profile are not carried over. A colour profile is applied to the pixels first, so a wide-gamut photo keeps its colours in sRGB |
| How much? | A budget **per edition** (`PHOTO_ALBUM_EDITION_BUDGET_BYTES`, default 1 GiB, the sum of all renditions of all albums of the edition) and a maximum size **per photo** (`PHOTO_ALBUM_MAX_PHOTO_BYTES`, default 20 MiB, and 50 megapixels). The admin sees what the edition has used |
| Who can fetch a file? | Nobody by path: the directory is not served. The API serves a rendition only while its album is public (see below) and a file of an unpublished album is a 404 |
| What is an album's address? | Its **id** (`album_<time>_<random>`, `/fotos/album_1796176382436_02f30a31`). It never changes when the title does, is unique, and cannot be guessed from a title, so a draft is not found by trying names. The same choice as `/edities/{id}` |
| May the album of the *current* edition be published? | **Yes.** The album's own Publish control decides, so photos can be shown during or right after the festival without waiting for the edition to be archived. The archive's three rules (published, not current, ended) are *not* applied to albums. The album page links to its edition's page only when that edition has one (`edition_archived`), so the two never disagree |

## Who can see what

One rule, `photo_albums_service.is_public`: the album is **published**, **its edition is published** and **it has at
least one photo**. Everything visitors can reach goes through it: the list and detail endpoints, the pages and the
sitemap, the navigation link (`photos`), the album links on previous edition pages, and the photo files.

- An unpublished album, an album of an unpublished edition, an empty album and an unknown id all answer the same
  `404 photo_album_not_found`; a photo of any of them is the same `404 album_photo_not_found`.
- Unpublishing the album, unpublishing the edition or deleting the last photo hides everything at once (the routes read
  the flags on every request, and `If-None-Match` on a photo that is no longer public is a 404, never a 304).
- An album cannot be **published** without a photo (`400 photo_album_empty`). Deleting the last photo of a published
  album does not unpublish it, but it leaves the site (and the dashboard marks it "No photos").
- The admin sees every album and photo through admin-only routes (`GET /api/photo-albums/photos/{id}/{width}.webp`), so
  a draft can be checked before it is published.

## Files

### What may be uploaded

Decided by the **bytes** (`album_photo_files.process`), never by the client's `Content-Type` or the file name: a PNG,
JPEG or WebP signature, decoded far enough to be a real, still image of at most 50 megapixels. Anything else (SVG, HTML,
GIF, PDF, executables, an animated WebP) is refused. Stable errors, shown through `apiErrorMessage`:

| Code | Status | When |
| --- | --- | --- |
| `photo_unsupported_type` | 415 | not a PNG, JPEG or WebP |
| `photo_too_large` | 413 | over the per-photo limit, or more than 50 megapixels |
| `photo_invalid` | 400 | empty, damaged or animated |
| `photo_edition_budget_exceeded` | 413 | the upload would take the edition over its budget; nothing is written |
| `photo_album_empty` | 400 | publishing an album without a photo |
| `photo_order_stale` | 409 | a reorder list that is not the album's current photos |
| `photo_album_not_found`, `album_photo_not_found`, `edition_not_found` | 404 | unknown (or not public) record |

### Renditions

A photo becomes `width`-px-wide WebP files (quality 80) for every width of 480, 960 and 1920 that is clearly (at least
20 %) below the source width, plus the widest the source can give (capped at 1920 and never upscaled): a 3000 px photo
gives 480, 960 and 1920; a 1000 px photo gives 480 and 1000; a 400 px photo gives 400. A rendition is a row of
`album_photo_renditions` (`file`, `width`, `height`, `size_bytes`); `album_photos.size_bytes` is their sum, which is what
counts against the edition's budget. The orientation in the EXIF is applied before anything is dropped, so a portrait
photo is upright. A transparent PNG is flattened onto white.

### The storage contract

The four rules of [`file-storage-contract.md`](file-storage-contract.md) are the same `FileVolume` as the press kit and
the news images, tested for the albums in `tests/routers/test_photo_album_files.py`:

1. **Fresh name.** `<uuid>-<sha256>.webp`, opened with `xb`; a rendition is never rewritten or shared (the column is
   unique).
2. **Write before commit, delete after commit.** `album_photo_files.add` writes in the request's session and a rollback
   removes the files again; deleting a photo, an album or an edition defers deleting its files until the commit that
   dropped the last reference.
3. **Advisory lock 1807** (`album_photo_files.lock`) is taken first by every transaction that writes a file or drops a
   reference to one: an upload, a photo, album or edition delete and the reconciler. Resizing happens *before* the lock,
   so a slow upload never holds it. Text edits, publishing and reordering change no file and do not take it. Deleting an
   edition takes 1224 (artwork) and then 1807.
4. **No dot-entries.** Names never start with a dot, and the reconciler only touches names that match
   `album_photo_files.NAME`.

After a crash, from `backend/`: `uv run python -m app.services.album_photo_files` removes unreferenced files (under lock
1807). After a restore, run it with the other reconcilers.

### Serving, caching and takedown

`GET /api/album-photos/{photo_id}/{width}.webp` (public; `Content-Type: image/webp`, `X-Content-Type-Options: nosniff`,
a sandboxing `Content-Security-Policy`, the content hash as `ETag`) is the only way to a file. It is **exempt from the
general 60-requests-a-minute limit** of the API: a gallery page shows dozens of photos, which would use up a visitor's
allowance on their own.

It carries `Cache-Control: public, max-age=3600`: **a browser or cache may keep a photo for up to one hour**
(`photo_albums_service.PHOTO_CACHE_SECONDS`). The public lists and details are cached for 60 seconds. This is the
lifetime the privacy text states:

- **Unpublishing** an album (or its edition) makes every photo URL a 404 at the origin at once and keeps the files, so
  the album can be published again. Copies already served stay in caches for at most an hour.
- **Deleting** a photo, an album or an edition deletes its files after the commit, with the same one-hour tail in caches.
- A photo that was removed stays in the **backups** made before the removal until those expire.

Request data never becomes a filesystem path: the file name comes from the database and must match the managed
pattern, and the width in the URL only selects a rendition of that photo.

## Privacy and takedown

Consistent with [`decisions/934-data-retention-and-erasure.md`](decisions/934-data-retention-and-erasure.md): the tables
hold no names, tags, faces or locations (no personal-data column), so the retention schedule of #934 does not apply to
them; a published album stays while it is part of the festival's archive and a photo goes earlier on request. Nothing is
tracked about who looked at a photo.

- **Removal request.** Every album page ends with a link, "Are you in a photo and would you like us to remove it? Get
  in touch." (`photos_removal`, nl/fr/en), to the contact form of the landing page (`#contact`), the way the press kit
  page links its enquiries. It is in the server-rendered fragment as well. The request is handled by an admin who deletes
  the photo (or unpublishes the album) in the dashboard; the files go after the commit and caches within the hour above.
- **Privacy note on every album** (`photos_privacy_note`), linking to the privacy policy.
- **Privacy policy paragraph.** The policy is versioned in the database (`policies`, `policy_versions`) and published
  versions are immutable; the repository only keeps snapshots and drafts
  ([`public-documents/`](public-documents/README.md)). This change therefore **does not publish a new policy version**.
  The paragraph, in Dutch, French and English, is in
  [`public-documents/privacy/event-photos/`](public-documents/privacy/event-photos/) and in the proposed
  [`draft-v2`](public-documents/privacy/draft-v2/), and it should be published through the policy editor (new draft,
  paste, preview, publish) **before the first album is published**; then update the snapshot table in
  `public-documents/README.md` as that document describes.

## API

- `GET /api/photo-albums?edition_id=` (admin): every album, published or not, newest edition first (no photos).
  `GET /api/photo-albums/{id}`: one album with its photos. `GET /api/photo-albums/storage`: the limits and what each
  edition has used.
- `POST /api/photo-albums` (admin): a draft for an edition, without photos. `PUT /api/photo-albums/{id}`: partial update,
  also publish and unpublish (the edition does not change). `DELETE /api/photo-albums/{id}`.
- `POST /api/photo-albums/{id}/photos` (admin, multipart `file`): **one** photo, `201`, or `200` with the existing photo
  when the same bytes are already in the album. `PUT`/`DELETE /api/photo-albums/{id}/photos/{photo_id}`: alt texts
  and captions, delete. `POST /api/photo-albums/{id}/photos/reorder`: `{ordered_ids}` naming every photo exactly once; the
  first is the cover.
- `GET /api/photo-albums/published?locale=nl|fr|en` (public, 60 s): public albums, newest edition first, with the title in
  the locale, the cover and the count. `GET /api/photo-albums/published/{id}?locale=`: one album with every photo and its
  renditions (`/api/album-photos/{photo_id}/{width}.webp`).
- MCP: `list_photo_albums`, `get_photo_album`, `create_photo_album`, `update_photo_album` (`published`),
  `delete_photo_album`, `update_album_photo`, `reorder_album_photos`, `delete_album_photo`. Photos need bytes, so they are
  uploaded in the dashboard.

The retry-safety decisions are in [`retry-safety.md`](retry-safety.md): in short, each photo is its own request and the
same bytes are the same photo, so an upload can be repeated.

## Pages

- `/fotos`, `/en/photos`, `/fr/photos`: the albums as cards (cover, title, edition, count), newest edition first. A 404
  and out of the sitemap while no album is public. The navigation links it from the same moment (`usePublishedPages`).
- `/fotos/{id}` (and the other locales' slugs): description, a grid of lazy, responsive photos (`ResponsiveImage` with a
  `srcset` of the renditions), their captions, the privacy note, the removal link and the way back (to the edition page
  when it has one, and to the gallery). Both are in the page registry (`public_page_photos.py`), readable without
  JavaScript (with real `<img>` elements, alt texts and captions, escaped), with their own title, canonical and hreflang
  links, and in the sitemap, one entry per public album. The share image of an album is its cover.
- The page of a previous edition lists its public albums under "Photos" (browser and server-rendered).
- **The viewer** (`PhotoLightbox`) is the Base UI `Dialog` of `components/ui`, so there is no new dependency: modal, focus
  is trapped inside and returns to the thumbnail that opened it, Escape closes. Arrow keys, Home and End move between
  photos, and so do the two buttons (`aria-disabled` rather than `disabled`, so focus is never lost at either end) and a
  horizontal swipe. Nothing animates (no slide or fade), and the buttons' colour transition is off under
  `prefers-reduced-motion`. It shows the largest rendition, the caption and "Photo 3 of 40", and warms the neighbours.
  The whole gallery is a lazy route chunk.
- Alt text: the photo's own text in the visitor's language (Dutch when missing), else "Photo 3 of <album>". The dashboard
  marks photos without a Dutch alt text.

## Dashboard

"Photo albums" in the Content group (`PhotoAlbumsManagement`): the albums with their edition, photo count and size, the
"Unpublished", "No photos" and "Edition not published" badges and the NL/FR/EN translation badges, the usual
`PublishUnpublishButton` (disabled while the album has no photo), edit, delete and "Photos of ...". The album dialog picks
the edition (fixed afterwards), a Dutch title (French and English optional) and descriptions. "Photos of ..." opens a panel
under the list (`AlbumPhotosPanel`): what the edition has used, a multi-file field, **a result per file** (queued,
uploading, uploaded, already in this album, failed with the translated reason and a button to try that file again), and the
photos as a grid with the "Cover" and "No alt text" badges, move earlier/later (one request with the complete order), a
dialog for the alt texts and captions in three languages, and delete. Thumbnails are read through the admin route with the
session and loaded when they come near the viewport. Unpublished rows are marked by badges, not dimmed.

## What `tjorim/apps` has to do

The directory is new, private and has its own lock, so the infra stack needs a change before the first photo is uploaded
(added to [tjorim/apps#374](https://github.com/tjorim/apps/issues/374)):

- make `uploads/private/photo-albums` writable by the API with `PHOTO_ALBUM_ROOT=/app/uploads/private/photo-albums`
  (`infra/champagnefestival.env.example`), and **do not route it in Caddy**;
- make `scripts/backup-vps.sh` take advisory lock **1807** together with 1194, 1224, 1261, 1805 and 1806, hardlink and
  archive the directory like the others and include it in the restore check;
- route the page paths `/fotos`, `/en/photos`, `/fr/photos` and the album pages below them (`/fotos/*`, `/en/photos/*`,
  `/fr/photos/*`, plus the slugs the other locales redirect) to the API (tjorim/apps#373,
  `decisions/992-live-public-render.md`). The photos themselves are under `/api/*`, which is already routed.

Until the backup change is deployed, the pages and the dashboard work without photos; an upload would be written to a
directory the backup does not know about, so do not upload photos in production before then.
