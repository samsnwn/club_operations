# Initial Architecture Skeleton

This repository uses a modular-monolith direction: a React PWA frontend, the
FastAPI platform backend, and (for now) an independent Phase 0.5 invoice
service.

## Top-level structure

- `frontend/` — React + TypeScript + Vite PWA
- `backend/` — FastAPI platform backend (`/api/v1`)
- `invoice-service/` — independent Phase 0.5 invoice ingestion/review service (`/api/v1`, own SQLite store)
- `infra/` — deployment and environment scaffolding (Docker Compose, HTTPS setup)
- `docs/` — product, architecture, milestones, and implementation notes

## Phase 0.5 invoice service boundary

The invoice service is deliberately separate and owns its SQLite store plus
captured original files. The browser only talks to the platform backend, which
exposes an owner/admin-only facade under `/api/v1/invoices/*`. The service's
own port (`:8081`) must remain internal because its token bypasses facade
authentication.

Implemented today: local drop-folder ingestion, extraction and the review
queue, plus import from the owner's Google Drive invoice folder (read-only
service account; the local inbox stands in during development). No email
ingestion in Phase 0.5. Stubbed: Google Sheets export. Not started:
the scheduled catch-up run and automatic digest sending. Confirmed invoice data is
intended to flow into the main platform's Documents and Finance modules later
rather than being throwaway work.

Faults have one error shape in both services: `{"detail": "<message>",
"code": "<stable_code>"}`, with the codes defined once per service in
`app/core/errors.py`. The facade's `_request` is the only place that
translates them: an unreachable or timed-out service becomes 503
`invoice_service_unavailable`, a refused internal token becomes 502
`invoice_service_misconfigured`, and any other service error passes through
with its status, `detail` and `code` (never an invented one). The frontend
treats itself as offline only when fetch fails or a 502/503/504 arrives
without a JSON `detail` body (the proxy's empty 502 when the backend is
down), so invoice-service faults show inline on the invoice screen instead of
the Offline bar.

## Data and integration direction

- Backend is source of truth for operational data.
- Offline actions (especially stock counts) are queued client-side and synchronised to backend.
- AI assistant is read-only and references source records/documents.

## Authentication and trust boundaries

- **Self-managed accounts.** The backend owns a `users` table (Argon2id
  password hashes) and an `auth_sessions` table. There is no external identity
  provider, no JWT, and no public registration; accounts are created by an
  administrator, and the first owner is bootstrapped from the CLI
  (`python -m app.cli create-user`).
- **Sessions.** Login returns an opaque random token in an HttpOnly,
  `SameSite=Lax` cookie. Only the SHA-256 of the token is stored, so a database
  read never exposes a usable session. Expiry, logout, deactivation and role
  changes delete session rows, revoking access immediately.
- **CSRF posture.** `SameSite=Lax` blocks cross-site state-changing requests;
  the backend additionally rejects state-changing requests whose `Origin`
  header is not same-origin or in `ALLOWED_ORIGINS`. No CSRF tokens are issued.
  Production must serve over HTTPS with `SESSION_COOKIE_SECURE=true`.
- **Roles.** `owner` manages every account; `admin` manages `staff` accounts
  only; `staff` can sign in and change their own password. Invoice review,
  including every `/api/v1/invoices/*` route, is restricted to `owner` and
  `admin`; staff accounts never receive invoice data. No one can change their
  own role or deactivate themselves, and the last active owner cannot be
  removed or demoted.
- **Forced password change.** Administrator-created and reset accounts carry
  `must_change_password`; every normal route rejects them with `403` until the
  password is changed through the authenticated `/auth/password` endpoint.
- **Session error codes.** Two stable codes (`backend/app/core/errors.py`) tell
  the frontend about the session: `session_required` on the `401` for a missing
  or expired session or an inactive account, and `password_change_required` on
  the `403` above. A refused sign-in and "Insufficient permissions" carry no
  code. The frontend decides on the code only: `request()` reports it once and
  one rule (`frontend/src/sessionCheck.ts`) re-checks `/auth/me`, clearing the
  user only if that check fails with `session_required`. Screens never decide.
- **Trust boundary with the invoice service.** The browser never talks to the
  invoice service directly. The backend facade authenticates the cookie and
  forwards the username as `X-Reviewer` alongside the internal service token.
  The invoice service trusts `X-Reviewer` **only** when the internal token is
  also valid, and records it as `reviewed_by`; a token-only call remains
  attributed to `backend`. Per-user review tokens are no longer supported.
  The invoice service port (`:8081`) must stay internal because that token
  bypasses facade authentication; the dev compose binds it to loopback only,
  and the service refuses to start with the known development token outside
  `INVOICE_ENVIRONMENT=development`.
