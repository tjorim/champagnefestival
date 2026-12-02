# Frontend UI and themes

The frontend uses Tailwind v4, owned Base UI primitives in
`frontend/src/components/ui/`, and Lucide SVG icons. Bootstrap and react-select
are no longer dependencies. This guide consolidates the completed theme,
dialog, public-widget, icon and Bootstrap-removal work (#1105, #1107, #1108,
#1110 and #1111); migration inventories remain in Git history.

## Cascade layers

`frontend/src/styles/tailwind.css` declares layers in increasing precedence:
`theme`, `base`, `vendor`, `components`, `utilities`.

- `theme` contains Tailwind theme variables.
- `base` contains preflight, the fixed `--base-*` palette, semantic `--surface-*`
  tokens and document defaults. The defaults restore the heading, paragraph,
  list, link and policy-markdown styling the app needs above preflight.
- `vendor` contains Leaflet CSS.
- `components` contains owned stylesheets, `data-slot` rules and runtime themes.
- `utilities` contains unprefixed Tailwind utilities, without `!important`.

Utilities override normal component and theme rules. Unlayered CSS overrides
all layers, so new stylesheets must declare a layer. Layer order takes precedence
over selector specificity; broad resets in an owned theme can override vendor
rules even if those rules use classes. Keep resets in preflight/base rather than
adding universal theme selectors. Within `components`, bundled sheets precede
the appended theme link and specificity decides ties.

Use semantic colours from `tailwind.css`. The four shadcn Oxlint rules enforce
known classes, semantic colours and the absence of arbitrary values/inline styles.
Owned class namespaces are explicitly allowed in `oxlint.config.ts`; there is no
generated allow-list or frozen exception baseline. Dynamic geometry, image
ratios and validated saved colours use narrow, explained lint exceptions.
`safeRoomColor()` validates saved hex colours and provides a neutral fallback.

Generate primitives only as needed with `pnpm dlx shadcn@latest add <component>`
from `frontend/`, using the checked-in `components.json` (`base-vega`, Lucide,
Tailwind v4). Own and restyle the source; do not reinitialise the theme.
Use `@/lib/utils` for `cn`. See [AGENTS.md](../AGENTS.md#styling-and-ui) for contributor
commands and styling conventions.

## Runtime themes and portals

`frontend/src/config/visualThemes.json` owns theme metadata. Vite injects it into
synchronous pre-paint code and React imports the typed registry. Storage failure
falls back to Refresh; pre-paint code also sets browser chrome colours.
`data-visual-theme` selects the public stylesheet. Refresh, Classic, Riviera and
Cuvée map theme variables through semantic surface tokens; Remuage maps its
`--rem-*` palette to those tokens directly. Millésime (an editorial paper-and-ink
theme with a numbered two-column section layout from 992px) maps its `--mil-*`
palette to the same shared tokens and uses only system fonts. Rosé (blush, plum
and one raspberry accent; pill buttons, bubble-shaped countdown units and curved
cards) maps its `--rose-*` palette to the shared tokens in the same way. Affiche
(a poster of flat blue, red and yellow blocks with ink outlines, `--aff-*`) also
replaces the page top: `components/affiche/AfficheHero.tsx` renders a grid of
tiles with the title, mascot, dates, countdown, venue and a running band of
producer names, so the at-a-glance strip and the countdown in Next Festival are
left out for that theme. Billet (the festival as an admission ticket on a
midnight-blue page, `--billet-*`, system fonts only) changes the layout as well:
`components/billet/BilletHero.tsx` is a portrait ticket that sits in its own
column from 1100px and stays in view while the sections scroll beside it, and
`components/billet/BilletProgramme.tsx` replaces the tabbed schedule with every
day side by side.

Fonts are self-hosted: Inter is declared in `src/styles/fonts.css` and Fraunces (Cuvée, Rosé and Affiche)
in their theme stylesheets, all from `public/fonts` (see its README). Do not add a
third-party font stylesheet; it sends the visitor's address to that service.

`data-theme-mode` drives the dark variant: Refresh, Millésime and Rosé follow the
system (Millésime's dark "ink" and Rosé's dark "soirée" variants are keyed on
`html[data-theme-mode="dark"]`),
Classic and Billet are dark, and Riviera, Cuvée, Remuage and Affiche are light. The admin scope uses
`data-theme-scope="admin"` and `data-theme-mode="dark"` with its own fixed
semantic palette; entering admin does not change the public document mode.

Wrap admin portal content, including popovers and backdrops, in
`AdminThemeScope`. A class on the trigger does not scope a portal. Public portals
inherit the visitor theme. Popup surfaces use semantic popover tokens rather
than page-background tokens, and dialog/popup layer tokens place them above
navigation. Dialog viewports scroll tall forms while Base UI locks document
scrolling; Combobox menus sit outside the scrolling viewport.

## Forms, dialogs and selection

Form state, validation, mutations and save callbacks stay with domain callers.
`AdminFields` associates labels, descriptions and errors; `PublicFields` adds
`data-public-form` hooks and public select portals follow the visitor theme.
UI primitives do not change write ownership or [retry safety](retry-safety.md).

Base UI owns focus trapping, initial focus, return focus, Escape and outside
interaction. Controlled roots route dismissal through the caller's hide
callback and can cancel closing through Base UI change-event details.

`ConfirmModal` exposes an `alertdialog` with a title and description. While
confirmation is pending, dismissal controls and Escape are blocked. Errors keep
it open; success closes it; closing clears old errors. Backdrop dismissal is
allowed while idle. Warning, primary and danger confirmations use warning,
default and destructive Button variants respectively, including focus and
pending states.

Person pickers retain debounced server search, selected values, clear controls
and loading feedback. Disable client filtering of server-filtered results.
Edition organisation pickers support grouped active/archived entries, selected
archived values, local search, multiple selection and removable chips. Compare
options by stable IDs across query refreshes. Picker inputs need translated
accessible labels even when the menu is portalled.

Event forms reset on opening or changing event/edition IDs, rather than whenever
an object or date-array identity changes. Reopening discards abandoned edits;
standalone event dates retain their edition-date synchronisation. Settings
refresh pristine forms while preserving dirty contact drafts during unrelated
maintenance refreshes. A successful save establishes a pristine baseline only
if no newer edits arrived while that save was pending.

## Public page shell (#1799)

Every public page renders inside one layout route, `public-layout` in
`frontend/src/app/router.tsx`, whose component is `PublicShell`
(`src/app/layout/PublicShell.tsx`). The shell owns the skip link, `Header` or
`HeaderClassic`, `PublicOfflineNotice`, `AnnouncementBanner`, `Footer`, the
bubbles easter egg and the preview `ThemeSwitcher`; a page supplies only its own
`<main id="main-content">`. The landing page (`/`, `/en`, `/fr`, marked with
`staticData.publicHome`) is the first child and `/privacy` (and its `/en`, `/fr`
variants) the second. Standalone utility routes (`/check-in`, `/venue-plan`,
`/me`, `/admin` and the email pages) keep `StandaloneRoute` and its own navbar.
Unknown paths still show the landing page, through `PublicShellFrame`. While
maintenance mode is on, the landing page shows its placeholder without the
header and footer; inner pages keep the shell.

- **Inner pages** wrap their content in `PublicPage` (`src/app/layout/PublicPage.tsx`):
  a `main` landmark holding `PageHeader` (a breadcrumb back to the landing page,
  the `h1` title and an optional lead) and the suspended, error-bounded content.
  The page header never carries a registration call to action; the festival is free
  to enter. A page that adds `PublicPage` needs no header or footer code of its own.
- **Navigation**: `navigationItems` in `src/config/navigation.ts` is the one list the
  header, `MobileMenu` and footer read, through `useNavigationItems`. An item is a landing-page
  anchor (`kind: "anchor"`, optionally hidden by `isVisible`, as Other events is while there
  is nothing to show) or a page link (`kind: "page"`, with a slug per locale, for example
  `{ nl: "geschiedenis", en: "history", fr: "histoire" }`, matching the backend's public
  page registry). A page link appears only when its id is in `usePublishedPages()`, so the
  menu never links to a page that does not exist. `usePublishedPages` asks each page's own
  source: `editions` (Previous editions, #1803) is published while `GET /api/editions/past`
  lists at least one edition, `participants` (Producers, #1804) while
  `GET /api/editions/participants` lists at least one organisation, `news` (In the news, #1805)
  while `GET /api/news/published` lists at least one press mention, `press` (Press kit, #1806)
  while the text page with that key is published or `GET /api/press-kit/published` lists at least
  one download, `photos` (Photos, #1807) while `GET /api/photo-albums/published` lists at least one album, and `history` and `practical-information` (managed text pages, #1802) while
  `GET /api/content-pages/published` lists them; each stays out while its request is pending or fails. The current
  page's link carries `aria-current="page"` and is underlined (`site-nav-link`,
  `site-mobile-link` and the footer links), which reads in every theme without a
  per-theme rule. The "My orders" entry (#953) stays out until its email gate passes, and no
  entry presents registering as the way in.
- **Grouping**: with page links present, the header groups the landing sections under one
  "This edition" menu button (`NavigationSectionsMenu`, a Base UI Menu: arrow keys, Escape
  and focus return come with it) and the mobile menu lists the pages and then a labelled
  "This edition" list. Without page links the sections stay a flat row, so nothing changes
  until the first page ships. The footer always lists pages and then sections.
- **Anchors**: on the landing page the navigation stays `#section`; on an inner page
  `useNavigationItems` and the brand link prefix the landing page's localised path
  (`/en#faq`) through `PublicShellProvider`, which also carries the current path. Components
  outside the shell fall back to plain anchors. The landing page scrolls to the fragment
  once its content has rendered (`useScrollToHash`), because the browser's own scroll runs
  before the sections exist.
- **Theme variant**: `useVisualTheme` reads the variant from `<html data-visual-theme>`
  through `useSyncExternalStore`, so the shell's switcher and the landing page's
  themed top (Affiche's tile grid, Billet's ticket and the other heroes) stay in step.
  The themed tops belong to the landing page only; the shell does not render them.
- **Theme styling**: inner pages carry `standalone-app` and `standalone-document-main`, so
  every runtime theme's existing standalone-document rules give them their page and
  content surfaces, while `.site-header` and `.site-footer` style the chrome as on the
  landing page. `PageHeader` itself uses semantic colours only and is hooked as
  `.site-page-header`, `.site-page-title`, `.site-page-lead` and `.site-page-breadcrumb`;
  a theme restyles it inside its `components` layer (see Riviera, where the side rail
  stays for inner pages and the title takes the ink colour, and Cuvée, whose title takes
  the light foil gold). Theme rules that must beat the title's `text-highlight` utility
  use `!important`, like the existing standalone overrides.
- `Breadcrumb` (`@/components/ui/breadcrumb`) is the shadcn component, minus the
  ellipsis and its hard-coded English label (the caller passes a translated one).

### Previous editions pages (#1803)

`/edities`, `/en/editions` and `/fr/editions-precedentes` list the finished editions an organiser
published, newest first; `/edities/<id>` (and `/en/editions/<id>`, `/fr/editions-precedentes/<id>`)
shows one. Both are inner pages in `PublicPage` (`src/features/past-editions/`), loaded lazily by
the router (`EDITIONS_PATHS` and `EDITION_PATHS` in `src/app/router.tsx`, kept equal to the
`editionsPageItem` slugs in `src/config/navigation.ts` and to the backend page registry by a test).
`src/config/localePath.ts` derives the language switch of a page path from the navigation slugs, so
the switcher maps `/edities/2025-march` to `/fr/editions-precedentes/2025-march`.

- The list shows each edition's artwork (the hero photo, else the flyer, only when it is a managed
  upload, through `ResponsiveImage`), its translated name ("Champagnefestival maart 2025",
  `pastEditionName`), dates and venue. The detail shows the venue, the programme by day, the
  producers' logos and the sponsors grouped by level (`groupSponsorsByTier`), and a co-organiser line.
  Vendors are not shown. A website is linked only when it is an `http(s)` address.
- No registration action, form or "book now" wording appears on either page; the festival has ended.
  An unknown, unpublished, current or unfinished id shows "This edition is not available" with a
  link back to the list. Errors show the translated message, never the response text.
- The server renders the same pages (title, description, hreflang, readable fragment) through the
  public page registry (`docs/decisions/992-live-public-render.md`), and the sitemap lists every
  published edition. The list itself 404s while no edition is public.
- The public photo albums of the edition (#1807) are linked under "Photos" after the lineup, in the browser and in the
  server-rendered page (see "Photo albums" below).

### Managed text pages (#1802)

History (`/geschiedenis`, `/en/history`, `/fr/histoire`) and Practical information (`/praktisch`,
`/en/practical-information`, `/fr/pratique`) are inner pages in `PublicPage`
(`src/features/content-pages/ContentPageRoutes.tsx`), loaded lazily by the router (`HISTORY_PATHS` and
`PRACTICAL_INFORMATION_PATHS` in `src/app/router.tsx`, kept equal to `historyPageItem` and
`practicalInformationPageItem` in `src/config/navigation.ts` and to the backend's `content_page_defs` by tests).
One generic mechanism serves both: a page is a row of `content_pages` named by a key, so a later keyed page (the
press kit's introduction) adds a definition, a migration seed and a route, not a new model.

- The page shows the page header with the title and the backend-rendered, sanitised HTML in the same column the
  archive uses, with `lang` set to the language the text is written in (Dutch when a translation is missing).
  There is no registration action. An unpublished or unknown page shows "This page does not exist or has not been
  published yet"; errors show the translated message, never the response text.
- The menu links a page only while it is published: `usePublishedPages` reads `GET /api/content-pages/published`
  (the page's key is its navigation id) and stays empty while that request is pending or fails.
- **Dashboard.** "Pages" in the Content group lists both pages with the "Unpublished" badge, the NL/FR/EN
  translation badges, the public path and the usual `PublishUnpublishButton`. The editor is a dialog with one
  language at a time (title and Markdown text), a live preview rendered by the public renderer
  (`POST /api/policies/render`, the one sanitiser, debounced) and no images. Pages cannot be created or deleted
  there: both are seeded as unpublished drafts, because each has fixed, translated URLs. Publishing a page without
  Dutch text is refused with a translated message (`content_page_body_required`).
### Producers and sponsors page (#1804)

`/producenten`, `/en/producers` and `/fr/producteurs` list the producers and sponsors of the previous
editions. An inner page in `PublicPage` (`src/features/participants/`), loaded lazily by the router
(`PARTICIPANTS_PATHS` in `src/app/router.tsx`, kept equal to `participantsPageItem` in
`src/config/navigation.ts` and to the backend page registry by a test); `src/config/localePath.ts`
derives its language switch from the navigation slugs.

- Each organisation is one card: logo (only when it has one), name as a heading, its description
  for the interface language (Dutch when it is not translated), one line per appearance and a
  website link when the address is `http(s)`. A line links to the previous edition's page
  (`pastEditionPath`) and reads "Champagnefestival maart 2025 — Hoofdsponsor": the role and sponsor
  level come from that edition's lineup entry, not from the organisation's type. Vendors, the
  co-organiser and organisations that never took part are not listed.
- Two labelled selects filter by role (all, producers, sponsors) and edition (every public edition
  that has a listed participant, newest first); an appearance must match both, an organisation
  without a matching appearance is hidden and a polite status line states how many are shown. They
  are the public form `PublicSelect`/`PublicLabel`, so they work by keyboard and follow the runtime
  theme. "Clear filters" appears while one is set. Layout is one column on a phone and two from
  `site-md`.
- No registration action, form or "book now" wording appears; errors show the translated message,
  never the response text. The server renders the same page (title, description, hreflang, readable
  list with the edition links) through the public page registry
  (`docs/decisions/992-live-public-render.md`) and the sitemap lists it while it has content.

### In the news (#1805)

`/in-de-pers`, `/en/in-the-news` and `/fr/dans-la-presse` list the press mentions an admin has published.
An inner page in `PublicPage` (`src/features/news/`), loaded lazily by the router (`NEWS_PATHS` in
`src/app/router.tsx`, kept equal to `newsPageItem` in `src/config/navigation.ts` and to the backend page
registry by a test); `src/config/localePath.ts` derives its language switch from the navigation slugs.

- Newest article first, under one `h2` per year of the article (`groupByYear`). Each mention is one row:
  an optional image (decorative, `alt=""`, shown only when it is a managed upload, `managedNewsImage`), the
  title as a link, the outlet and the date (`<time>`), and the excerpt when there is one. The title and
  excerpt are the interface language's, Dutch where a text is not translated.
- The link is an external one: `target="_blank"` with `rel="noopener noreferrer"` and a visually hidden
  "(opens in a new tab)". It is shown only for an `http(s)` address (the API already refuses every other
  scheme, `webAddress` checks again). There are no detail pages and no registration action; errors show the
  translated message, never the response text.
- Themes: the page uses the semantic colours and the shared page header. Riviera's cream page needs the same
  override the privacy policy has for `text-highlight` and `text-subtle` (`#news-list` in
  `public/themes/theme-riviera.css`); the axe scan in `e2e/accessibility.spec.ts` covers every theme.
- **Dashboard.** "In the news" in the Content group (`NewsManagement`) lists the mentions newest article first
  with the "Unpublished" badge, the NL/FR/EN translation badges, a thumbnail and the usual
  `PublishUnpublishButton`. The editor is a dialog: Dutch title (French and English optional), outlet, date,
  link (checked for `http(s)` before it is sent, and again by the server), optional excerpts and an optional
  image. A new mention is an unpublished draft. The image is uploaded after the mention is saved; when the
  upload is refused the mention stays saved, the dialog keeps editing it (so saving again never adds a second
  one) and the translated reason is shown. Removing the image takes effect when the form is saved. Editing the
  date reorders the list: there is no manual order. Unpublished rows are marked by the badge, not dimmed
  (`opacity-` on text fails the colour contrast check).

### Press kit (#1806)

`/pers`, `/en/press` and `/fr/presse` offer the downloads an admin has published, below a managed introduction. An
inner page in `PublicPage` (`src/features/press-kit/`), loaded lazily by the router (`PRESS_PATHS` in
`src/app/router.tsx`, kept equal to `pressPageItem` in `src/config/navigation.ts` and to the backend page registry
by a test); `src/config/localePath.ts` derives its language switch from the navigation slugs.

- The introduction is the Markdown text page with the key `press`, rendered and sanitised by the backend like the
  other text pages (`lang` marks a fallback to Dutch). It is published and edited in the dashboard section "Pages".
  Without it the page shows the downloads alone, and without downloads the introduction alone.
- Under the heading "Downloads", one row per item in the admin's order: the title (`h3`), the description, the file
  type and size (`fileTypeLabel`, `formatFileSize`: "PDF · 3 MB") and a "Download" `ButtonLink` whose name includes
  the title, type and size for screen readers. The link goes to `/api/press-kit/<id>/download` (only that shape is
  trusted, `pressKitDownloadHref`) and never opens a new tab: the server answers with an attachment. After the list
  is a link to the landing page's contact section. There is no registration action; errors show the translated
  message, never the response text.
- Phone and desktop: the row stacks on a phone (the button below the text) and sits beside the text from `site-md`.
  Everything is a native link, so keyboard use needs nothing more than Tab and Enter.
- Themes: Riviera's cream page needs the same overrides as the news page for `text-highlight` and `text-subtle`
  and for the unclassed links of the introduction (`#press-kit` in `public/themes/theme-riviera.css`; Remuage has the
  link rule in `remuage/surfaces.css`); the axe scan in `e2e/accessibility.spec.ts` covers every theme, with an
  introduction that contains a link.
- **Dashboard.** "Press kit" in the Content group (`PressKitManagement`) lists the downloads in order with the
  "Unpublished" and "No file" badges, the NL/FR/EN translation badges, the file type and size, move up / down arrows
  (one request with the complete order, like the FAQ), edit, a button that downloads the file to check it (it works
  for unpublished items, through the admin-only route), the usual `PublishUnpublishButton` (disabled while there is no
  file) and delete. The editor is a dialog: Dutch title (French and English optional), optional descriptions and the
  file. A new download is an unpublished draft; the file is uploaded after the item is saved, and when the upload is
  refused the item stays saved, the dialog keeps editing it and the translated reason is shown. Unpublished rows are
  marked by the badge, not dimmed (`opacity-` on text fails the colour contrast check).

### Photo albums (#1807)

`/fotos`, `/en/photos` and `/fr/photos` list the public albums; `/fotos/<id>` (and `/en/photos/<id>`, `/fr/photos/<id>`)
shows one. Inner pages in `PublicPage` (`src/features/photos/`), loaded lazily by the router (`PHOTOS_PATHS` and
`PHOTO_ALBUM_PATHS` in `src/app/router.tsx`, kept equal to `photosPageItem` in `src/config/navigation.ts` and to the
backend page registry by tests); `src/config/localePath.ts` derives the language switch from the navigation slugs, so it
keeps the album's id. The album's id is its address (`docs/photo-albums.md`).

- **List.** One card per album, newest edition first: the cover (`ResponsiveImage` with a `srcset` of the renditions,
  decorative because the title names the link), the title, the edition's name and the photo count ("12 photos"). Loading,
  empty and error states show translated text, never the response.
- **Album.** The description, then a grid of thumbnails (2 columns on a phone, 3 from `site-md`, 4 from `site-lg`), each a
  button that opens the viewer and a `figure` with its caption. Images are lazy, sized by `sizes` and chosen from the
  renditions (480, 960, 1920 px); only `/api/album-photos/<id>/<width>.webp` is trusted as a source (`publicPhotoUrl`).
  The alt text is the photo's own in the visitor's language, else "Photo 3 of <album>". Below: the privacy note with its
  link, the request-removal link to the contact section of the landing page (on every album), and the way back (to the
  edition when it has a page, and to the gallery). No registration action anywhere.
- **Viewer** (`PhotoLightbox`, the Base UI `Dialog` of `components/ui`). Modal: focus is trapped, returns to the
  thumbnail on close and Escape closes. Arrow keys, Home and End, the two buttons and a horizontal swipe (at least 50 px
  and clearly horizontal, so a vertical scroll is not a swipe) move between photos. The buttons use `aria-disabled`, not
  `disabled`, so the focused one does not drop focus at either end. The photo changes in place (no slide, no fade); the
  buttons' colour transition is off under `prefers-reduced-motion` (`motion-reduce:transition-none`). It shows the largest
  rendition, the caption and "Photo 3 of 40" (announced politely), and warms the next and previous photo.
- **Previous edition page.** Lists the edition's public albums under "Photos" (`Albums` in `PastEditionPage.tsx`) from the
  same query as the navigation.
- **Themes.** Riviera's cream page needs the same overrides as the news page for `text-highlight` and `text-subtle`
  (`#photos` in `public/themes/theme-riviera.css`; Remuage has the link rule in `remuage/surfaces.css`). The axe scans in
  `e2e/accessibility.spec.ts` cover the list, an album and the open viewer in every theme.
- **Dashboard.** "Photo albums" in the Content group (`PhotoAlbumsManagement`): the albums with the "Unpublished", "No
  photos" and "Edition not published" badges, NL/FR/EN translation badges, edition, count and size, the usual
  `PublishUnpublishButton` (disabled while the album has no photo), edit, delete and "Photos of ...". A new album opens its
  photos at once. The photo panel (`AlbumPhotosPanel`) shows what the edition has used of its budget, a multi-file field
  with **a result per file** and a "Try again" button for a failed one (`useAlbumPhotoUploads`: one request per file, two at
  a time, the same bytes are the same photo, so repeating is safe), and the photos as a grid with "Cover" and "No alt text"
  badges, move earlier/later (one request with the complete order), a dialog for the alt texts and captions and delete.
  Thumbnails are fetched through the admin route with the session (an `<img>` cannot send it) when they come near the
  viewport. Unpublished rows are marked by the badge, not dimmed (`opacity-` on text fails the colour contrast check).

### Offline policy of the public pages (#1808)

The public service worker (`src/sw/public.ts`, extended from #1440 rather than replaced) decides per page what an
offline visitor gets. The decision lives in one dependency-free module, `src/config/publicPages.ts`, which the worker, the
public shell and the navigation (`src/config/navigation.ts` takes its slugs from it) all read; tests keep it equal to the
router's paths (`tests/config/publicPages.test.ts`).

| Page | Offline | Why |
| --- | --- | --- |
| Landing page (`/`, `/en`, `/fr`) | **Saved.** The shell, the active edition, FAQ, announcements and public settings are warmed on install (#1440). | The page visitors need on site: programme, location, contact. |
| History, Practical information | **Saved.** Navigations open the saved shell; `/api/content-pages/published` and each page's text (`/api/content-pages/published/<key>?locale=`) are warmed in nl, fr and en and kept stale-while-revalidate like the landing page's data. | Cheap (a few kilobytes of sanitised HTML) and likely useful on site (getting there, accessibility, what to expect). An unpublished page answers 404, which deletes the saved copy; one visit may still show the old text, as for every other saved response. |
| In the news | **Not saved.** | A list of external links to the publishers' sites: nothing in it is usable without a connection, and its images are uploads outside the shell. |
| Press kit | **Not saved.** | The files are guarded downloads (`/api/press-kit/<id>/download`) that must stop working as soon as an item is unpublished; a copy in a cache would break that guarantee. The page is for journalists at a desk. |
| Photos (`/fotos`, `/fotos/<album>`) | **Not saved.** | The renditions are private-directory files served by `/api/album-photos/...` while the album is public, with a one-hour cache lifetime and an unpublish guarantee (`docs/photo-albums.md`); a worker copy would outlive it, and photos are heavy. |
| Previous editions, Producers | **Not saved.** | Archive content that is not needed on the day, large and image-heavy, and published edition by edition. |
| Privacy policy | **Not saved.** | A legal text that must be the current published version. |

- **Never cached.** `isNeverCachedPath` (`/api/press-kit/<id>/download`, `/api/album-photos/...`) is checked before anything
  else in `publicResponse`, so no later change to the allowlist can store or serve them. The shell list and the warm-up
  never name them; `tests/sw/public.test.ts` asserts all three. The worker only ever answers an explicit allowlist (the
  endpoints above, the built shell and the navigations of the saved pages), so everything else, including the other page
  APIs, goes to the network untouched.
- **Offline shell for a page that is not saved.** While online, the network answers its navigation as before. Without a
  connection the worker opens the saved app shell for it (`shellWhenOffline`), and `PublicShell` shows
  `PublicOfflineUnavailable` instead of the page (translated nl/fr/en: "This page isn't available offline", why, and a link
  to the home page, which is saved). The page's lazy chunk is not even requested. A saved text page whose text was never
  saved on this device (it was opened offline before the first online visit) shows the same message
  (`ContentPageRoutes.tsx`) instead of an error or a spinner that never ends.
- **Adding a page.** Give it an entry in `PUBLIC_PAGES` with its offline policy. A `cached` page also needs its API
  endpoints in the worker's allowlist and warm-up; the default for a new page is `online-only`, with the reasoning here.

### Loading and layout stability of the inner pages (#1808)

- Every image of the news, previous editions and photo pages sits in a `ResponsiveImage` box with an
  aspect-ratio class (`aspect-video`, `aspect-4/3`) or `width` and `height`, so its space is reserved before it loads and
  nothing shifts when it arrives. The viewer's photo declares its rendition's `width` and `height` and sits in a
  modal dialog (fixed over the page), so opening it does not move the page behind it.
- Images are `loading="lazy"` except the ones a phone sees first, which are the pages' LCP candidates and use `priority`
  (`loading="eager"`, `fetchpriority="high"`): the first cover on `/fotos`, the first two photos of an album (two columns),
  the first row of the news and previous editions lists and the hero or flyer of a previous edition. Everything below is
  lazy.
- `e2e/public-pages-performance.spec.ts` asserts this at 375 px (reserved box, eager only at the top, viewer does not move
  the page) and `tests/features/*` assert the `loading` attributes. There is no LCP or CLS threshold in CI: lab numbers
  depend on the machine and flake. See `docs/ui-maintenance.md` for what was checked by hand.

## Public interactions and accessibility

- `FestivalFacts` sits below every hero variant with the dates, the venue and the
  registration action. Before registrations open it states the opening date
  rather than showing a disabled button, and the registration section is hidden
  when nothing is or will become registrable. It and the venue details above the
  map use semantic colours only; themes may refine them through
  `data-slot="festival-facts"`, `"venue-details"` and `"registration-opens"`.
  The footer repeats the navigation. Header, banner, footer and the theme switcher
  come from the public page shell (see above), not from the landing page.
- `BrandWordmark` renders the festival name after the printed logo: "CHAMPAGNE"
  over a red script "festival", stacked so the full name fits narrow headers.
  The letterforms are fixed; themes only set `--wordmark-champagne` and
  `--wordmark-festival` ("festival" stays red, tuned for contrast per theme).
- `FestivalMascot` is the painted hostess from the association's artwork, cut
  out to a transparent WebP (`public/images/mascot-360.webp`, `mascot-720.webp`)
  so she sits on every theme. She is decorative (empty alt) and stands beside
  the countdown in Next Festival. A container query stacks her above it in
  narrow columns, where the half-length crop (`mascot-half-*.webp`, fading out
  below the table) keeps the section short; lazy loading means only the crop
  the layout shows is downloaded. Sources and the script that builds these files live in
  [`docs/brand/`](brand/README.md). The maintenance page uses `BrandWordmark` instead of the old
  placeholder logo.
- Header and HeaderClassic share `MobileMenu`, a Base UI Dialog sheet that slides
  in from the right below the large breakpoint and holds the section links and
  the staff-only admin entry. The language switcher stays in the header.
- Navigation comes from `useNavigationItems` (see "Navigation" above), which drops links to
  sections that are not rendered: Other events is omitted while there are no upcoming bourses
  or capsule exchanges (`useOtherEventItems`).
- Web Push opt-in sits inside the contact section (`#notifications`). Its button
  stays enabled; pressing it without consent shows an inline error and focuses
  the checkbox, and never reaches the browser permission prompt.
- Public LanguageSwitcher menus use `admin={false}`. Admin consumers keep the
  fixed-dark portal scope.
- Schedule and MyAccountPage use Base UI Tabs with arrow-key activation and
  associated panels. Account panels remain mounted to preserve form state;
  inactive panels are hidden and inert.
- FAQ uses a single-open Accordion. CheckInPage's controlled Collapsible keeps
  its search panel mounted to retain entered search state.
- Tooltips supplement an accessible description; OrganizationsManagement exposes
  edition usage with the trigger's `aria-description` as well as a sighted hint.
- RegistrationList Progress retains its accessible label. LayoutEditor room
  selection and PolicyManagement locales use labelled Toggle Groups, because
  they switch one editor rather than independent panels.

Actions use buttons; navigation uses real links through `ButtonLink`. Alerts
use `role="alert"` by default and `role="status"` for polite feedback. Spinners
beside visible text are decorative; standalone loading indicators need a label.
Badges convey meaning through text or an accessible label as well as colour.
Cards expose stable artwork slots; interactive list rows contain native buttons.
The public breakpoints remain 576/768/992/1200/1400px.

`Icon` supplies decorative SVG attributes, inherited colour and an `em` size.
Icon-only controls require accessible labels. Lucide provides outline icons;
Facebook links use `ExternalLinkIcon` with Facebook text rather than a brand
icon. Persisted floor-plan `bi-*` values remain API identifiers:
[AreaIcon](../frontend/src/components/AreaIcon.tsx) maps them to Lucide and uses
`StoreIcon` for unknown values.

## Admin section loading

The registrations view and booking detail remain eager inside the admin route.
Secondary sections use module-level `React.lazy` imports in `AdminDashboard`;
selecting a section downloads its code and shared dependencies. Named content
and edition exports share the same dynamically imported module. Avoid starting
these imports from the sidebar or preloading every section on login.

`AdminSectionPane` uses the shared `SuspenseWithBoundary` with the existing
accessible table/panel skeleton. The dashboard keys the pane by section so a
pending or failed download leaves the sidebar usable. Download failures show
translated recovery text and an explicit page reload; writes are not replayed.

A same-dependency production comparison on 2026-10-17 measured the admin chunk
at 1065 → 374 KiB and its complete static JavaScript dependency graph at
2201 → 1481 KiB. Total JavaScript grew from 2629 to 2653 KiB due to splitting
and shared-module overhead. These are uncompressed sizes from the build
manifest, excluding dynamic sections from the initial graph. CI retains a
450 KiB admin ceiling and the existing public entry ceiling. PR #1356 raised
the total ceiling from 2700 to 2750 KiB for guarded admin editor dialogs: a
same-dependency comparison against parent `710d002d` measured 2698.3 → 2702.8 KiB
(+4.6 KiB), with the public entry and admin chunks essentially unchanged at
676.6 and 375.5 KiB respectively. The signage layer-panel and generated-tab follow-up measures
2715 KiB total, with entry/admin chunks still at 676/375 KiB, inside the same
ceilings. No dependencies were added. The authenticated
lazy-section tests check demand loading, navigation while loading, and recovery
after a failed download.

## Admin data access (#1659)

Use TanStack DB collections for the complete working sets shared across
operational views: venues, rooms, table types, layouts, tables, areas,
organisations and registrations for the active edition. Use the collection
lifecycle for live row updates, session fencing and the saved rows restored at
warm start. Derive table occupancy from the tables and registrations collections.

Use TanStack Query for everything else, including paginated registration
and people lists, historical event bookings, counts, edition data and content.
On writes, reconcile the owning collection where applicable and invalidate the
affected Query keys. The sidebar Refresh action and session recovery invalidate
active reads through Query. Adding a mutation does not require a dashboard-wide
reload.

Send authenticated admin requests through `adminRequest` in
`frontend/src/lib/api/adminApi.ts`, or its JSON, array, void and download helpers.
The client reads the current OIDC token for each request and handles transport and
HTTP failures. Session recovery renews once and refreshes reads. Writes are
never replayed by session recovery.

Organisations have one client cache, the organisations collection. The list, the
organisation editor, the edition editor's lineup picker and the registration and
people views read its rows; `useOrganizationActions` takes the collection's session
fence before each write and writes the server's response back into it. Nothing
keeps a second Query copy of the organisations endpoint (#1658).

Register each destination in `adminSections.tsx` so the section component,
sidebar, access rule and page title share the same definition. Section hooks
consume the workspace's collections and own their mutations.

## Specialised renderers and verification

Floor plans, scanners, QR output, Leaflet, charts and theme artwork keep
their specialised renderers. Public `/` and `/privacy` shell injection is
covered by the [public rendering contract](decisions/992-live-public-render.md);
crawler fragments use their own inline layout rather than framework classes.
Admin table behaviour belongs to the [shared table contract](admin-data-table.md).

Component tests cover dialog dismissal/focus, dirty drafts, pending/error state,
confirmation variants, keyboard selection and archived/multiple selections.
Browser tests cover public registration focus/scroll behaviour, mobile bounds,
runtime themes and cascade layers. Keep those checks when changing the relevant
primitive or theme; historical migration checklists are not a second test suite.

## Admin record editor dialogs

Announcements, message composer drafts, screen channels, slides and screen
templates keep their lists on the section page and open creation/editing in
`frontend/src/components/admin/AdminEditorDialog.tsx`. The shared shell uses
Base UI Dialog and the admin theme scope, with a mode-specific title,
Save/Create and Cancel actions, focus return, dirty-dismissal confirmation and
a busy guard. Save errors belong inside the open dialog.

Use a stable snapshot as the form baseline when opening an editor. Background
list refreshes must not reset its fields or change its create/update target.
Close after a successful save and refresh the list; preserve the draft on error.
Do not automatically retry writes; see [retry safety](retry-safety.md).

### Dirty-draft dismissal policy (#1428)

Every admin create/edit editor follows one policy, implemented by
`useDirtyDismiss` (`frontend/src/hooks/useDirtyDismiss.tsx`) on top of the
shared confirmation dialog. `AdminEditorDialog` and the `show`-driven modals
(`EventModal`, `EditionModal`, `OrganizationModal`, `PersonFormModal`, `MemberFormModal`,
`VolunteerFormModal`, `RegistrationCreateModal`) all use it.

- Escape, the header close button, the backdrop and the explicit Cancel/Close
  button are one path. A pristine draft closes immediately.
- A dirty draft asks "Discard changes?" with **Keep editing** and **Discard
  changes**. Keep editing leaves every field untouched and returns focus to the
  control that had it; Discard closes, and the next opening reseeds the form.
- Dismissal is ignored while a save is pending (`busy`). A successful save
  closes the editor through its own handler, so it never prompts; a failed save
  keeps the dialog and the draft open for a deliberate retry.
- "Dirty" compares the current values with the baseline captured when the
  editing session started (`useEditorSession`), not with whatever the server
  returns now. Server refreshes therefore neither overwrite fields the user has
  not touched nor move the baseline. Values filled in by the editor itself
  (the first event category, organisation option details) are part of the
  baseline, so they do not count as edits.

Navigation and sign-out: these editors are modal, so the sidebar, section tabs
and the Sign out button cannot be reached while one is open. Two exits remain
outside the guard on purpose: an expired session signs the admin out so they
are not trapped behind a draft that can no longer be saved, and a browser
reload or closed tab discards the draft because drafts are never persisted
(no `beforeunload` prompt, no local storage). Nothing here saves, retries or
persists a draft automatically.


All admin sections with tabs (Screens, Announcements and People) use the generated
shadcn `base-vega` Tabs component and its built-in `TabsList` **line** variant.
Source was generated with `pnpm dlx shadcn@latest add tabs --path src/components/ui
--overwrite --yes` (shadcn 4.22.0), using the committed `components.json`.
Owned adaptations use `@/lib/utils`, named Tailwind utilities instead of
arbitrary values, the installed Base UI `data-orientation` attributes, and explicit
orientation/activate-on-focus forwarding. A scrolling wrapper preserves the line
indicator for longer admin lists. Screens adds icons and short Channels/Templates
labels. Base UI retains panel associations and arrow/Home/End keyboard navigation;
all admin tab lists have accessible names.

Public schedule and account consumers opt into `Tabs themed`, a narrow compatibility
mode that leaves the existing runtime-theme slot styling in control. The component's
normal default and line appearances retain the generated shadcn styling.

The generated-tab replacement was verified with 1,187 frontend unit tests, 47
Chromium browser cases (admin flows plus public schedule/account widgets in all
six themes at desktop/mobile widths), lint, formatting and the production build.

## Admin action patterns (#1439)

One way to do the same task on every admin screen. The components live in
`frontend/src/components/admin/RowActions.tsx`; new screens use them instead of
laying out their own buttons.

### Row actions

`RowActions` and `RowActionButton` render the actions of a list row or card.

- Actions are icon-only outlined small buttons. The tooltip (`title`) and the
  accessible name are the same string and name both the action and the row:
  "Edit March 2027", "Hide “Where do I park?” from visitors". Use
  `m.admin_edit_item({ name })` and `m.admin_delete_item({ name })`; for other
  actions write "<Action>: <name>". A label that only says "Edit" is not enough
  once there are many rows.
- Order: everyday actions first (compose, consent, edit, then archive, restore,
  hide or show), then the destructive action in the `destructive` slot. The slot
  puts a divider in front of it so Delete is never directly beside Edit.
- Delete (and deactivate) uses the destructive outline variant and is last. A
  deactivation, which keeps the records, uses a person icon (`UserMinusIcon`),
  not the trash can.
- One icon means one thing on a screen. Email consent is `ShieldCheckIcon`;
  `MailIcon` is only for composing an email.
- State is shown in the row, not in the button. A hidden FAQ question or a
  disabled announcement carries a badge ("Hidden", "Disabled"); the button names
  the action it will do ("Show …", "Publish …") and its icon is that action's
  (`EyeIcon` to show, `EyeOffIcon` to hide).
- Text buttons are for actions that need a word to be understood and have no
  stable icon (for example stamp cards, sending a message, and the Screens
  download buttons). Do not mix text and icon buttons for the same kind of action
  across screens.
- Controls inside a detail card or an unsaved form follow the same order and
  naming. In the floor-plan editor the table and area headers put the delete
  button after a `RowActionDivider`. The remove button of an unsaved help period
  in the volunteer form stays a labelled text button because it only edits the
  draft.

### Primary action

`AdminAddButton` is the "Add …" action at the top of a section: outlined, small,
with a plus icon. The label is "Add <thing>" in sentence case ("Add registration",
"Add announcement", "Add layout"); never "New …" or Title Case. Create dialogs use
the same string as their title. A nested add inside a card (rooms in a venue,
events in an edition) passes `variant="outline"` so it stays below the section's
primary action.

### Names

- An edition is `editionDisplayName` (`frontend/src/lib/editions/editionName.ts`):
  "March 2027". Never show its id (`2027-march`). The backend builds the same
  string for ledger rows and the payments CSV (`edition_display_name` in
  `backend/app/services/serializers.py`); keep the two in step. Where the edition type matters
  and cannot be assumed (the active-edition strip and filter), use
  `editionDisplayNameWithType`: "Champagnefestival · March 2027".
- The page title "Admin Dashboard" appears once, in the top bar; the sidebar
  header is labelled "Sections".
- Announcements have no title, so they are named by their Dutch text, shortened
  (`announcementName`).

### Confirming a destructive action

Use `ConfirmModal` or `useConfirmDialog`; never an inline Confirm/Cancel pair and
never `window.confirm`.

1. Title: the action and the kind of thing ("Delete venue").
2. Body, in this order: name the item in quotes; what else is lost or refused;
   "This cannot be undone." only when it is true. Check the backend before
   promising a cascade: venues, layouts, table types and tables are refused while
   something still uses them, and the text says so rather than claiming the
   children are deleted.
3. Confirm button: the action ("Delete", "Deactivate membership", "Archive"),
   never "Confirm". Cancel stays "Cancel".
4. Failures show inside the dialog with the translated fallback and keep it open.

Reversible changes (archive, restore, hide, reorder) do not ask. Archive of a
venue asks because it hides it from new editions.

### Active, archived, published, current and revoked (#1661, #1796)

`active` used to mean something different on almost every entity. Each state now
has one name, one dashboard label and one control. This section is the rule.
`revoked_at` (#1796), `archived_at` for venues, rooms, table types,
organisations, stamp card types and order questions (#1797), and `published` and
`is_current` (#1798, below) exist today. The one entity that still carries the old
word is the event (see "Published and current (#1798)").

**Archive controls (#1797).** Every archivable list uses the same two pieces, so
the interface never invents a variant ("Deactivate", a switch, a checkbox):

- `ArchiveRestoreButton` (`components/admin/RowActions.tsx`): an active row offers
  Archive, an archived row Restore, labelled "Archive: <name>" / "Restore: <name>"
  and placed beside Edit, before the destructive Delete. Archive and Restore are
  `POST /{id}/archive` and `POST /{id}/restore`; both are convergent, so a repeat
  changes nothing and writes no second audit entry. Order questions are saved as one
  list (`PUT /api/events/{id}/order-questions`), so their button changes the draft's
  `archived` flag and Save applies it.
- `ShowArchivedToggle` (`components/admin/ShowArchivedToggle.tsx`): lists hide
  archived rows by default and show a "Show archived (n)" button that reveals them
  below the rows that are offered (venues, rooms and table types share one toggle on
  the venues screen). A row an audit-log link points at is shown without asking.
- Delete is offered only where the table below allows it: the client checks what
  still refers to the row (an edition, room or table type for a venue; a layout for a
  room; a table for a table type; an edition lineup for an organisation) and offers
  Archive alone otherwise. The services refuse the same deletes with a stable code.
- An archived row keeps working wherever it is already used and is ignored for new
  use: pickers do not offer it (a saved value stays selected, marked "Archived"),
  public and booking queries skip it, and the edition lineup keeps an organisation
  that was archived after it joined.

| Term | Column | Meaning | Control (row action) |
| --- | --- | --- | --- |
| archived | `archived_at` | Kept for history, no longer offered for new use. Existing records that use it keep working and keep showing it. Reversible. | Archive / Restore. Archiving a venue asks (it hides it from new editions); the others do not. |
| published | `published` (boolean) | Visitor-facing content that visitors can see. Reversible, and nothing is lost by unpublishing. | Publish / Unpublish (`PublishUnpublishButton`, a globe icon). A badge "Unpublished" shows the state in the row. |
| published (text page) | `published` on `content_pages` (#1802) | History and Practical information are visible to visitors, in the menu and in the sitemap only while published, and only with Dutch text. Unpublishing keeps the text. | Publish / Unpublish on the page's row in "Pages"; the "Unpublished" badge shows the state. |
| published (press mention) | `published` on `news_items` (#1805) | A press mention is on the "In the news" page, in the public API and in the menu's page link only while published. Unpublishing keeps it and its image. | Publish / Unpublish on the mention's row; the "Unpublished" badge shows the state. |
| published (press kit download) | `published` on `press_kit_items` (#1806) | A download is on the press kit page, in the public API, in the menu's page link and **downloadable** only while published, and only with a file. Unpublishing keeps the item and its file. | Publish / Unpublish on the download's row (disabled until a file is uploaded); the "Unpublished" badge shows the state. |
| published (photo album) | `published` on `photo_albums` (#1807) | An album and its photos are public (page, API, sitemap, menu link, **photo files**) only while it is published, its edition is published and it has a photo. Unpublishing keeps the album and its files. | Publish / Unpublish on the album's row (disabled until a photo is uploaded); the "Unpublished" badge shows the state, "Edition not published" says why a published album is hidden. |
| published (edition) | `published` on editions (#1803) | Opts a previous edition into the public archive; visible only when it has also ended and is not current. | Publish / Unpublish on the edition's row; the "Unpublished" badge shows on previous editions. |
| current | `is_current` on editions only, unique per edition type | The edition the site, the selector and the dashboard default to. Making one current supersedes the previous one of its type. | The "Current edition" checkbox in the edition editor; the card shows a "Current" / "Not current" badge. Ticking it replaces the current edition of the same type. |
| revoked | `revoked_at` | A credential that was switched off for good. One-way; there is no restore, create a new one. | Revoke (destructive, asks). |

Rules that apply to every entity:

- One flag states one thing. Never keep a boolean beside a timestamp that says
  the same (`integration_clients.is_active` next to `revoked_at`; removed in #1796).
- Delete means the record never mattered for history. When something still
  refers to a record, or it appeared on something a visitor or guest saw, delete
  is refused (or not offered) and archive or unpublish is the way to retire it.
- A retire action that keeps the records says so in its label: "Archive", never
  "Deactivate" or "Disable". "Deactivate" is kept only for retiring a person's
  member or volunteer role (see the person row).

| Entity | Term | Hard delete | Archive or unpublish instead |
| --- | --- | --- | --- |
| Edition | current (`is_current`) and published (`published`, #1803) | Allowed; refused while attendance polls still link to it or one of its events. | Not archived: an edition that is no longer current is already history. Make another edition current. A previous edition is shown to visitors only when published (Publish / Unpublish) and ended. |
| Event | published (`published`, #1816) | Allowed; refused while it has floor plans or a linked attendance poll. | Unpublish to stop showing and booking it while keeping registrations. |
| Venue | archived | Allowed only while no edition, room or table type uses it. | Archive once an edition, room or table type uses it. Archiving asks. |
| Room | archived | Allowed only while no layout uses it. | Archive once a layout uses it. |
| Table type | archived | Allowed only while no table uses it. | Archive once a table uses it. |
| Organisation | archived | Allowed; it also removes the organisation from every edition lineup and deletes its logo. The dashboard offers it only while no edition lineup names the organisation. | Archive once the organisation appears in an edition lineup, so past editions keep their names and logos. |
| Text page | published (`published`, #1802) | Not offered: the pages are fixed (History, Practical information) and cannot be created or deleted in the dashboard. | Unpublish to take a page down; the text is kept. |
| Press mention | published (`published`, #1805) | Always allowed; it removes the mention and its image file. | Unpublish to take it off the page for a while. |
| Press kit download | published (`published`, #1806) | Always allowed; it removes the item and its file. | Unpublish to take it off the page, and out of reach, for a while. |
| Photo album | published (`published`, #1807) | Always allowed; it removes the album, its photos and their files (after the commit). | Unpublish to take it off the site, and out of reach, for a while. |
| FAQ item | published (`published`) | Always allowed; a question has no history to keep. | Unpublish to take it down for a while. |
| Announcement | published (`published`, with a start/end window and `published_at`) | Always allowed. | Unpublish. The window schedules a published announcement; `published_at` records the last publication. Neither is a second flag. |
| Signage channel, slide | published (`published`) | Allowed for admins. | Unpublish a channel or slide to take it off the screens without losing its content. |
| Stamp card type | archived | Not offered: issued stamp cards refer to the type and the database refuses (`RESTRICT`). | Archive: no new cards, existing cards keep their type. |
| Order question | archived | Allowed only while no order answered it; when you save the form without a question that has answers, the question is archived instead of deleted. | Archive: not asked on new orders, answers stay readable. |
| Integration client | revoked (`revoked_at`) | Not offered: the audit trail refers to the client. | Revoke. It is permanent: rejected exactly as an unknown key, and not rotatable. Create a new client to replace it. |
| Product | `purchasable` (own vocabulary) | Allowed; refused while another product includes it in a package. | Turn off "purchasable". |
| Person | `anonymised` and retired roles (own vocabulary) | Allowed as erasure: it deletes the person and their registrations; refused while stamp cards refer to the person. | Anonymise to keep stamp cards and counts; retire a member or volunteer role to end it while keeping the history. |

### Published and current (#1798)

- **Column and API names.** FAQ items, announcements, signage channels and signage
  slides carry one boolean, `published` (migration `023` renamed `active`; MCP
  parameters follow: `published` on `create_/update_faq_item`, `create_/update_announcement`,
  `create_/update_signage_channel` and `create_/update_signage_slide`). Editions carry
  `is_current` (also renamed from `active`; MCP `create_edition`/`update_edition`,
  `get_current_edition`, and the edition payloads). The `active` name is refused with
  a 422, so a stale client fails loudly.
- **Announcement windows.** `starts_at`/`ends_at` only schedule a published
  announcement: visitors see it while `published` is true and the time is inside the
  window; unpublishing overrides any window. `published_at`/`published_by` record the
  last publication (set when it goes from unpublished to published, kept after an
  unpublish, `NULL` when never published). They are a record, not a second flag.
- **Dashboard.** Lists of FAQ items and announcements use `PublishUnpublishButton`
  ("Publish: <name>" / "Unpublish: <name>") and the badge "Unpublished" (the eye icon
  and "Hide", "Disable" are gone). Announcements show the status "Published",
  "Scheduled", "Expired" or "Unpublished". Signage channels and slides are edited in a
  dialog, so they use a "Published" checkbox and the same two state words in the list.
  The edition editor has one "Current edition" checkbox.
- **Stable URLs.** The public paths `/api/editions/active`, `/api/faq/active` and
  `/api/announcements/active` keep their names: installed apps, the offline service
  worker and caches request them. They return the current edition and the published
  items. `GET /api/editions?include_inactive=true` became `include_not_current=true`.
- **Previous editions are public by an explicit switch (#1803).** An edition that is no
  longer current is history, not archived and not unpublished, but that alone does not make
  it public (a next-year edition prepared in advance is not current either). A past edition
  is public only when it has **ended**, is **not current** and an admin has **published** it
  with the edition's `published` flag (migration `024`; existing editions migrated
  unpublished, so nothing new became public). The rule lives in one place,
  `backend/app/services/past_editions_service.py`; `GET /api/editions/past` and
  `GET /api/editions/past/{id}`, the server-rendered pages and the sitemap all use it.
  "Ended" means the last programme date (published events that are not volunteers-only) is
  before today. The edition list shows the usual Publish / Unpublish button and the
  "Unpublished" badge on a previous edition; the current edition has the button too (so one
  published in advance can be seen and undone) but no badge, as it is on the landing page.
  Making a published edition current takes it out of the archive again.
- **Events are `published`.** The event column and API field were `active` until
  migration `026` (#1816). A published event is shown to visitors and can be booked; an
  unpublished one is neither, appears in no public list, booking, sitemap entry, stands
  page or signage, and keeps its registrations. Every event row in an edition's schedule
  has the usual Publish / Unpublish button and the "Unpublished" badge; the dashboard
  lists unpublished events too. The MCP tools `create_event`/`update_event` and the
  `GET /api/events?published=` filter use the same name, so no event field or label says
  "Active".
- **Audit trail.** Existing audit entries keep their names (`edition_deactivated`,
  `announcement_published`, `announcement_unpublished`); new ones are written the same
  way, only the announcement `details` key `active` is now `published`.

Decisions for the two entities that never had an `active` flag:

- **Product keeps `purchasable`.** It is a sales rule, not a lifecycle state. A
  product that is not purchasable can still be included in a package and still
  appears on the orders that already contain it, so it is neither unpublished
  (nothing is hidden from existing orders) nor archived (it stays editable and
  can be turned back on per event). Calling it "archived" would promise that
  orders stop showing it, which is not true. The label stays "Purchasable".
- **Person keeps `anonymised` plus retired roles.** A person has no on/off
  state: whether someone is a member or volunteer is the ordered list of role
  periods, and ending one is "Deactivate membership" or "Deactivate volunteer"
  (retire a role). `anonymised` is irreversible erasure of personal data that
  keeps the row for history, which no archive can undo. Archive and publish
  would hide a person from directories and not erase them, so they do not apply.

## Shared admin controls (2026-10-19, PR #1356)

Sidebar, Toggle Group, Skeleton, Empty and Pagination were generated from the
configured shadcn `base-vega` registry with shadcn 4.22.0, including Sidebar's Sheet and
mobile hook and Toggle Group's Toggle dependency. Existing Button, Input,
Separator and Tooltip sources were retained. No package dependencies were added.

- Admin navigation composes Sidebar menus with Base UI Collapsible groups. The
  mobile Sheet owns the modal focus trap, dismissal and focus return; selecting a
  destination closes it. The existing 992px breakpoint, role-based destinations,
  counts, sync status and arrow/Home/End navigation remain. The desktop panel is
  offset below the site header through the provider's `belowHeader` option and
  named height/offset tokens; its content scrolls between header and footer.
- Registration, organisation and edition filters, policy languages, floor-plan
  rooms/layers and public floor-plan day/room selectors use Toggle Group. Required
  selections ignore an empty value. Active-edition filtering remains an independent
  Toggle. The preview theme switcher also uses Toggle Group at desktop widths.
- AdminSkeleton keeps its table/card layouts and single loading announcement,
  with generated Skeleton bars, visible semantic colours and reduced-motion support.
- AdminEmptyState composes Empty's header, description and optional action slots
  across lists, tables and dialogs. Existing translated messages and recovery
  actions remain with each domain; picker results and table-cell placeholders
  retain their compact specialised representations.
- AdminTablePagination shares generated Pagination controls with registration
  tables, the audit log and the ledger dialog. Audit pagination keeps its existing
  next-page heuristic without inventing a total count. Page actions render native buttons, honour disabled
  boundaries/pending states and use translated labels. Link pagination remains
  available through `href` for actual navigation.

Owned adaptations use `@/lib/utils`, semantic tokens and named Tailwind utilities
instead of generated arbitrary values/inline styles. Sheet portals retain the
admin theme scope. Toggle Group forwards orientation to Base UI; its built-in
spacing options map to named utilities. Domain mutations and retry decisions stay
with the existing callers.

Validation: all 1,191 frontend unit tests, lint, formatting, message parity and the
production build pass. Targeted authenticated browser coverage includes all six
themes, desktop/mobile forms, sidebar focus/dismissal, keyboard toggles, empty
filters, table controls, lazy loading and signage dialogs. The build measures
2730 KiB total JavaScript, 684 KiB public entry and 396 KiB AdminDashboard, within
the existing 2750/1050/450 KiB budgets.

## Remaining hand-rolled UI (2026-10-19, #1357)

Follow-up to PR #1356: the last custom compositions that had a generated equivalent were
replaced, and the ones that stay are recorded here with the reason.

Replaced:

- `MaintenancePage` flyer lightbox uses the generated `Dialog`. The flyer card is the
  `DialogTrigger` and keeps the page's own card styling; the dialog supplies the focus
  trap, Escape, scroll lock and focus return that the old manual `role="dialog"` overlay
  lacked. The lightbox is now a standard titled dialog (flyer name, close button, themed
  surface, blurred backdrop) rather than a full-screen dark overlay; the image is capped
  to the viewport height so the whole flyer fits. Unit tests (`tests/features/maintenance/MaintenancePage.test.tsx`) and
  `e2e/maintenance-lightbox.spec.ts` cover the dialog's axe scan, Escape and focus
  return in light, dark and narrow scenarios.
- `EditionCard` expand/collapse uses `Collapsible`; Base UI now provides
  `aria-expanded`/`aria-controls` and the panel is unmounted while closed.
- The `SignageTemplates` background section uses `Collapsible` instead of a native
  `<details>`, so it matches the other disclosure controls and focus ring.
- `radio-group` was deleted: nothing in the application used it. Generate it again with
  `pnpm dlx shadcn@latest add radio-group` when a form needs one.

Kept as they are:

| Component | Why it stays |
| --- | --- |
| `AnnouncementBanner` ticker item button | It is the text of a scrolling, live-region ticker item and is styled by the `announcement-ticker__item-content` rules per level. The generated `Button` adds height, padding, border and nowrap that would break the ticker. The details open in a generated `Dialog`. |
| `LogoWall` card button | A stretched button (`after:absolute after:inset-0`) makes the whole card the target while the heading stays the accessible name. `Button` is an inline sized control and would fight that overlay. |
| `AdminDashboard` active-edition strip | `admin-active-edition-strip` is a full-width summary row (edition label, day progress, check-in count) that doubles as the "filter registrations by the active edition" action. It is a multi-segment status banner styled by `admin.css`, not a sized control, so `Button` would add height, padding and nowrap that fight the layout. |
| `OrganizationsManagement` tooltip trigger | `TooltipTrigger render={<button type="button" />}` makes an item name look like inline text with a dotted underline while exposing the "used in editions" tooltip to keyboard users. Rendering through the Base UI trigger already gives it the generated tooltip behaviour; `Button` would restyle it as a control. |
| `signage/offline-player.html` | The standalone offline signage export is a static HTML template with no React or Tailwind, so it cannot use any generated component. |
| `CheckInPage` | Has no raw `<button>`; it already uses `Button`/`ButtonLink`. |
| `MaintenancePage` flyer card trigger | A `DialogTrigger` rendered with the page's own card and zoom-overlay stylesheet; it is the `Dialog`'s trigger, not a hand-rolled button. |
| `ThemeSwitcher` native `<select>` | A preview-only control with fixed styling that deliberately does not follow the theme being previewed; the generated `Select` would restyle itself with the theme. |
| Canvas hit targets in `LayoutEditor` and `SignageTemplates` | Domain rendering: elements are positioned from floor-plan or layer coordinates, support pointer dragging/resizing and rotate with the item. They are not general-purpose buttons. |
| `aria-pressed` selection in `SignageChannels`, sort buttons in `AdminDataTable` | These are already `Button`s. They represent a selected list item or the active sort column, not an independent on/off setting, so `Toggle`/`ToggleGroup` semantics would misdescribe them. |

## Dependency and upstream source maintenance

Use the pinned CLI and review workflow in [ui-maintenance.md](ui-maintenance.md). Existing generator/version examples above describe the original adoption; current maintenance commands and captured revisions live in that workflow and the frontend inventory.

## Dashboard heading scale

Use `text-2xl font-semibold` for the workspace title, `text-lg font-semibold`
for dashboard sections and panels, and `text-base font-semibold` for headings
inside those panels. Keep the HTML heading level in document order, including
when the same component is reused in a different context.

The floor-plan editor opens fitted to the workspace. Staff can select objects
and use the inspector in either view. Use **Actual size** to drag tables and
areas, and **Fit plan** to return to the overview.
