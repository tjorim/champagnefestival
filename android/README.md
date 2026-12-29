# Champagnefestival — Android

Native Android app for volunteers on event days: check-in, guests, tables and handing over orders.

## Architecture

Single-module Gradle project with packages organized by layer:

```
be.champagnefestival.android/
├── app/        — Application class, MainActivity, NavGraph
├── core/       — Auth (OIDC/AppAuth), networking, live updates, DataStore
├── data/       — Retrofit API service, DTOs, repositories
├── feature/    — Login, app lock, Edition (Today), Guests, Registration, Scan, Tables, Settings
└── ui/         — Material 3 theme, shared composables
```

## Tech Stack

- **Kotlin + Jetpack Compose** — native UI
- **Navigation Compose** — single-activity navigation
- **Retrofit + OkHttp** — API calls, and server-sent events for live updates
- **Kotlinx Serialization** — JSON
- **DataStore Preferences** — token and settings storage
- **AppAuth** — OIDC / Keycloak authentication
- **CameraX + ML Kit Barcode** — QR code scanning
- **Coroutines + StateFlow** — async / reactive state

## Build Variants

| Variant | API base URL | OIDC config |
|---------|-------------|-------------|
| `debug` | `http://10.0.2.2:8000/` (emulator → localhost) by default, or `ANDROID_DEBUG_API_BASE_URL` if set | `/api/auth/oidc-config` from the API |
| `benchmark` | the same as `debug` | the same as `debug`; the code is shrunk like a release (see "Measuring performance") |
| `release` | `https://champagnefestival.tjor.im/` | `/api/auth/oidc-config` from the API |

The API base URL can also be overridden at runtime via **Settings → API base URL**, without rebuilding.

### Release variant

The manual **Android Release APK** workflow (`.github/workflows/android-release.yml`)
builds a signed release APK and requires these repository secrets:

- `KEYSTORE_BASE64`, `KEY_ALIAS`, `KEY_PASSWORD`, `STORE_PASSWORD` — release signing
- `ANDROID_API_BASE_URL` — e.g. `https://champagnefestival.tjor.im/`
  (the backend is routed by path under the main host — `/api*`, not a separate `api.` subdomain —
  see `DEPLOYMENT.md`; `ChampagneApiService` endpoints already include the `api/` prefix)
- `ANDROID_CERTIFICATE_PIN_HOST` — e.g. `champagnefestival.tjor.im`
- `ANDROID_CERTIFICATE_PINS` — comma-separated `sha256/<base64 SPKI hash>` pins,
  used for certificate pinning in release builds (see "Choosing what to pin" below)

If any of these secrets are unset, `assembleRelease` fails fast rather than
silently shipping an APK pointed at a placeholder host or stale certificate pins.
OIDC authorization and token endpoints are discovered from
`${ANDROID_API_BASE_URL}/api/auth/oidc-config`, so the Android workflow does not
need an OIDC issuer secret.

#### Choosing what to pin

`OkHttp`'s `CertificatePinner` matches a pin against **any** certificate in the chain, not just
the leaf, so which certificate(s) you pin determines how often the pins need to be rotated:

- **Leaf certificate** — changes on every renewal. Note that the certificate a client actually
  sees is whatever terminates client-facing TLS — for this project that's Cloudflare's edge
  certificate (see `DEPLOYMENT.md`), not necessarily Caddy's origin certificate. Most ACME/edge
  TLS providers generate a new key pair per certificate by default, so pinning the leaf means the
  pins go stale roughly every 60–90 days, requiring a new app release each time or every release
  build will start rejecting valid connections.
- **Issuing intermediate CA** (recommended) — rotates on the order of years, not months, so this
  survives routine certificate renewals. This is what most production pinning setups pin against.
- **Root CA** — most stable, but pins the broadest trust scope (any cert from that root would be
  accepted for the pinned host).

Pin **both** the current issuing intermediate and a backup (either the root, or a second
intermediate the CA publishes as a cross-sign/rollover target) so a routine CA-side rollover
doesn't lock out installed apps before the next release.

Regenerate pins with (index `0` is the leaf, `1` is the first intermediate, `2` the next, etc. —
inspect the `subject=`/`issuer=` lines from the second command to identify which index is which):

```bash
# Show the chain so you can identify the intermediate/root you want to pin
openssl s_client -connect champagnefestival.tjor.im:443 -servername champagnefestival.tjor.im \
  -showcerts </dev/null 2>/dev/null | grep -E "^(subject|issuer)="

# Compute the SPKI pin for chain certificate at index N (0=leaf, 1=intermediate, ...)
N=1
openssl s_client -connect champagnefestival.tjor.im:443 -servername champagnefestival.tjor.im \
  -showcerts </dev/null 2>/dev/null \
  | awk -v n="$N" '/BEGIN CERTIFICATE/{c++} c==n+1{print} /END CERTIFICATE/&&c==n+1{exit}' \
  | openssl x509 -pubkey -noout \
  | openssl pkey -pubin -outform der \
  | openssl dgst -sha256 -binary | openssl enc -base64
```

Certificate pins must still be rotated whenever the **issuing CA itself changes** (e.g. migrating
hosting/CDN providers, or Caddy switching ACME CAs) — pinning the intermediate only protects
against routine leaf renewal, not a CA migration.

## Getting Started

### Prerequisites

- Android Studio Hedgehog or newer
- JDK 17+
- Android SDK 26+

### Running locally

1. Start the backend: `docker compose up db -d && cd backend && uv run uvicorn app.main:app --reload`
2. Open `android/` in Android Studio
3. Run on an emulator or USB-connected device

### Command line

```bash
cd android
./gradlew assembleDebug          # build debug APK
./gradlew testDebugUnitTest      # run unit tests
./gradlew installDebug           # install on connected device/emulator
```

### Measuring performance

A debug build is several times slower than a release. Measure with the `benchmark` build: it is shrunk and
precompiled like a release, signed with the debug key, and talks to a local server.

```bash
./gradlew installBenchmark
P=im.tjor.champagnefestival.benchmark
adb shell am broadcast -a androidx.profileinstaller.action.INSTALL_PROFILE $P/androidx.profileinstaller.ProfileInstallReceiver
adb shell cmd package compile -f -m speed-profile $P
adb shell am start -W -S -n $P/be.champagnefestival.android.MainActivity   # cold start: TotalTime
adb shell dumpsys gfxinfo $P reset                                         # then scroll, and read it without "reset"
```

Compare two builds by taking turns, because the load of the computer changes an emulator's numbers.

After changing `proguard-rules.pro` or updating a library, sign in and scan a code on this build. A class that
shrinking wrongly removed does not show in the debug build or in the unit tests.

`app/src/main/baseline-prof.txt` lists the app's own code that Android compiles at installation.

## Authentication

The app uses OpenID Connect (Keycloak / authentik) via [AppAuth for Android](https://github.com/openid/AppAuth-Android).

OIDC redirect URI: `im.tjor.champagnefestival://oauth2redirect`
(debug builds use `im.tjor.champagnefestival.debug://oauth2redirect`, from the `applicationIdSuffix`)

Register this redirect URI with your OIDC provider.

The app only signs the volunteer out when the provider refuses the refresh token; failing to reach it keeps the
session. Debug builds also accept a local OIDC provider over plain HTTP on `10.0.2.2` or `localhost`.

## Backend API

The Android app consumes these backend endpoints:

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `GET`  | `/api/editions/active` | public | The edition that is on now or comes next, of any type (festival, Bourse or capsule exchange) |
| `GET`  | `/api/events` | volunteer+ Bearer | Event list |
| `GET`  | `/api/events/checkin-stats` | volunteer+ Bearer | Per-event registration/check-in counts |
| `POST` | `/api/check-in/{id}/lookup` | token-gated | Look up registration by QR token |
| `POST` | `/api/check-in/{id}` | token-gated | Mark guest checked in |
| `GET`  | `/api/volunteer/registrations` | volunteer+ Bearer | Guests by page, filtered by text (`q`), event, `delivery_state` and `awaiting_check_in` |
| `GET`  | `/api/volunteer/table-orders?table_id=` | volunteer+ Bearer | The guests and orders of one table |
| `GET`  | `/api/venue-plan/{edition_id}` | volunteer+ Bearer | The floor plans with tables and their occupancy |
| `GET`  | `/api/live/stream` | volunteer+ Bearer | Server-sent events: something changed, read it again |
| `POST` | `/api/volunteer/registrations/{id}/check-in` | volunteer+ Bearer | Check in a guest found by name, without a QR token |
| `PUT`  | `/api/volunteer/registrations/{id}` | volunteer+ Bearer | Record a handed-over wristband or delivered items (never retried automatically) |

## Screens

The bottom bar (a rail from 600 dp wide) opens Today, Guests, Scan, Tables and Settings.

- **Login** — OIDC sign-in flow
- **Today** — the nearest edition of any type: the event of the moment with check-in progress, and the programme; an event opens its guests
- **Guests** — all guests by name, 50 at a time; search on name, email, table or order, filter on event, "not checked in" and "to hand over"
- **Scan** — live scanner (torch, tap to focus) for the check-in link in a guest's QR code (`<origin>/check-in?id=<id>#token=<token>`, the same link the web app and e-mails use), manual entry fallback. The result appears over the camera with table, party size, notes and items, and closes by itself when nothing is left to do for the guest
- **Registration** — guest info, table and order, and the stamp card after a check-in; check in, hand out the wristband and count delivered items
- **Tables** — the floor plan with occupancy per table (pan, zoom, tap), or the same tables as a list
- **Table orders** — what each guest at a table still gets, and "Everything handed over" per guest
- **Settings** — account, app lock, API URL override, app version, sign-out

Lists and counts follow the changes of other volunteers through `LiveUpdates`. The stream is open only while a
screen that needs it is visible, and causes at most one refresh per 10 seconds: all phones on the venue's Wi-Fi share
one address and so one rate limit.

The headings use Fraunces, the font of the website, reduced to the characters the app needs (SIL Open Font License).

### Offline check-in queue

Scanning a guest's QR code while offline saves the check-in locally (`PendingCheckInStore`, DataStore-backed)
instead of failing outright. `CheckInSyncManager` submits queued check-ins automatically once
the server is reachable again (retrying every 30 seconds while online), relying on the backend's idempotent check-in endpoint (a repeat submission
just returns `already_checked_in: true`, it never errors). A banner shows the pending count until
everything has synced. A check-in the server refuses for good (invalid code, cancelled registration) leaves
the queue and is counted in a second banner until staff dismiss it.
