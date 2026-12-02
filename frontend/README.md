# Blue Velvet Frontend

React + TypeScript + Vite PWA (pnpm) for the Club Operations Platform. It is
currently the **Phase 0.5 frontend**: internal sign-in, staff-account
management, the invoice review workspace and the events screens (upcoming
list, month view, detail and create/edit form) and the module dashboard on
`/`. No other platform modules (promoter form, mobile stock counts) exist yet.

## Run

The backend must be running for authentication and invoice data. Same-origin
`/api` requests are proxied by Vite (`vite.config.ts`):

```bash
pnpm install
pnpm run dev        # http://localhost:5173, proxies /api to BACKEND_URL
```

`BACKEND_URL` defaults to `http://localhost:8080`; Docker Compose sets it to
`http://backend:8080`. Keep the frontend and backend on the same origin (the
proxy) — there is no CORS middleware.

## Build and lint

```bash
pnpm run build      # type-check + production build (also emits the PWA service worker)
pnpm run lint
```

Repository-wide formatting is run from the repository root with
`pnpm format` / `pnpm format:check` (Prettier for web files).

## PWA icons

```bash
pnpm run generate-pwa-assets
```

Regenerates the install icons from `public/favicon.svg` with
`@vite-pwa/assets-generator` (`pwa-assets.config.ts`, `minimal-2023` preset on
the Night background): `public/pwa-192x192.png`, `public/pwa-512x512.png`,
`public/maskable-icon-512x512.png` and `public/apple-touch-icon-180x180.png`.
The PNGs are committed; rerun the command after changing the SVG. The
rasteriser has no Lobster font, so the "Bv" glyphs fall back to a cursive
system font.

## Structure

- `src/api.ts` — typed same-origin fetch wrapper and `ApiError`; reports each
  response coded `session_required` or `password_change_required` to
  subscribers.
- `src/sessionCheck.ts` — dependency-free rule for those reports: re-check
  `/auth/me` and decide whether the user stays signed in.
- `src/connectivity.ts` — online/offline state fed by `request()` and the
  browser's `online`/`offline` events, read with `useOnline()`.
- `src/auth.ts` — typed auth/user calls.
- `src/events.ts` — typed events API calls, the `Event` type and the status
  badge mapping.
- `src/eventDates.ts` — dependency-free calendar-date helpers for events
  (ISO parsing without the browser time zone, "Fri 11 Dec 2026" formatting,
  next day, month stepping and the Monday-first month grid).
- `src/invoiceDates.ts` — dependency-free invoice-date helpers for the review
  screen: ISO `YYYY-MM-DD` to `DD.MM.YY` and back, without the browser time
  zone.
- `src/App.tsx` — startup session check (checking → offline screen or router),
  the subscription that connects `src/sessionCheck.ts` to `src/api.ts`, and the
  session state (user, sign-out and its error) shared with the routes through
  `src/session.ts`.
- `src/routes/` — one file per route (TanStack Router file-based routing),
  each naming the permission it needs, if any, in `beforeLoad`; `__root.tsx`
  holds the not-found page.
- `src/routes/-requirePermission.ts` — `requirePermission('<action>')`, the
  `beforeLoad` guard those files share. The `-` prefix keeps it from becoming a
  route.
- `src/routeTree.gen.ts` — the route tree, generated from `src/routes/` by the
  TanStack Router Vite plugin. It is committed, never edited by hand, and
  excluded from Prettier and ESLint.
- `src/router.tsx` — creates the router from the generated tree (router
  context, not-found mode, type registration).
- `src/redirect.ts` — `safeRedirect`, the dependency-free validator for the
  `?redirect=` value after sign-in.
- `src/modules.ts` — dependency-free module table in display order (path,
  permission, tab label, box title and description) behind the nav tabs and the
  dashboard boxes, plus the Coming soon boxes.
- `src/AppShell.tsx` — signed-in layout: forced password change, or the header,
  nav tabs and page header around the current screen.
- `src/screens.tsx` — the route screens that need the session or route params
  (login, dashboard, staff, events, password, not found); `/invoices`
  and `/events/new` use `InvoiceWorkspace` and `EventForm` directly.
- `src/Dashboard.tsx` — `/`: the module boxes and the Events box's next
  event.
- `src/dashboard.ts` — dependency-free next-event logic for the dashboard.
- `src/EventsOverview.tsx` — `/events`: List / Month toggle, upcoming list and
  month grid.
- `src/EventDetail.tsx` — event detail, the shared loader for `$eventId`
  routes, the status badge and the "Event not found" state.
- `src/EventForm.tsx` — the create/edit event form.
- `src/Login.tsx`, `src/ChangePassword.tsx` — sign-in and password flow.
- `src/StaffPanel.tsx` — account management (owner/admin).
- `src/InvoiceWorkspace.tsx` — import, review queue, corrections,
  confirm/reject, extracted text and original preview.
- `src/styles/tokens.css` — design tokens (palette, semantic roles, Night/Day
  themes) exposed as Tailwind v4 utilities.
- `src/styles/components.css` — base styles and UI primitives (`.btn`,
  `.card`, `.field`/`.input`, `.badge`, `.alert`, `.nav-tab`, `.meter`).
- `src/ui/` — brand components (`Sign`, `Wordmark`, `Crest`), `ThemeToggle`
  and the offline bar and screen (`Offline.tsx`).
- `src/App.css` — screen layouts only.

## Routes

| Path                | Who                 | Screen                                                         |
| ------------------- | ------------------- | -------------------------------------------------------------- |
| `/login`            | Signed out          | Sign in                                                        |
| `/`                 | Signed in           | Module dashboard                                               |
| `/invoices`         | `invoices.review`   | Invoice review                                                 |
| `/events`           | `events.view`       | Events: `?view=list` (default) or `?view=month&month=YYYY-MM`  |
| `/events/new`       | `events.edit`       | New event                                                      |
| `/events/$eventId`  | `events.view`       | Event detail ("Event not found" for a missing or hidden id)    |
| `/events/$eventId/edit` | `events.edit`   | Edit event                                                     |
| `/staff`            | `staff.manage`      | Internal accounts                                              |
| `/account/password` | Signed in           | Change password; a successful change returns to `/`            |
| any other path      | Anyone              | Not-found page with a link to `/`                              |

Redirect rules (in the route files' `beforeLoad`, with `replace` so the
back gesture never lands on a redirecting entry):

- Signed out on any signed-in route → `/login?redirect=<path and query>`.
- Without `invoices.review` on `/invoices`, without `staff.manage` on
  `/staff`, without `events.view` on `/events…`, or without `events.edit` on
  `/events/new` and `/events/$eventId/edit` → `/`; those screens never
  render.
- `/events` with a missing or invalid `view` or `month` shows the list and the
  current month (no error).
- Signed in on `/login` → the `redirect` value when `safeRedirect` accepts it,
  otherwise `/`. Only paths starting with a single `/` (no `\`, control
  characters or whitespace, same origin, and not resolving to a `//…` path
  such as `/..//host`) are accepted, so `?redirect=` can't send anyone to
  another site.
- Sign out → `/login` with no `redirect`. A failed sign-out stays on the page.
- Session lost while signed in → `/login?redirect=<path and query>`.

Adding a route: create a file under `src/routes/` (for example
`src/routes/_authenticated/reports.tsx` for a page at `/reports`) exporting
`Route = createFileRoute(...)`. Files in `_authenticated/` require a signed-in
user and render inside the shell. To restrict a page to a named permission,
give it `beforeLoad: requirePermission('<action>')` from
`src/routes/-requirePermission.ts` (the `Permission` names live in
`src/auth.ts`, mirroring `backend/app/auth/permissions.py`); `staticData` sets
the page heading. A page with a tab and a dashboard box also needs an entry in
`src/modules.ts`. `pnpm run dev` or `pnpm run build` regenerates
`src/routeTree.gen.ts` (the plugin fills in the `createFileRoute` path); commit
it with the route.

Check the validator with Node (no test runner; run from `frontend/`):

```bash
node --input-type=module -e "import { safeRedirect as s } from './src/redirect.ts'; const cases = [['/invoices','/invoices'],['/account/password','/account/password'],['/staff?x=1','/staff?x=1'],[undefined,'/'],['','/'],['https://example.com','/'],['//example.com','/'],['/\\\\example.com','/'],['\\\\\\\\example.com','/'],['\\\\/example.com','/'],['javascript:alert(1)','/'],['invoices','/'],[' /invoices','/'],['/%0a','/%0a'],[42,'/']]; for (const [i,o] of cases) { if (s(i)!==o) { console.error('FAIL', JSON.stringify(i), s(i)); process.exit(1); } } console.log('ok');"
```

It prints `ok`.

Check the event date helpers the same way (from `frontend/`):

```bash
node --input-type=module -e "import * as d from './src/eventDates.ts'; const eq = (a, b, what) => { if (JSON.stringify(a) !== JSON.stringify(b)) { console.error('FAIL', what, JSON.stringify(a)); process.exit(1); } }; const w = d.monthGrid('2026-12')[0]; eq([w[0].iso, w[0].inMonth, w[1].iso, w[1].inMonth], ['2026-11-30', false, '2026-12-01', true], 'grid'); eq(d.monthGrid('2026-12').at(-1).at(-1), { iso: '2027-01-03', day: 3, inMonth: false }, 'grid end'); eq(d.stepMonth('2026-12', 1), '2027-01', 'next'); eq(d.stepMonth('2027-01', -1), '2026-12', 'prev'); for (const m of ['2026-13', '2026-00', 'abc', '', undefined]) eq(d.parseMonth(m), null, 'month ' + m); eq(d.parseMonth('2026-12'), '2026-12', 'month ok'); eq(d.formatDate('2026-12-11'), 'Fri 11 Dec 2026', 'date'); eq(d.formatDate('2026-12-12'), 'Sat 12 Dec 2026', 'date'); eq(d.formatDate('2026-09-07'), 'Mon 7 Sep 2026', 'sep'); eq(d.formatShortDate('2026-12-13'), 'Sun 13 Dec', 'short'); eq(d.nextDay('2026-12-31'), '2027-01-01', 'year end'); eq(d.nextDay('2028-02-28'), '2028-02-29', 'leap'); eq(d.nextDay('2027-02-28'), '2027-03-01', 'non-leap'); eq(d.monthBounds('2028-02'), { first: '2028-02-01', last: '2028-02-29' }, 'bounds'); eq(d.parseIsoDate('2026-02-30'), null, 'bad date'); eq(d.formatTimeRange('23:00:00', '05:00:00'), '23:00 – 05:00', 'range'); eq(d.formatTimeRange('23:00', null), 'from 23:00', 'open'); console.log('ok');"
```

It prints `ok`.

Check the invoice date helpers the same way (from `frontend/`):

```bash
node --input-type=module -e "import { formatInvoiceDate as f, parseInvoiceDate as p } from './src/invoiceDates.ts'; const eq = (a, b, what) => { if (a !== b) { console.error('FAIL', what, JSON.stringify(a)); process.exit(1); } }; eq(f('2026-11-04'), '04.11.26', 'format'); eq(f('2026-02-30'), null, 'bad iso'); eq(f('04.11.26'), null, 'not iso'); for (const t of ['04.11.26', '4.11.2026', ' 04.11.26 ', '04. 11. 26']) eq(p(t), '2026-11-04', 'parse ' + t); eq(p('4.1.26'), '2026-01-04', 'single digits'); for (const t of ['31.02.26', '4/11/26', '04.11.026', '04.11.20260', '', 'abc', '2026-11-04']) eq(p(t), null, 'reject ' + t); console.log('ok');"
```

It prints `ok`.

Check the module table (tabs, boxes and Coming soon boxes) the same way (from
`frontend/`):

```bash
node --input-type=module -e "import { COMING_SOON_BOXES, modulesFor } from './src/modules.ts'; const eq = (a, b, what) => { if (JSON.stringify(a) !== JSON.stringify(b)) { console.error('FAIL', what, JSON.stringify(a)); process.exit(1); } }; const tabs = (p) => modulesFor(p).map((m) => m.tabLabel); const boxes = (p) => modulesFor(p).map((m) => m.boxTitle); const admin = ['events.edit', 'events.view', 'events.view_drafts', 'invoices.review', 'staff.manage']; const owner = [...admin, 'staff.manage_privileged']; for (const [p, who] of [[owner, 'owner'], [admin, 'admin']]) { eq(tabs(p), ['Events', 'Invoices', 'Staff', 'Password'], who + ' tabs'); eq(boxes(p), ['Events', 'Invoices', 'Staff accounts', 'Account'], who + ' boxes'); } eq(modulesFor(owner).map((m) => m.path), ['/events', '/invoices', '/staff', '/account/password'], 'owner paths'); eq(tabs(['events.view']), ['Events', 'Password'], 'staff tabs'); eq(boxes(['events.view']), ['Events', 'Account'], 'staff boxes'); eq(tabs([]), ['Password'], 'no tabs'); eq(boxes([]), ['Account'], 'no boxes'); eq(COMING_SOON_BOXES.map((b) => b.title), ['Promoter submissions', 'Shifts', 'Stock', 'Documents'], 'coming soon'); console.log('ok');"
```

It prints `ok`.

Check the dashboard's next-event logic the same way (from `frontend/`):

```bash
node --input-type=module -e "import * as d from './src/dashboard.ts'; const eq = (a, b, what) => { if (JSON.stringify(a) !== JSON.stringify(b)) { console.error('FAIL', what, JSON.stringify(a)); process.exit(1); } }; const e = (id, status) => ({ id, status }); const r = d.nextEvent([e(1, 'cancelled'), e(2, 'confirmed'), e(3, 'draft'), e(4, 'cancelled')]); eq([r.next && r.next.id, r.count], [2, 2], 'skip cancelled'); eq(d.nextEvent([]), { next: null, count: 0 }, 'empty'); eq(d.nextEvent([e(1, 'cancelled')]), { next: null, count: 0 }, 'all cancelled'); console.log('ok');"
```

It prints `ok`.

Check the offline rule the same way (from `frontend/`): only a gateway status
without a JSON `detail` body means the server can't be reached.

```bash
node --input-type=module -e "import { isUnreachable as u } from './src/reachability.ts'; const cases = [[502, '', true], [502, '{\"detail\":\"x\"}', false], [503, '{\"detail\":\"x\",\"code\":\"drive_unavailable\"}', false], [200, '{}', false], [500, '', false], [504, '<html>Bad Gateway</html>', true]]; for (const [s, b, o] of cases) { if (u(s, b) !== o) { console.error('FAIL', s, b); process.exit(1); } } console.log('ok');"
```

It prints `ok`.

Check the session re-check rule the same way (from `frontend/`): one check at
a time, the user is cleared only on `session_required`, and a result is dropped
when the user changed meanwhile.

```bash
node --input-type=module -e "import { createSessionCheck, isSessionRequired } from './src/sessionCheck.ts'; const eq = (a, b, what) => { if (JSON.stringify(a) !== JSON.stringify(b)) { console.error('FAIL', what, JSON.stringify(a)); process.exit(1); } }; const setup = (start) => { const s = { user: start, calls: 0, cleared: 0, settle: null }; s.report = createSessionCheck(() => { s.calls += 1; return new Promise((resolve, reject) => { s.settle = { resolve, reject }; }); }, () => s.user, (u) => { s.user = u; }, () => { s.cleared += 1; s.user = null; }); return s; }; const A = { username: 'a' }; const B = { username: 'b' }; const gone = { status: 401, code: 'session_required' }; const fails = async (error) => { const s = setup(A); const done = s.report(); s.settle.reject(error); await done; return [s.cleared, s.user]; }; let s = setup(A); let done = s.report(); await s.report(); eq(s.calls, 1, 'one at a time'); s.settle.resolve(B); await done; eq(s.user === B, true, 'success sets the user'); done = s.report(); eq(s.calls, 2, 'later report'); s.settle.reject(new TypeError('network')); await done; done = s.report(); eq(s.calls, 3, 'report after a failure'); eq(await fails(gone), [1, null], 'cleared'); for (const error of [new TypeError('network'), { status: 401 }, { status: 500 }, { status: 403, code: 'password_change_required' }, null]) eq(await fails(error), [0, A], 'kept'); s = setup(null); await s.report(); eq(s.calls, 0, 'nobody signed in'); for (const next of [B, null, { ...A }]) { s = setup(A); done = s.report(); s.user = next; s.settle.resolve({ username: 'stale' }); await done; eq(s.user === next, true, 'stale success'); s = setup(A); done = s.report(); s.user = next; s.settle.reject(gone); await done; eq([s.cleared, s.user === next], [0, true], 'stale failure'); } let calls = 0; let own; const nested = createSessionCheck(async () => { calls += 1; own = nested(); throw gone; }, () => A, () => {}, () => {}); await nested(); await own; eq(calls, 1, 'own report'); eq([isSessionRequired(gone), isSessionRequired({ status: 401 }), isSessionRequired(undefined)], [true, false, false], 'code only'); console.log('ok');"
```

It prints `ok`.

## Styling

Follow [`../docs/design-system.md`](../docs/design-system.md). Compose screens
from the primitives plus Tailwind layout utilities, use semantic colours
(`bg-surface`, `text-fg-muted`, `border-line`) rather than hex values, keep one
`btn-primary` per view, and check both Night and Day themes at phone and
desktop widths. Fonts are bundled via Fontsource; do not add a font CDN.

## Access behaviour

- Access is enforced by URL guards in `src/routes/` (see Routes), which
  re-run whenever the signed-in user changes.
- `owner` and `admin` see the invoice workspace, staff panel and events
  (including drafts, New and Edit).
- Everyone lands on the module dashboard at `/`, which shows only the boxes
  their permissions allow, plus the Coming soon boxes.
- `staff` see the events list, month view and detail (no drafts, no New or
  Edit) and can change their own password; they are redirected to `/` from
  `/invoices`, `/staff` and the event form routes, so they never receive
  invoice data.
- Accounts flagged `must_change_password` are forced through
  `ChangePassword` at any URL; after the change the URL renders normally.
- Screens never decide what a lost session means; they show these errors like
  any other. `request()` reports a response coded `session_required` or
  `password_change_required` (the code only, never a bare 401/403 or the
  message), and the app re-checks `/auth/me`, one check at a time:
  - the check fails with `session_required` → the user is cleared and returns
    to `/login?redirect=<current page>`; any other failure keeps them signed in;
  - the check succeeds → the returned user is used, so a password reset shows
    the forced `ChangePassword` screen on any page.
- The startup check treats `session_required` as signed out, without a notice.
- If the sign-out request fails, the user stays signed in and sees "Couldn't
  sign out — check your connection and try again." above the page header, or
  inside the card on the forced password screen. It clears on the next attempt.

## Offline behaviour

- While the server can't be reached (a failed request, a 502/503/504, or the
  browser's `offline` event), the signed-in shell shows a persistent
  "Offline – changes can't be saved…" bar above the header. It goes away after
  the next successful request or the browser's `online` event.
- If the startup session check can't reach the server, a "You're offline"
  screen with Retry replaces the sign-in page.

Deep links open offline too: the service worker answers navigations with the
app shell (navigations to `/api/` excluded) and the router renders the URL.
There is no offline
data: nothing is cached from the API and there is no IndexedDB queue. The
service worker precaches the app shell and icons only, and the offline
indicator only reports connectivity.
