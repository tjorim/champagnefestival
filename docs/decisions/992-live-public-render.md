# Live backend rendering of the public pages (#992, #1801)

Implemented in PR #1015. Infrastructure routing and the frontend mount shipped
in `tjorim/apps#209`. The backend serves live metadata and crawler-visible content
from database state; React replaces the fallback content when it mounts.

## Shell and content

The frontend build owns the document, theme bootstrap and hashed asset names.
The backend reads `index.html` from `FRONTEND_DIST_PATH` (default `../frontend/dist`),
rechecking its modification time so frontend deployments are picked up without
an API restart. Missing or unreadable builds return 404.

`<!--ssr:head-->` and `<!--ssr:content-->` are fragment slots. Existing title,
description, Open Graph, Twitter, canonical and language metadata are rewritten
rather than duplicated. `/` includes active-edition metadata and FAQ/schedule text;
`/privacy` includes the published policy for the requested locale. `/en` and `/fr`
select the home-page language; `/en/privacy` and
`/fr/privacy` select the privacy language (#1418). Unprefixed render routes
use Dutch. Query-string locale selection has been removed: the site had not
gone live, so no compatibility aliases or redirects are needed. The client
retains saved/browser-language fallbacks on unprefixed pages. Canonical,
Open Graph and hreflang URLs use the matching document paths.

Interpolated text and attributes are escaped. Policy Markdown uses the shared
sanitising renderer. JSON-LD escapes script-breaking characters. Server fragments
provide readable content; they do not reproduce the interactive UI or require
React hydration. Their wrapper styling is independent of Bootstrap.

### Pre-mount visibility (#1419)

The server fragment wrapper has the `site-server-content` class. An inline
`components` layer rule in the frontend shell hides it with `display: none`
while `html[data-app-pending]` is present. The synchronous bootstrap in the head
sets that attribute before the body can paint, which prevents unstyled fallback
text from flashing and shifting the page when React replaces it. The application
clears it on mount (`MarkAppMounted` in `main.tsx`). The bootstrap also clears it
when a script fails to load or after eight seconds, so the readable fragment is
restored rather than leaving a blank page if the application never mounts. The
rule targets only the disposable fragment, not React's root.

Without JavaScript the attribute is never set, so FAQ/schedule and published policy
text retain their readable inline layout. The text remains in the HTML response
for crawlers; JavaScript-rendering crawlers see the final application content.
We retain `createRoot`: reproducing the interactive UI on the server for hydration
would be a substantially larger change. First contentful paint now reflects the
application appearing; eager-bundle performance is separate work.

The server marks its JSON-LD with `data-ssr-jsonld="true"`; the client suppresses
its duplicate when that marker exists. Both builders share the
[edition fixture](../fixtures/jsonld-edition.json), with contract tests using
Europe/Brussels time. Tests also compare backend translation snippets to the
frontend messages to prevent drift.

## Cache and invalidation

Renders are cached per route and locale for 60 seconds, with
`Cache-Control: public, max-age=60`. Relevant FAQ, edition/event and policy
publication writes emit PostgreSQL `NOTIFY` in their transaction. A dedicated
listener expires cached renders across API processes. Policy draft saves do not
invalidate published content. TTL remains the freshness bound if a notification
is missed.

Failed refreshes serve the last successful render and log the failure. Cold-cache
failures propagate when no successful value exists. These read routes introduce
no application write or automatic write retry.

## Page registry and sitemap (#1801)

Step 3 of the multi-page site (#1670) replaced the two hard-coded handlers with a registry.
A page is one `PublicPage` in `backend/app/services/public_page_defs.py`
(types and URL rules: `public_page_registry.py`):

- `key` and a `slugs` mapping with a slug per locale. Dutch is unprefixed, English and French
  use `/en` and `/fr`, so `history` / `geschiedenis` / `histoire` serve `/geschiedenis`,
  `/en/history` and `/fr/histoire`. The empty slug is the site root. A dynamic page puts
  `{name}` in its slugs (`edities/{id}`, `photos/{album}`); every locale shares the values.
- `render`: an async function returning `RenderedPage` (title, description, escaped fragment
  for `<!--ssr:content-->`, optional head fragment and sharing image, and the language the
  content is written in). It raises `NotFoundError` for an unpublished or unknown instance.
- `list_instances`: the published instances (`PageInstance` with params and an optional
  `lastmod`), which is what the sitemap lists. Unpublished means not listed and a 404.
- `changefreq` and `priority` for the sitemap.

Adding a page to `PUBLIC_PAGES` is the whole change: routes, canonical URL, `hreflang`
alternates (every locale plus `x-default`, the Dutch URL), the sitemap entry and the readable
no-JavaScript fragment follow. Later pages (text pages #1802, editions #1803, news #1805,
photos #1807) only add their own definition. Registry validation (a slug per locale, the same
placeholders in every locale, no two pages answering one path) runs at import and in tests.

Each locale answers its own slug and redirects the other locales' slugs to it with a 301
that keeps the query string (`/en/geschiedenis` -> `/en/history`). The frontend router must use
the same slugs; it is not changed by this issue (see #1799 and #1800).

`GET /sitemap.xml` is generated from the same registry: one `<url>` per published instance and
locale, each with reciprocal `xhtml:link` alternates, cached like a page. It replaces the static
`frontend/public/sitemap.xml`; `robots.txt` still points at it. A renderer that raises
`NotFoundError` now drops its cache entry instead of serving a stale copy, so unpublishing a page
takes effect on the next request. The not-found answer is itself remembered for 30 seconds, at most
1024 of them (#1826), so repeated requests for an unknown id do not reach the database; an
invalidation forgets them, and without one a newly published page can stay a 404 for those 30 seconds.

## Previous editions pages (#1803)

Step 4 of #1670 registers two pages in `backend/app/services/public_page_editions.py`:

| Page | Dutch | English | French | Instances |
| --- | --- | --- | --- | --- |
| `editions` (list) | `/edities` | `/en/editions` | `/fr/editions-precedentes` | one while at least one edition is public, else none and a 404 |
| `edition` (detail) | `/edities/{id}` | `/en/editions/{id}` | `/fr/editions-precedentes/{id}` | one per public edition, with the edition's last update as `lastmod` |

An edition is public only when it is `published`, not `is_current` and has ended (its last
programme date, the published events that are not volunteers-only, is before today).
`app.services.past_editions_service` is the one place that rule lives; the renderer, the lister and
`GET /api/editions/past[/{id}]` all call it, so an unpublished, current, unfinished or unknown edition
is a 404 that looks the same for each cause and never appears in the sitemap. Writes to an edition
already notify the render cache (`commit_or_conflict`), and the 60-second TTL bounds a missed
notification. The fragment lists the edition's name, dates, venue, programme, producers and sponsors
by level as plain escaped text (no JSON-LD: a finished edition offers nothing to book). Visible text
comes from `frontend_i18n_snippets.py` (month names, edition type, section titles), kept equal to the
frontend messages by `tests/services/test_jsonld_service.py`.

Caddy must route `/edities`, `/edities/*`, `/en/editions`, `/en/editions/*`,
`/fr/editions-precedentes` and `/fr/editions-precedentes/*` to the API, and also the slugs the other
locales redirect (`/en/edities`, `/fr/editions` and so on, see the printed route list), with the usual
static fallback on a 404.

## Managed text pages (#1802)

Step 5 of #1670 registers one page per row of `content_pages` in `backend/app/services/public_page_content.py`
(the pages that exist, with their slugs, are listed in `app.services.content_page_defs`):

| Page | Dutch | English | French | Instances |
| --- | --- | --- | --- | --- |
| `history` | `/geschiedenis` | `/en/history` | `/fr/histoire` | one while the page is published with Dutch text, else none and a 404 |
| `practical-information` | `/praktisch` | `/en/practical-information` | `/fr/pratique` | the same |

`app.services.content_pages_service.find_published` is the one place the rule lives (published and has Dutch text);
the renderer, the lister and `GET /api/content-pages/published[/{key}]` all use it, so a draft is a 404 for
everyone and never in the sitemap. The title, body and language come from `ContentPage.localized`: a language is
used only when both its title and its body have text, otherwise the page reads in Dutch and `<html lang>` says
so. The fragment is the sanitised Markdown from `app.services.policy_markdown.render_markdown` (the privacy
policy's renderer: no raw HTML, no images, `http`/`https`/`mailto` links with `rel="noopener noreferrer
nofollow"`) under an escaped `<h1>`; the meta description is the first 160 characters of its plain text. Edits
notify the render cache in the same transaction. The slugs are fixed per key in code, so the navigation
(`frontend/src/config/navigation.ts`), the router and this registry agree; a test compares them.

Caddy must route `/geschiedenis`, `/praktisch`, `/en/history`, `/en/practical-information`, `/fr/histoire` and
`/fr/pratique` to the API, and also the slugs the other locales redirect (`/en/geschiedenis`, `/fr/history` and so
on, see the printed route list), with the usual static fallback on a 404 (routing is tracked in tjorim/apps#373).
## Producers and sponsors page (#1804)

`backend/app/services/public_page_participants.py` registers one more page:

| Page | Dutch | English | French | Instances |
| --- | --- | --- | --- | --- |
| `participants` | `/producenten` | `/en/producers` | `/fr/producteurs` | one while at least one producer or sponsor is listed, else none and a 404 |

`app.services.participants_service` derives the list from the lineups of
`past_editions_service.load_public_editions` (the one rule for a public edition) and serves it as
`GET /api/editions/participants` too. Only `producer` and `sponsor` lineup entries are listed (vendors and
the co-organiser are not on the edition pages either); the role and sponsor level are the entry's, never
`organizations.type`. An organisation archived after an edition still took part, so it stays listed, as on
the edition pages; archiving only stops new use. The logo is `organizations.image`, the accepted public
logo (a proposal waits in `organization_changes`), the website is returned only when it is an http(s)
address, and the contact person and contact details never leave the service. `lastmod` is the latest
change of a listed edition or organisation, and updating, deleting or accepting a logo for an
organisation notifies the render cache, as an edition write does.

Caddy must route `/producenten`, `/en/producers` and `/fr/producteurs`, and the slugs the other locales
redirect (`/en/producenten`, `/fr/producers` and so on), to the API, with the usual static fallback on a
404. They are fixed paths, so no prefix matcher is needed. Tracked in tjorim/apps#373.

## In the news (#1805)

`backend/app/services/public_page_news.py` registers the press mentions page:

| Page | Dutch | English | French | Instances |
| --- | --- | --- | --- | --- |
| `news` | `/in-de-pers` | `/en/in-the-news` | `/fr/dans-la-presse` | one while at least one press mention is published, else none and a 404 |

`app.services.news_service.list_published` is the one place the rule lives (`published` is true); the
renderer, the lister and `GET /api/news/published` all use it, so an unpublished mention is in no page, API
response or sitemap entry. The fragment lists the mentions newest article first under a heading per year
(`<h1>` title, lead, then `<h2>` years): each title links to the publisher's own page with
`rel="noopener noreferrer"` (only `http(s)` addresses exist, enforced by the request schema and by
`ck_news_items_url_scheme`), followed by the outlet, the date as text and the excerpt. Title and excerpt are
resolved for the locale, each falling back to Dutch on its own. `lastmod` is the latest `updated_at` of a
published mention. Every write notifies the render cache in its transaction, so a published or unpublished
mention shows within the request, and the page and endpoint carry `Cache-Control: public, max-age=60`. The
slugs equal `newsPageItem` in `frontend/src/config/navigation.ts`; a test compares them. The mention's
optional image is a file-backed upload under `docs/file-storage-contract.md` (lock 1805,
`docs/news-items.md`); the fragment does not show it.

Caddy must route `/in-de-pers`, `/en/in-the-news` and `/fr/dans-la-presse`, and the slugs the other locales
redirect (`/en/in-de-pers`, `/fr/in-the-news` and so on, see the printed route list), to the API, with the usual
static fallback on a 404. They are fixed paths, so no prefix matcher is needed. Tracked in tjorim/apps#373.
Uploaded images are served from `/uploads/news/`, which needs its own route, volume entry and backup lock
(tjorim/apps#374, see `docs/news-items.md`).

## Press kit (#1806)

`backend/app/services/public_page_press.py` registers the press kit page:

| Page | Dutch | English | French | Instances |
| --- | --- | --- | --- | --- |
| `press` | `/pers` | `/en/press` | `/fr/presse` | one while the introduction text or at least one download is published, else none and a 404 |

The introduction is the managed text page `press` (`content_page_defs.PRESS`, `standalone=False` so the text pages
do not also register it as a page of its own, with the same slugs). The renderer reads
`content_pages_service.find_published` and `press_kit_service.list_published`, the one place each rule lives, so
an unpublished intro or download is in no page, API response or sitemap entry. The fragment is `<h1>`, the lead, the
intro (marked with its `lang` when it fell back to Dutch), then the downloads as links to
`/api/press-kit/{id}/download` with their file type and size as text, and a link to the contact section; there is no
registration or booking text. `lastmod` is the latest `updated_at` of the intro or a published download. Every write
notifies the render cache in its transaction, and the page carries `Cache-Control: public, max-age=60`. The slugs
equal `pressPageItem` in `frontend/src/config/navigation.ts` and `PRESS_PATHS` in the router; tests compare them.

Caddy must route `/pers`, `/en/press` and `/fr/presse`, and the slugs the other locales redirect (`/en/pers`,
`/fr/press` and so on), to the API, with the usual static fallback on a 404 (tjorim/apps#373). The files need **no**
route: they sit in a private directory and are served by the API at `/api/press-kit/{id}/download` only while their
item is published (`docs/press-kit.md`); the backup needs lock 1806 and the new directory (tjorim/apps#374).

## Photo albums (#1807)

`backend/app/services/public_page_photos.py` registers two pages:

| Page | Dutch | English | French | Instances |
| --- | --- | --- | --- | --- |
| `photos` | `/fotos` | `/en/photos` | `/fr/photos` | one while at least one album is public, else none and a 404 |
| `photo-album` | `/fotos/{id}` | `/en/photos/{id}` | `/fr/photos/{id}` | one per public album (`id` is the album's stable id), unknown, unpublished and empty ones are a 404 |

Both read `photo_albums_service.list_public` and `get_public`, the one place the rule lives (album published, edition
published, at least one photo), so an unpublished album is in no page, API response or sitemap entry. The list fragment is
`<h1>`, the lead and one link per album with its cover (a real, lazy `<img>`), edition and photo count; the album fragment
is `<h1>`, the edition and count, the description, every photo as a `figure` (alt text or "Photo 3 of <album>", caption,
all escaped), the privacy note and its link, the request-removal link to the contact section and the way back; there is no
registration or booking text. The previous edition fragment gains a "Photos" section linking its public albums. `lastmod` is
the latest `updated_at` of the album or one of its photos, and the share image of an album page is its cover. Every write
notifies the render cache in its transaction and the pages carry `Cache-Control: public, max-age=60`. The slugs equal
`photosPageItem` in `frontend/src/config/navigation.ts` and `PHOTOS_PATHS`/`PHOTO_ALBUM_PATHS` in the router; tests compare
them.

Caddy must route `/fotos`, `/en/photos`, `/fr/photos`, **`/fotos/*`, `/en/photos/*`, `/fr/photos/*`** and the slugs the
other locales redirect (`/en/fotos`, `/fr/fotos`, `/photos` and so on, with their `/*` below) to the API, with the usual
static fallback on a 404 (tjorim/apps#373). The photos need **no** route: they sit in a private directory and are served
by the API at `/api/album-photos/{id}/{width}.webp` (already under `/api/*`) only while their album is public
(`docs/photo-albums.md`); the backup needs lock 1807 and the new directory (tjorim/apps#374).

## Deployment

The API needs a read-only mount of the same frontend build Caddy serves.
Caddy must route every path the registry answers, and `/sitemap.xml`, to the API,
with a fallback to its static file server on a backend 404; other frontend paths retain normal SPA routing.
The production stack lives in the separate infrastructure repository.

### Routing requirements for `tjorim/apps` (#1801)

Today the registry answers `GET` on exactly these paths:

- `/`, `/en`, `/fr` (home) and `/privacy`, `/en/privacy`, `/fr/privacy` (unchanged from #1418)
- `/sitemap.xml` (new: it was a static file served by Caddy)

Every page added later adds its own paths, each locale under its own prefix, and also the slugs
of the other locales (they answer with a redirect). A dynamic page adds a pattern such as
`/edities/*` (the previous editions pages, #1803). The text pages (#1802) are fixed paths. The list can be printed from the registry:

```bash
cd backend && uv run python -c "from app.routers.public_pages import PUBLIC_PAGES; from app.services.public_page_registry import page_routes; [print(r.pattern) for r in page_routes(PUBLIC_PAGES)]"
```

Since the list grows with the site, route by exact path matcher for the fixed pages and by
prefix (`/edities/*`, `/en/editions/*`, `/fr/editions/*`, and so on) for the dynamic ones, always with the
static fallback on a 404. `/sitemap.xml` must go to the API before the static file handler. Deploy
the routing first: while the API does not yet answer `/sitemap.xml`, the 404 fallback serves the
old static file, whereas shipping this change before the routing leaves the sitemap pointing at a
file that no longer exists. Verify on staging with `curl -i https://<host>/sitemap.xml` (an
`application/xml` body with the six home and privacy URLs once the policy is published) and
`curl -I https://<host>/en/privacy`.

Deploy the additive routing in [tjorim/apps#296](https://github.com/tjorim/apps/issues/296)
before releasing #1418’s path-based hreflang and sitemap. The sitemap lists
all published documents with reciprocal language alternates.

## Offline (#1808)

Which rendered pages the public service worker keeps is decided per page in
[`docs/frontend-ui.md`, "Offline policy of the public pages"](../frontend-ui.md#offline-policy-of-the-public-pages-1808):
the landing page, History and Practical information are saved; news, press kit, photos, previous editions, producers and
the privacy policy are not, and an offline visitor opening one gets a translated message. The server-rendered HTML of
every page is unchanged; the worker serves the saved app shell only when there is no connection.
