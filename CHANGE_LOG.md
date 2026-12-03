# CHANGE_LOG

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); the project currently has no runtime releases, so entries are dated by change.

## [2026-12-03]

### Changed
- Each invoice review has its own URL, `/invoices/$invoiceId` (guarded by
  `requirePermission('invoices.review')` like the queue at `/invoices`), so a
  review survives a reload and back/forward and can be linked. Queue cards are
  links; Back to queue, confirm and reject return to `/invoices`. Same
  `InvoiceWorkspace` component, same API calls. Hand checks on the dev stack
  are pending.

## [2026-12-02]

### Changed
- Recorded the production access decision in `README.md` (docs only, nothing
  built): staff on the staff Wi-Fi only, owner and administrators also from home
  over a VPN, HTTPS with a local certificate on the server's fixed LAN IP.
- One module table, one route-guard helper and no role checks for account
  management (#37). The new import-free `frontend/src/modules.ts` (with a Node
  check) holds each module's path, permission, tab label and box text for
  `AppShell.tsx` and `Dashboard.tsx`; `requirePermission('<action>')` replaces
  the six hand-written `beforeLoad` guards. The new owner-only action
  `staff.manage_privileged` replaces the role checks in `user_routes.py` and
  `StaffPanel.tsx`; who may manage which account, the statuses, the messages
  and the order of the checks are unchanged, and the new
  `backend/tests/test_privileged_accounts.py` covers them. Checked in a desktop
  browser against a host backend with fake data; the hand checks on the Docker
  dev stack are pending.
- One session policy in the frontend (#35). The backend codes its three
  session 401s `session_required` and the forced-change 403
  `password_change_required` (statuses and messages unchanged; the sign-in 401
  and "Insufficient permissions" have no code). `request()` reports those codes
  once and the new import-free `src/sessionCheck.ts` (with a Node check)
  re-checks `/auth/me`, connected by `App.tsx`. Screens lose `onAuthProblem`
  and their 401/403 branches, the `InvoicesScreen` and `NewEventScreen`
  wrappers are gone, and the startup check keys on `session_required`.

### Fixed
- Scanned PDFs (no text layer) now get suggestions. Their bytes went straight to
  Tesseract, which does not read PDFs, so every field stayed empty. Each page is
  now rendered with Poppler's `pdftoppm` (new in the invoice-service image, so
  rebuild it) and OCRed; a page that yields no text is logged and left out.
  Checked with real Poppler and Tesseract on a fake two-page scan, in a
  throwaway container; a pass on the rebuilt dev stack is pending.
- Net and tax amounts ("Nettobetrag", "Netto-Betrag", "Steuerbetrag") are no
  longer suggested as gross, and the spellings "Rechnungsnummer",
  "Rechnungs-Nr.", "Rechnungsnr." and "Rechnung Nr." suggest an invoice number,
  which must contain a digit in the German pattern. Invoices already imported
  keep their old suggestions.
- VAT amounts ("MwSt.- Betrag", "MwSt.-Betrag", "USt-Betrag") are no longer
  suggested as gross, and a scanned PDF stops reading pages after 3 minutes of
  OCR (`SCAN_BUDGET_SECONDS`), so one long scan cannot hold the import for
  hours; the pages it did read still give suggestions.
- An expired session on Change password now leads to sign-in, a network failure
  during the re-check no longer signs the user out, the event form leaves
  "Saving" on every failure, the events screens react to a required password
  change, and a failed sign-out keeps the user signed in with an error instead
  of pretending it worked (#35). Checked in a desktop browser against a host
  backend; the hand checks on the Docker dev stack are pending.

### Removed
- The `/account` page and `AccountScreen` (#37). Nothing linked to it; the path
  now shows the not-found page. `/account/password` stays.

## [2026-11-30]

### Changed
- Invoice-service faults no longer show the app as offline (#33). Both
  services return their own faults as `{"detail", "code"}`, with the codes
  defined once in `app/core/errors.py` per service (`drive_unavailable`,
  `drive_access_refused`, `import_running`, `invoice_not_found`,
  `already_decided`, `required_fields_missing`; the backend adds
  `invoice_service_unavailable` and `invoice_service_misconfigured`). Statuses
  and invoice-service messages are unchanged; the relay's own 503 now reads
  "The invoice service isn't responding — try again in a minute." The
  facade's `_request` passes the upstream `code` through and never invents
  one. The frontend marks itself offline only on a fetch failure or a
  502/503/504 without a JSON `detail` body (new `src/reachability.ts` with a
  Node check), so these faults show in the invoice screen's status line.
  `ApiError` gains an optional `code`. The facade tests now sign in through
  the real login flow and add a table-driven translation test. The dev-stack
  hand checks are pending.
- German due-date label also matches the ASCII spelling (#31). The pattern
  in `invoice-service/app/extraction/fields.py` now recognises "Fällig",
  "Faellig" and "Fallig", each with or without "keitsdatum", and accepts an
  ISO date as well as a German one, like the English "Due" pattern. The
  result is still only a suggestion until a reviewer confirms it. New unit
  tests in `test_fields.py`; the Musterveu fixture now gets a due date.
- Invoice dates are real dates (#29). `parse_date` in
  `invoice-service/app/review/lifecycle.py` accepts German dates (`4.11.2026`,
  `04.11.26`, `04. 11. 26`; a two-digit year is 20YY) and ISO `YYYY-MM-DD`;
  anything else, impossible dates included, is dropped like an unparsable
  amount. Migration `f0c494ed1aba` turns `invoice_date_*` and `due_date_*`
  into `Date` columns, converts existing rows (values that won't parse become
  NULL), re-triages open invoices, and aborts naming the invoice when a
  confirmed final date won't parse. The queue API returns ISO dates and
  confirm accepts only ISO `YYYY-MM-DD` (422 otherwise). The review screen
  shows dates as DD.MM.YY, posts ISO and shows "Use DD.MM.YY" under a date it
  can't read (new `src/invoiceDates.ts` with a Node check, `.field-error`
  style). New `invoice-service/tests/test_migrations.py`. The accounting
  sheet's date format stays open.
- Invoice review lifecycle in one module (#26).
  `invoice-service/app/review/lifecycle.py` now owns the review rules that
  were spread across the model, routes, pipeline, extraction, digest and
  export: the `Status` StrEnum (the only writer of `Invoice.status`), required
  and suggested fields, amount parsing (`parse_amount`; unparsable amounts are
  dropped), the open-queue order, guarded confirm/reject and the
  awaiting-export count (replacing the unused `pending_export_count`). It
  raises domain errors (`InvoiceNotFound`, `AlreadyDecided`,
  `RequiredFieldsMissing`); the routes map them to the same 404/409/422
  responses as before. `extract_fields` returns raw text matches. The
  internal-token and reviewer dependencies moved to `app/core/auth.py`.
  New interface-only `tests/test_lifecycle.py`.

### Removed
- The `status` query parameter of `GET /api/v1/queue` and of the backend
  relay `GET /api/v1/invoices/queue`: both return open invoices only (an old
  `?status=` is ignored). The ORM default status is gone too; ingestion
  always sets the first status. Dates stay strings for now; real dates are
  the next slice.

### Added
- Module dashboard on `/` (#21). Every signed-in user lands on a launcher:
  live boxes picked by permission (Events, Invoices, Staff accounts,
  Account), then four greyed-out, non-interactive Coming soon boxes
  (Promoter submissions, Shifts, Stock, Documents). The Events box shows the
  next not-cancelled event and the upcoming count from
  `GET /api/v1/events/upcoming`, "No upcoming events", or "Couldn't load the
  next event". Two columns on phones, three from 640 px, four from 1024 px
  with Events spanning 2×2. The box list and next-event logic live in the
  dependency-free `src/dashboard.ts`, with a Node check in
  `frontend/README.md`. Pending hand checks: 375, 768 and 1280 px in both
  themes, as owner and as staff, on the Docker stack and a real phone.

### Changed
- `/` no longer redirects by role: it renders the dashboard, so route guards
  that send users to `/` now show it. A Home tab comes first in the
  navigation and the Blue Velvet wordmark links to `/`.

## [2026-11-28]

### Added
- Events screens (frontend for the events API). `/events` shows the upcoming
  list (cards in start order with date, time range, name and status badge;
  cancelled cards muted) or, with `?view=month&month=YYYY-MM`, a hand-built
  Monday-first month grid with previous/Today/next; both views and the month
  live in the URL. `/events/$eventId` shows the filled fields only, promoter
  email/phone as `mailto:`/`tel:` links, the next-day end, and a one-time
  overlap warning passed in router state after a save. `/events/new` and
  `/events/$eventId/edit` share one form (`events.edit` only); edits send only
  the changed fields and server errors are shown unchanged. Calendar dates go
  through the dependency-free `src/eventDates.ts` (no browser time zone), with
  a Node check in `frontend/README.md`. An Events tab comes first for every
  role, and `/` now lands users without `invoices.review` on `/events`.
  Pending hand checks: both themes at 375 px and desktop on the Docker stack
  and on a real phone.
- Events API (backend only; no screens yet). New `events` and append-only
  `activity_log` tables in one migration. `/api/v1/events`: `POST`
  (`events.edit`), `PATCH /{id}` (`events.edit`, partial), `GET ?from=&to=`
  (local start dates, inclusive, at most 62 days), `GET /upcoming` (effective
  end after now, at most 100) and `GET /{id}` (`events.view`). Times are
  entered in club-local time (`CLUB_TIMEZONE`, default `Europe/Berlin`, via
  `tzdata`) and stored as UTC; an end earlier than the start is the next day,
  times in a spring-forward gap are rejected and ambiguous fall-back times take
  their first occurrence. Saves return overlapping non-cancelled events as a
  warning and are never blocked. Users without `events.view_drafts` never see
  drafts (404 by id). Each change writes one `event.created`,
  `event.updated` or `event.cancelled` activity row with the changed fields in
  the same commit; there is no delete route and no activity-log read route.

### Changed
- Named permissions replace role checks. `backend/app/auth/permissions.py`
  holds the one action map (`events.view` for owner/admin/staff;
  `events.view_drafts`, `events.edit`, `invoices.review` and `staff.manage`
  for owner/admin). `require_permission(action)` replaces `require_role`
  (removed); it rejects unknown action names at definition time. The invoice
  facade requires `invoices.review` and `/api/v1/users` requires
  `staff.manage`; the finer owner/admin account rules are unchanged.
- `/api/v1/auth/login` and `/api/v1/auth/me` return the user's sorted
  `permissions` list.
- Frontend: `can(user, action)` and a `Permission` type in `src/auth.ts`
  drive the Invoices/Staff tabs, the `/` landing choice and the guards.
  The `_manager` layout is gone: `/invoices` and `/staff` each have their own
  `beforeLoad` and send users without the permission to `/` (and on to
  `/account`). URLs are unchanged. The `events.*` actions exist only in the
  map and the identity; there is no Events module yet.

## [2026-11-27]

### Changed
- The repository is public. History was rewritten first (old plan README
  and personal author email removed, club operational details scrubbed),
  and GitHub secret scanning, push protection and Dependabot are enabled.
  The old pull requests still hold the pre-rewrite commits (accepted).
- The factory trusts only its operator: `factory/bin/job` refuses to create a
  job for an issue someone else opened (the queue lists it as `skip`), drops
  every comment not written by the operator from `issue.md`, and resumes a
  `needs-info` job only on the operator's reply. Before, the issue's author
  was trusted too, which on a public repository could be anyone.

### Planning
- The product plan moved from `README.md` to a gitignored `PLAN.md` ahead of
  making the repository public; it stays in the main checkout only.
  `README.md` is now a developer guide (what the app is, setup, running,
  configuration, tests). References across AGENTS.md, STATUS.md, GLOSSARY.md,
  docs, service READMEs, code docstrings and the intake/approver agents now
  point to `PLAN.md`, and `factory/bin/job` symlinks it into each new job
  worktree.
- Docs trimmed of the club's operational details (invoice volume, scan mix,
  reviewer headcount, hosting machine) ahead of the repository going public.

## [2026-11-26]

### Planning
- README §6 records the role-permission rule (developer decision): staff see
  everything except finance (invoices now; budgets, expenses and supplier
  costs later) and cannot edit events; stock counts and urgent-replacement
  flags are staff actions; account management stays with owners and
  administrators. Permissions are to be named actions defined once in the
  backend, with an append-only activity log. Not implemented yet.

### Added
- URL routing with TanStack Router (issue #13): every screen has a URL —
  `/login`, `/` (owner/admin land on `/invoices`, staff on `/account`),
  `/invoices`, `/staff`, `/account`, `/account/password` and a not-found page.
  Routes use file-based routing: one file per route under
  `frontend/src/routes/`, with the TanStack Router Vite plugin
  (`@tanstack/router-plugin`, `autoCodeSplitting`) generating
  `src/routeTree.gen.ts`, which is committed and excluded from Prettier and
  ESLint. A pathless `_authenticated` layout sends signed-out
  visitors to `/login?redirect=<path>`, and the `_manager` guard sends staff
  to `/account` before those screens render. After sign-in the `redirect`
  value goes through `src/redirect.ts` (`safeRedirect`), which accepts only
  same-origin paths (values whose resolved path starts with `//`, such as
  `/..//host`, fall back to `/`). The nav tabs are links with `aria-current` from the
  active route. `View` state in `App.tsx` is gone; the session check, offline
  screen and forced password change work as before. `tsconfig.app.json` now
  enables `strictNullChecks`, which the router's types require. Hand checks on
  the dev stack and iPhone (owner and staff URLs, reload and back/forward in
  the installed PWA, deep link through login, redirect rejection, not-found)
  are still pending.
- PWA install icons generated from `frontend/public/favicon.svg` with
  `@vite-pwa/assets-generator` (`minimal-2023` preset, Night background):
  `pwa-192x192.png`, `pwa-512x512.png`, `maskable-icon-512x512.png` and
  `apple-touch-icon-180x180.png`, committed and regenerated with
  `pnpm run generate-pwa-assets`. The manifest lists them (the maskable one
  with `purpose: maskable`) and `index.html` links the Apple touch icon.
- An offline indicator: `src/connectivity.ts` tracks reachability from
  `request()` and the browser's `online`/`offline` events; the signed-in shell
  shows a persistent "Offline – changes can't be saved…" bar (new
  `.alert-warning` primitive), and a startup session check that can't reach
  the server shows a "You're offline" screen with Retry instead of the session
  error. Reinstalling on the iPhone, airplane mode and a cold start offline are
  not yet verified by hand; URL routing (issue #11) is still to do.
- Dev HTTPS through a Caddy reverse proxy: a `proxy` service (`caddy:2.11.9`,
  `infra/Caddyfile`, `tls internal`) serves `https://localhost` and, when
  `PUBLIC_HOST` is set in the optional `infra/.env` (template
  `infra/.env.example`), `https://<PUBLIC_HOST>` for phones on the LAN. `/api/*`
  goes straight to the backend, everything else (including Vite HMR) to Vite;
  `:80` redirects to HTTPS. The local certificate authority persists in the
  `caddy-data` volume.
- `pnpm dev-ca` copies Caddy's root certificate to the gitignored
  `infra/dev-ca/root.crt`; `infra/README.md` describes trusting it on macOS,
  iOS and Android. Installing the PWA on real phones is not yet verified.
- Backend tests for uvicorn's proxy-header handling: forwarded HTTPS origins
  pass the origin guard and the per-address sign-in throttle keys on
  `X-Forwarded-For`.

### Changed
- The service worker keeps its navigation fallback to `index.html` but no
  longer serves it for `/api/` paths (`navigateFallbackDenylist`).
- The dev compose publishes the backend (`127.0.0.1:8080`) and Vite
  (`127.0.0.1:5173`) on loopback only; the LAN reaches the stack only through
  Caddy. `http://localhost:5173` keeps working on the host.
- The dev backend runs uvicorn with `--proxy-headers --forwarded-allow-ips='*'`
  (safe because only Caddy and the host can reach it), so the origin guard and
  sign-in throttle see the client's scheme and address behind the proxy.
- Vite accepts `PUBLIC_HOST` as an allowed host when it is set.

### Fixed
- HTTPS to the LAN IP failed the TLS handshake (bare IPs send no SNI, so Caddy
  could not pick a certificate). The Caddyfile now sets `default_sni` to
  `PUBLIC_HOST` (falling back to `localhost`). With it, the PWA was installed
  and opened on an iPhone; `infra/README.md` now notes that iOS installs need
  Safari. Android is not verified yet.
- Opening an invoice whose original is a text capture (drop-folder fixtures)
  triggered a download dialog, because the invoice service served anything
  that is not PDF/PNG/JPEG/WebP as `application/octet-stream`. UTF-8 text
  captures are now served as `text/plain; charset=utf-8` and preview inline;
  unrecognised binaries stay a download. Both the invoice service and the
  backend facade add `X-Content-Type-Options: nosniff` to originals (captures
  are untrusted input).

## [2026-11-23]

### Added
- Import from the owner's Google Drive **invoice folder**, the only Phase 0.5
  source (owner decision; email ingestion is no longer planned). A read-only
  service account lists the folder, skips files whose MD5 is already on an
  invoice (re-runs and duplicate uploads are never downloaded again),
  downloads PDF/JPEG/PNG/WebP files directly in the folder, and leaves them in
  place. Invoices record `content_md5` and the Drive file ID (`source_ref`);
  migration `7e1b3d5f9a2c`. Import fails with 503 "Google Drive unavailable"
  or 502 "access refused — check that the invoice folder is shared with the
  service account" instead of reporting 0 new. Without Drive settings, Import
  reads the local inbox as before. Setup steps in `docs/google-drive-setup.md`;
  the key lives in the gitignored `invoice-service/secrets/`, mounted
  read-only in the dev compose. Not yet verified against a real folder.
- `GLOSSARY.md`: domain language for invoice ingestion (invoice folder, local
  inbox, ingestion channel, capture, invoice, extraction, suggestion,
  classification, required fields, needs attention, open, confirm, reject).
- `docs/google-drive-setup.md`: step-by-step Drive setup with the owner,
  recommending a dedicated club Google account that owns the folder, the
  Cloud project and the service account.

### Changed
- Invoice status now follows required-field coverage: an invoice is
  `needs_attention` when extraction did not suggest supplier, invoice date or
  gross, otherwise `pending_review`. The averaged per-pattern confidence score
  is gone (it ranked a lone invoice-number match above a fully parsed
  invoice). Queue items carry `missing_fields`; the review screen and digest
  show "Missing: …" instead of a confidence percentage.
- One queue order everywhere: `GET /api/v1/queue?status=open` (the default)
  lists needs-attention invoices first, then oldest first. The backend facade
  passes `status` through instead of merging two calls, and the digest uses
  the same order, uncapped, so it counts every open invoice.
- Amounts (`net`, `vat`, `gross`) are stored as exact decimals
  (`Numeric(12,2)`); `*_guess` columns are renamed `*_suggested`. Queue
  suggestions return amounts as decimal strings (`"1190.00"`). Migration
  `4c2e7a9b1d3f` keeps existing rows and re-triages open ones by
  required-field coverage; confirmed and rejected rows are unchanged.
- The review API's two token checks share one implementation; confirm
  validates amounts through the request schema.

### Removed
- Drive and Gmail placeholder adapters, the fixture source, sync watermarks
  and the source cursor (the placeholders were never a working integration;
  the real Drive channel above replaces them).
- Never-populated columns (`confidence`, `currency`, and the category,
  payment-method and description suggestions; reviewers still enter those
  final values), plus dead code (`AUTO_OK_THRESHOLD`, `has_text_layer`).
- The frontend's handling of statuses that do not exist (`exported`,
  `failed`).

### Fixed
- A file over the PDF page limit is no longer downloaded from the invoice
  folder on every import: its MD5 is recorded in the new `rejected_captures`
  table (migration `2f6a8c4e1b7d`) and skipped from then on. Download errors
  and other transient failures are still retried on the next import.
- Extraction no longer suggests amounts longer than 10 integer digits, which
  the confirm endpoint would reject; such OCR noise now yields no suggestion.
- `STATUS.md` described migration `4c2e7a9b1d3f` as additive; it drops the
  `sync_watermarks` table and the `confidence`, `currency` and three unused
  `*_guess` columns, which a downgrade does not restore.

## [2026-11-10]

### Added
- Software factory (from the zazencodes software-factory-claude-code-v2
  reference): the `/factory` orchestrator skill, the intake, spec-writer,
  builder, reviewer and approver agents in `.claude/`, and `factory/`
  (config, job/gate/route scripts, dashboard). `factory/checks.sh` mirrors CI.
  The agents are tailored to this project's hard rules; the approver escalates
  anything touching invoices, auth, Google integrations, fixtures, Compose or
  the plan. `factory/jobs/` and `.worktrees/` are gitignored.

### Fixed
- The sign-in screen shows "Can't reach the server. Check your connection and
  try again." when the backend cannot be reached (the request fails at the
  network level, or the server answers 502, 503 or 504) instead of a raw
  "Request failed (5xx)" or "Unable to sign in". Wrong-credential and
  throttling messages are unchanged.
- Backend `GET /api/v1/health` returns 503 with
  `{"status": "degraded", "database": "error"}` when the database round-trip
  fails, instead of a generic 500. The error is logged server-side and never
  echoed in the response; the success response is unchanged.
- Invoice import no longer fails on slow OCR runs: the backend facade gives
  the import call its own 15-minute budget (other calls keep 30 s), the invoice
  service runs one import at a time (a second request gets 409 "An import is
  already running"), and a unique-constraint collision during ingest is
  treated as a duplicate instead of a 500.
- One failing file no longer aborts an import run: failures are isolated per
  file, logged, and the source's watermark is not advanced so the file is
  retried. Duplicates are now detected before PDF parsing, so files left in
  the drop folder are not re-parsed on every import.
- Review gate tightened (hard rule 1): confirm and reject are only possible
  from `pending_review`/`needs_attention` (a rejected invoice can no longer be
  confirmed; repeated reviews get 409), the transition is a conditional update
  so two reviewers cannot both win, and confirm requires `supplier`,
  `invoice_date` and `gross` (422 otherwise) so a confirmed row is never blank.
- Amount entry in invoice review accepts `1.234,56`, `1234,56` and `1234.56`
  and refuses ambiguous input such as `1.234` instead of silently storing
  1.234 (`frontend/src/amounts.ts`).
- The facade now passes the invoice service's own error `detail` through, so
  the UI shows the message rather than raw JSON. A 401/403 from the invoice
  service (internal-token mismatch) is reported as 502 and logged instead of
  reaching the browser as an authentication error that the UI swallowed.
- Failed sign-ins are throttled: after 10 failures per account name or 30 per
  client address within 15 minutes (`LOGIN_*` settings), further attempts get
  429 with `Retry-After` before any password hashing. Concurrent Argon2 runs
  are capped at four and passwords are limited to 1024 characters. Counters
  are in memory and per process; behind a reverse proxy uvicorn needs
  `--proxy-headers` for per-client addresses.
- Digest SMTP (still not triggered automatically) only sends over verified
  TLS — implicit TLS on port 465, STARTTLS with certificate verification
  otherwise — with a 30 s timeout and no plaintext fallback.

### Added
- `pnpm create-owner <username>` root script: bootstraps the first owner in the
  running dev stack via the backend CLI (password prompted, never in shell
  history). Fresh-start order documented in `infra/README.md`; listed in
  AGENTS.md commands and `backend/README.md`.
- Production account runbook in `infra/README.md`: host access as the security
  boundary for the account CLI, first-owner bootstrap and owner recovery on the
  `prod` image, and steps for a suspected compromise.
- Blue Velvet design system derived from the club's street sign:
  `docs/design-system.md` (palette, semantic roles, contrast rules,
  typography, components, layout patterns, do/don't).
- Frontend design tokens (`frontend/src/styles/tokens.css`) with Night
  (default) and Day themes, exposed as Tailwind v4 utilities; shared UI
  primitives (`frontend/src/styles/components.css`: buttons, nav tabs, cards,
  fields, badges, alerts, confidence meter); brand components
  `Sign`/`Wordmark`/`Crest` and a per-device `ThemeToggle` (`frontend/src/ui/`).
- Tailwind CSS v4 (`@tailwindcss/vite`) and self-hosted fonts
  (`@fontsource-variable/inter`, `@fontsource/lobster`) — no font CDN.

### Changed
- Login, forced/regular password change, invoice queue and review, and staff
  panel restyled with the design system: sign-style app header with section
  tabs, status badges mapped to invoice states, confidence meters, sticky
  mobile review actions.
- New BV favicon, page title "Blue Velvet", PWA manifest theme/background
  colour and icon, and `theme-color` meta tags per theme.

### Removed
- Vite template assets (`hero.png`, `react.svg`, `vite.svg`, `icons.svg`).

## [2026-11-09]

### Added
- Invoice-service startup security guard: the service now refuses to start
  with an empty internal token, or with the known development token outside
  `INVOICE_ENVIRONMENT=development`. The environment defaults to `production`,
  so an unconfigured deployment fails closed instead of inheriting the public
  default. Token checks use `secrets.compare_digest`.
- Five invoice-service tests cover the startup guards, the removed legacy
  token path and unknown bearer tokens.

### Changed
- Development compose binds the invoice service to `127.0.0.1:8081` instead of
  all host interfaces, and explicitly sets `INVOICE_ENVIRONMENT=development`.
  The service README, infra README, backend README, architecture doc and
  `.env.example` files document the production token/environment requirements.
- CI now lints both Python services with `ruff check`, validates the compose
  file with `docker compose config --quiet`, and applies the invoice-service
  Alembic chain (`alembic upgrade head` against an in-memory SQLite URL) before
  running its tests. Previously CI enforced Python formatting only, and
  invoice-service migration drift or a broken compose file could pass
  unnoticed.
- `frontend/README.md` replaced the Vite template boilerplate with
  project-specific instructions (dev servers, API proxy, auth and invoice
  review flows, build/lint commands).
- Documentation refresh to separate delivered functionality from stubs:
  `AGENTS.md` current stage, `STATUS.md`, `docs/next-steps.md` and the invoice
  service README now state explicitly that Drive/Gmail ingestion, the scheduled
  catch-up run, automatic digest sending and the Sheets export are not
  implemented. The manual drop-folder → review → confirm flow is described as
  the current, working demo.
- `backend/README.md` documents the auth/user routes, roles, CLI bootstrap and
  invoice facade, which were missing.

### Removed
- The legacy per-user `INVOICE_REVIEW_TOKENS` bearer-token fallback in the
  invoice service. The internal service token plus `X-Reviewer` is now the only
  credential path; the old environment variable is ignored.

### Fixed
- `STATUS.md` no longer claims the internal-authentication work is uncommitted
  (it was committed on 2026-11-06), and its test counts now match the suites
  (46 backend, 26 invoice service).
- `docs/next-steps.md` no longer implies the invoice service has automatic
  ingestion; the remaining Phase 0.5 work is listed explicitly.
- `infra/README.md` now describes all three dev services (including the invoice
  service and its volumes), corrects the browser/API wiring description, and
  reflects that the invoice service port is development-only.
- Hard-rule references in code comments and docs now match the numbering in
  `AGENTS.md` (accounting sheet = rule 3, no real club data/credentials = rule
  4, untrusted document contents = rule 7). Historical CHANGE_LOG entries were
  left unchanged.

### Verified
- API-level smoke pass against temporary host SQLite databases (Docker was
  unavailable): both `/api/v1/health` checks, owner CLI bootstrap and login,
  cross-origin rejection, staff creation, forced staff password change,
  drop-folder fixture import, confirm-with-corrections with
  `reviewed_by=smoke-owner`, duplicate-confirm `409`, staff invoice-role
  `403`, and logout session invalidation. A browser-level pass on the Docker
  stack remains pending.

Application runtime behaviour changed only for invoice-service authentication
hardening (startup guard, loopback-only dev binding, legacy token removal);
there are no schema or database migration changes in this entry.

## [2026-11-06]

### Fixed
- Backend invoice facade queue: the merged `"all"` view was sorted ascending
  by confidence — the reverse of the invoice service's own order ("confident
  captures first") and inconsistent with the single-status path of the same
  endpoint. It now mirrors the service ordering exactly (confidence
  descending, oldest first within a confidence tie).
- Invoice-service drop-folder ingestion (`data/inbox/`) hardened against the
  realistic demonstration race: a file that is still being written (mid-copy
  into the folder) is normally not ingested truncated. A file is captured
  once observed with an unchanged size and modification time twice, or once
  untouched for longer than a short settle window (`SETTLE_SECONDS = 5`).
  This is best-effort, not a guarantee: a copy that stalls between polls, or
  one whose modification time is preserved by the producer (`cp -p`, `rsync`,
  `unzip`), can still be captured mid-flight and produce a second row when it
  completes (documented in the module's known-limitation note). A file copied
  less than the settle window before an Import click is withheld until a
  later poll. Hidden files (`.DS_Store` etc.) and subdirectories are never
  captured, files above `INVOICE_MAX_ATTACHMENT_BYTES` are skipped before
  being read into memory, and files that vanish between stat and read are
  tolerated (warned and skipped). The per-directory-and-size-limit source
  instance is reused between import calls so its observed state survives
  across Import clicks.

### Removed
- Unused `poll_fixture_source()` helper from the ingestion pipeline (no
  caller; the test path builds its sources directly).

### Added
- Per-service environment templates: `backend/.env.example` and
  `invoice-service/.env.example` document every supported setting with
  development-safe defaults and note the token that must match between the
  two services. Both READMEs gained an Environment section. The root
  `.gitignore` now re-includes `.env.example` while still ignoring real
  `.env` files.
- Internal authentication for the platform: `User` and `AuthSession` models
  with an Alembic migration (`5ea31f09edc2`), Argon2id password hashing,
  opaque database-backed sessions (only the SHA-256 token hash is stored) in
  an HttpOnly, `SameSite=Lax` cookie, and an Origin-check middleware for
  state-changing requests. Auth routes: `POST /api/v1/auth/login`,
  `POST /api/v1/auth/logout`, `GET /api/v1/auth/me`,
  `POST /api/v1/auth/password`. Dependencies `authenticated_user` (any active
  session), `current_user` (blocks `must_change_password` with `403`) and
  `require_role(...)`.
- CLI `python -m app.cli create-user` / `reset-password` (`backend/app/cli.py`)
  for first-owner bootstrap and password recovery; no environment auto-seeding.
- Account-management API under `/api/v1/users` (list, create, patch, reset
  password): owners manage every account, admins manage `staff` only, no one
  changes their own role or deactivates themselves, and the last active owner
  cannot be removed or demoted. Role changes, deactivation and password resets
  revoke existing sessions.
- Frontend authentication flow: `api.ts` (typed fetch + `ApiError`), `auth.ts`
  (typed auth/user calls), `Login.tsx`, `ChangePassword.tsx` (forced and
  voluntary), `StaffPanel.tsx` (create accounts, change roles, activate/
  deactivate, reset passwords) and `InvoiceWorkspace.tsx` (existing review UI
  extracted). `App.tsx` restores the session on load, enforces the first-sign-in
  password change, exposes role-aware navigation, and returns to the login
  screen on session expiry.
- Invoice-service reviewer attribution: confirm/reject record `reviewed_by`
  from `X-Reviewer` **only** when the request also carries a valid internal
  token; token-only calls remain attributed to `backend`. The backend facade
  derives the header from the authenticated session.
- Backend tests for auth, account management, CLI and facade identity
  forwarding (`test_auth.py`, `test_users.py`, `test_cli.py`,
  `test_invoices_facade.py`, including staff denial and admin access on every
  invoice route) plus a shared `tests/conftest.py`.
- Backend facade tests (`backend/tests/test_invoices_facade.py`) exercising
  the real HTTP behaviour via `httpx.MockTransport` through a `_client()` test
  seam: merged-queue ordering (including confidence ties), status pass-through,
  internal-token forwarding, import route mapping, 503 on an unreachable
  service, upstream error-status pass-through, and inline streaming of the
  original attachment.
- Invoice-service tests: drop-folder settle rules (`tests/test_drop_folder.py`
  — partial-write race, hidden/non-file entries, double-observation capture,
  size skip) and internal endpoint coverage (`/internal/invoices/import`
  requiring the internal token + hash dedupe, `/internal/invoices/{id}/original`
  serving stored captures with sniffed media type, 401/404 paths, and the
  internal-token reviewer contract).

### Changed
- `infra/docker-compose.yml`: removed the redundant `frontend-node-modules`
  named volume. Frontend dependencies now come from the image (so
  `up --build` picks up lockfile changes without a stale volume shadowing
  them); only the regenerable Vite pre-bundle cache remains volume-backed.
  `infra/README.md` documents the change.
- `infra/docker-compose.yml`: the shared invoice-service token is no longer
  hard-coded. Both services load an optional, gitignored per-service `.env`
  through Compose `env_file` (`backend/.env`, `invoice-service/.env`), keeping
  the token and other overrides out of the compose file. `infra/README.md` and
  `AGENTS.md` document the copy step and the matching-token requirement.
- Invoice routes are now authenticated and role-gated: every frontend call
  goes through the backend facade, which requires an owner or admin
  (`require_role("owner", "admin")`) and forwards that user's username to the
  invoice service as `X-Reviewer`, ignoring any client-supplied header. Staff
  accounts receive `403` on every `/api/v1/invoices/*` route, and the frontend
  hides invoice navigation from them. Direct service calls still work with the
  internal token but are attributed to `backend`. The invoice service (`:8081`)
  must therefore stay internal-only.
- README §Phase 0.5 documents the implemented internal authentication,
  roles and production requirements; `docs/architecture.md` gains an
  authentication/trust-boundary section; `invoice-service/README.md` documents
  the `X-Reviewer` contract; `docs/next-steps.md` marks the authentication item
  done.
- `frontend/src/App.tsx`: queue loading runs through a single `useCallback`
  `loadQueue()` instead of a duplicated inline fetch in the mount effect, and
  the header button label reflects actual import runs only (a dedicated
  `importing` state instead of sharing the generic busy flag).

## [2026-11-05]

### Added
- Docker development stack under `infra/`: `docker-compose.yml` (project `blue-velvet`) running both services hot-reloading from bind-mounted sources — backend on `:8080` (uv-based image, migrations applied on startup, SQLite in the `db-data` named volume) and frontend on `:5173` (dependencies in an image-level volume so host/container installs don't clash, `.vite` cache in its own volume). `backend/Dockerfile` and `frontend/Dockerfile` each define `dev` and `prod` targets for later production use, with per-context `.dockerignore` files. Container fix: corepack's `enable` alone fell back to pnpm 12 in the Node image, whose default supply-chain policy (`minimumReleaseAge`) rejected lockfile entries published within 8 hours — the image now activates the pinned `pnpm@9.12.0` explicitly.
- `vite-plugin-pwa` registered as a dev dependency in `frontend/` (pnpm).
- FastAPI backend scaffold in `backend/` (uv-managed, Python ≥3.12): app factory, versioned router under `/api/v1/`, health endpoint with a SQLite round-trip check (SQLAlchemy 2.0), pydantic-settings config (`.env` gitignored), pytest suite, `backend/README.md`; `backend/app/.gitkeep` removed.
- Alembic migrations wired to application settings via `app.core.config`; empty baseline migration created and applied.
- Single CI workflow `.github/workflows/ci.yml` — lint, format, test and build as one sequential job with a concurrency group, same shape as the owner's NotAnotherCards CI: root `pnpm format:check`, backend (`uv sync` → `uv run alembic upgrade head` → `uv run pytest`), frontend (`pnpm install --frozen-lockfile` → `pnpm run lint` → `pnpm run build`). Runs on every push to `main` and every PR; replaced the earlier separate `backend.yml`/`frontend.yml` workflows.
- Prettier formatting at the repository root, mirroring NotAnotherCards: `.prettierrc` (`singleQuote`, `trailingComma: "all"`), `.prettierignore`, root `pnpm format` / `pnpm format:check` scripts over `**/*.{ts,tsx,mts,mjs,js,cjs,cts}`, committed root `pnpm-lock.yaml`; the four template TS files were reformatted.
- Root `.gitignore` covering `node_modules/`, env files and OS artifacts (previously only `backend/` and `frontend/` had ignores).
- `infra/README.md` — documents development vs production Docker usage: how the services wire together (binds, volumes, Vite proxy), data-discipline rules, check parity with CI, the production roadmap (compose override, prod targets, reverse proxy with HTTPS at a single origin, migrations as deploy step, backups), and the deployment decisions still gated on Phase 0 owner answers.
- Phase 0.5 unblocked: owner's working assumptions recorded in the plan §Phase 0.5 (sources, local Tesseract OCR — no cloud OCR, assumed v1 column set, reviewers, digest email; credit-note handling still open). Interim hosting: on-demand runs with catch-up, upgrading to dedicated hardware without rework.
- Phase 0.5 `invoice-service/` scaffolded (uv, FastAPI on :8081, own SQLite via SQLAlchemy 2.0 with Alembic baseline): pull-based ingestion with per-source sync watermarks (Drive and Gmail adapters degrade cleanly until credentials live outside the repo; a fixture source feeds the pipeline with deliberately fake club data), content-hash de-duplication, text-layer routing (PDF text layer → plain UTF-8 → else Tesseract OCR), field extraction as suggestions with per-field confidence, first-pass trust statuses (`pending_review` / `needs_attention`), review queue API (`/api/v1/queue` list/get/confirm-with-corrections/reject) with per-user bearer tokens for owner and admin, collapsed digest notifier (SMTP-configurable with log-only fallback), and Google Sheets export behind the `INVOICE_EXPORT_ENABLED=false` feature flag until the column mapping is confirmed against the real sheet (hard rule 2). Runs as `invoice-service` in the dev compose (Tesseract baked into its image, invoice store and files in named volumes); 6/6 tests pass (health, catch-up + dedupe, needs-attention handling, auth, review flow, digest).

- Ruff (Black-style formatter) added as a dev dependency to both Python services (`backend/`, `invoice-service/`); the root `pnpm format` / `pnpm format:check` scripts now run Prettier **and** `ruff format` in one command, giving the repo a single unified formatting entry point while keeping language-native toolchains (Prettier has no Python parser, and the community's output standard for Python is Black-style, so a Prettier plugin would fight the Python ecosystem). First pass reformatted 10 Python files; backend and invoice-service test suites still green.

### Changed
- Added a gitignored local drop folder at `invoice-service/data/inbox/` for
  real-invoice demonstrations. The import flow now reads new PDFs/images from
  that folder, stores originals in the invoice volume, and previews them in
  the review screen.
- Completed the invoice review UI: the queue includes both pending and
  attention-needed items, and reviewers can inspect extracted text, correct
  fields, confirm invoices, or reject them through the backend facade.
- Fixed the invoice-service Alembic baseline by adding the missing invoice and
  sync-watermark tables, allowing the Docker startup migration to create the
  schema before the proxy serves requests.
- Added the first invoice-focused application slice: the frontend calls a thin
  backend invoice facade, which proxies to the separate invoice service using
  an internal development token. The frontend supports importing, the review
  queue with extracted-text inspection, confirming/correcting, and rejecting
  invoices; end-user authentication and role permissions remain next steps.
- `frontend/vite.config.ts`: Vite proxy target now reads `BACKEND_URL` (defaults to `http://localhost:8080` on the host; docker compose sets `http://backend:8080`), so the same config wires same-origin `/api` requests correctly on host and in Docker. The proxy forwards to `http://localhost:8000` initially (no path rewrite; backend routes already start with `/api`); no CORS middleware needed in dev.
- `AGENTS.md` Command section reorganised: Docker Compose dev commands are now the primary documented dev path (`up -d --build` / `logs -f` / in-container `alembic revision` / `down`), with the host `uv` workflow kept below for CI-parity checks.
- Backend dev port moved from `8000` to `8080` (`uvicorn --port 8080`, `backend/README.md`, `AGENTS.md`, frontend Vite proxy target): OpenCode's built-in vLLM provider discovery probes `http://127.0.0.1:8000/v1` by default, which spammed the dev server with `/health` + `/v1/models` requests. The temporary 404-logging diagnostic middleware was removed again; port `8080` is outside OpenCode's local-discovery defaults.
- `app/main.py`: added (then removed) a root-level `/health` alias — it masked 404 spam from the OpenCode vLLM discovery probe while the backend sat on port 8000; the port move to 8080 made the alias unnecessary, and only the canonical `/api/v1/health` remains.
- `invoice-service/app/ingestion/pipeline.py`: `_status_for()` now returns `"needs_attention"` when average extraction confidence is below 0.5 (in addition to zero extracted fields), so low-confidence captures surface distinctly in the review queue instead of grouping with confident `pending_review` items.
- Frontend TypeScript pinned to `~5.9.3` (from the template's `~7.0.2`): `typescript-eslint` 8.x supports TS < 6.1, so `pnpm run lint` failed on the template pin. Both lint and build pass on 5.9.3. Revisit when typescript-eslint adds TS 7 support.
- CI pnpm configuration cleaned up via pull request #2 (Copilot agent branch `copilot/fix-lint-and-build`): the conflicting duplicate `version` pin was removed from the `pnpm/action-setup` step, which now resolves pnpm from the root `packageManager` field (`pnpm@9.12.0`). First full CI runs on `main` and the PR both completed successfully.

## [2026-11-04]

### Added
- React + TypeScript + Vite scaffold in `frontend/`: Vite app (`App.tsx`, `main.tsx`, styles, assets), ESLint config, split `tsconfig.*` files, `index.html`, public assets, `.gitignore`, pnpm lockfile.
- `AGENTS.md` — conventions, stack constraints and hard rules for AI coding agents.
- `STATUS.md` — current project status snapshot.
- `CHANGE_LOG.md` — this file.

### Changed
- Project plan expanded with the **Phase 0.5 — Invoice Ingestion Quick Win** (ingestion channels, OCR strategy, review queue with trust levels, spreadsheet output, architecture notes, owner questions).

## [2026-10-31]

### Added
- Repository skeleton and planning documentation merged via pull request #1: top-level layout (`backend/`, `frontend/`, `infra/`, `docs/`), `docs/architecture.md` (modular monolith direction), `docs/milestones.md` (M0–M5 milestones), `docs/next-steps.md` (first scaffolding tasks).
- Initial commit (LICENSE).

## [2026-10-30]

### Added
- Initial project plan drafted and refined (as `INITIAL_PLAN.md`, later merged into `README.md`): Phase 0–9 roadmap, main functional modules (4.1–4.10), PWA architecture, technical architecture (React/TS/Vite + FastAPI/SQLAlchemy/SQLite + Ollama later), security and access considerations, and the first-usable-version scope.
- Plan updated for the project skeleton direction (separate frontend/backend workspaces, `/api/v1` REST boundary).
