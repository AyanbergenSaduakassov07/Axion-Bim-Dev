# P21 contract — R5 team login (first slice)

Frozen 2026-11-25 by the lead. Builds on P18 R5 ([p18 contract](../p18/contract.md) §1–§3): users, opaque
bearer tokens (`axm_…`, SHA-256 stored), per-project roles viewer < editor < owner, 404/403/401 rules, audit log,
fail-closed start-up check. Today a user can only be created and given a token on the server CLI and pastes the
token into the web app. This slice lets a project team sign in and manage access from the browser.

## Outcome

A project owner invites a teammate with a one-time link and a role. The teammate opens the link, chooses a
password and lands in the project. Everyone signs in with name and password and can sign out. Owners see and
change project members and read the project audit log. Each user can create and revoke personal API tokens for
scripts. Auth-off local mode is unchanged.

## Non-goals

SSO/OIDC, email delivery (the owner copies the invite link), password reset by email, 2FA, server-wide admin UI,
shared database or external queue (D-57 stands until measured load needs them), changing the role model.

## Lead decisions (owner may override)

| # | Decision | Reason |
|---|---|---|
| A1 | Passwords hashed with stdlib `hashlib.scrypt` (n=2**15, r=8, p=1, 16-byte salt, 64-byte key), stored as `scrypt$n$r$p$salt_b64$key_b64`; compare with `hmac.compare_digest`. No new dependency. | Memory-hard KDF in the standard library. |
| A2 | Password policy: 12–128 characters, not equal to the user name. No composition rules. | NIST SP 800-63B length-first guidance. |
| A3 | Sign-in issues a **session token** in the existing `api_tokens` table (`kind='session'`, `expires_at` = now + 12 h, sliding: each use extends to now + 12 h, hard cap 7 days from creation). Personal API tokens are `kind='api'`, no expiry unless the user sets 1–365 days. The web keeps using the bearer header in `sessionStorage`; no cookies, so no CSRF surface. | Reuses P18 L1 and the current web client. |
| A4 | Sign-in failures answer 401 `invalid_credentials` with the same body and similar timing whether the name exists or not (hash a dummy password when the user is unknown). | No user enumeration. |
| A5 | Throttle: 5 failed sign-ins per user name per 15 min → 429 `too_many_attempts` with `Retry-After`; also 20 failures per client IP per 15 min. In-memory, per process (single-server D-57). | Stops online guessing without locking accounts permanently. |
| A6 | Invites: an owner creates one for a project and role (`viewer`/`editor`/`owner`). It stores only the SHA-256 of a `axi_<43 url-safe chars>` code, expires after 7 days, and is single-use. Accepting with a new name + password creates the user; accepting while signed in adds the existing user. The response returns the code once. | Same secret handling as tokens. |
| A7 | A project always keeps at least one owner: removing or demoting the last owner answers 409 `last_owner`. | Prevents orphaned projects. |
| A8 | `axiom user passwd NAME` CLI sets a password (prompted, not an argument) so existing CLI-created users and a first server admin can sign in. | Bootstrap without email. |
| A9 | Disabling a user (existing `disabled_at`) or changing their password revokes all their session tokens. | Standard session hygiene. |
| A10 | (Amended 2026-11-25 after Codex T1 stop) The P18 route-enumeration test in `tests/test_api_auth.py` keeps enumerating **every** route, with an explicit allowlist of exactly the three public routes (`POST /auth/login`, `GET /invites/{code}`, `POST /invites/{code}/accept`); each of those is asserted to need no token, every other route still answers 401 without one, and non-member 404 still holds for project routes. Fixture gains the new path parameters. A new route outside the allowlist without a declared action must still fail the suite. | Public routes are required by the outcome; the guard against undeclared routes stays. |
| A11 | (Recorded at T1 review) Known limits, accepted for the single-server slice: the per-name limit lets anyone delay sign-in for a known name for up to 15 min; personal API tokens survive a password change (only sessions are revoked, so scripts keep working); the client IP is the direct peer, so behind a reverse proxy run uvicorn `--proxy-headers --forwarded-allow-ips <proxy address>` (never `*`) or every user shares one IP budget; reverse-proxy access logs must redact `/invites/{code}` paths. | Security review of 8acf05a; no blocking findings. |

## Frozen API slice (`/api/v1`)

Public (no token; still audit-logged on failure):

- `POST /auth/login` `{name, password}` → 200 `{token, expires_at, user: {id, name}}`; 401 `invalid_credentials`;
  429 `too_many_attempts`.
- `GET /invites/{code}` → 200 `{project_name, role, expires_at}`; 404 `invite_not_found` when unknown, used or
  expired (one code for all three).
- `POST /invites/{code}/accept` `{name, password}` (new user) or empty body with a bearer token (existing user)
  → 200 `{token, expires_at, user, project_id}`; 404 as above; 409 `name_taken`; 422 password policy.

Authenticated, no project:

- `POST /auth/logout` → 204; revokes the presenting token.
- `GET /me` → `{id, name, auth: "on"|"off"}` (auth off → `{id: null, name: "local", auth: "off"}`).
- `PUT /me/password` `{current, new}` → 204; revokes other sessions (A9); 401 when `current` is wrong.
- `GET /me/tokens` → `[{id, label, kind, created_at, last_used_at, expires_at}]` (no secrets; own tokens only).
- `POST /me/tokens` `{label, days?}` → 201 `{id, token, expires_at}` (`kind='api'`; token shown once).
- `DELETE /me/tokens/{id}` → 204; 404 when not the caller's.

Project (action per P18 §2):

- `GET /projects/{id}/members` (read) → `[{user_id, name, role, created_at}]`.
- `PUT /projects/{id}/members/{user_id}` `{role}` (admin) → 200; 409 `last_owner`.
- `DELETE /projects/{id}/members/{user_id}` (admin) → 204; 409 `last_owner`.
- `POST /projects/{id}/invites` `{role}` (admin) → 201 `{id, code, expires_at}`.
- `GET /projects/{id}/invites` (admin) → open invites `[{id, role, created_at, expires_at, created_by}]`.
- `DELETE /projects/{id}/invites/{invite_id}` (admin) → 204.
- `GET /projects/{id}/audit-log?limit=` (admin) → P18 `list_audit_log` rows for the project.

With auth off, the auth endpoints answer 404 `auth_off` except `GET /me`; project member/invite/audit endpoints
work as the local owner.

## T1 — backend (Codex, `agent/p21-codex-auth-backend`, worktree `../axiom-bim-dev-p21-t1`)

Owned paths: `src/axiom/auth.py`, `src/axiom/repo/auth.py`, `src/axiom/repo/tables.py` (auth tables only),
`src/axiom/repo/migrations/versions/0023_team_login.py`, `src/axiom/services/auth.py`, `src/axiom/api/auth.py`,
new `src/axiom/api/team.py` (router for this slice, included from `app.py`), `src/axiom/api/app.py` (include
router only), `src/axiom/api/schemas.py` (new models only), `src/axiom/cli.py` (`user passwd` only),
`tests/test_auth*.py`, `tests/test_api_auth.py` (see amendment A10), `tests/test_team*.py`, `apps/web/src/api/openapi.json`, `apps/web/src/api/schema.d.ts`
(regenerated only).

Migration 0023 (down-revision 0022): `users.password_hash TEXT NULL`; `api_tokens.kind TEXT NOT NULL DEFAULT
'api' CHECK in (api, session)`, `api_tokens.expires_at NULL`; table `invites (id PK, project_id FK, role CHECK,
code_sha256 CHAR(64) UNIQUE, created_by FK users NULL, created_at, expires_at, used_at NULL, used_by FK users NULL)`.
Downgrade drops them. `user_for_token` rejects expired tokens and applies the A3 sliding window.

Acceptance (tests first, each fails before the change):

- password kernel: hash/verify round-trip, wrong password, policy edges (11/12/128/129 chars, equals name);
- login: success, wrong password and unknown user give identical 401 bodies; throttle 429 after 5 per name and
  20 per IP with `Retry-After`; disabled user cannot sign in;
- session: expiry, sliding extension, 7-day cap, logout revokes, password change revokes other sessions;
- invites: create → get → accept as new user (member with the invited role) and as existing signed-in user; reuse,
  expiry and revoked invite all 404; `name_taken` 409;
- members: set role, remove, last-owner 409 on demote and remove; viewer/editor get 403 on admin routes,
  non-member 404 (the P18 route-enumeration test covers the new routes automatically — keep it passing);
- tokens: list shows no secrets; create shows the token once; delete someone else's → 404;
- audit log rows for login success/failure, invite create/accept, member change, token create/revoke;
- `axiom user passwd` sets a usable password;
- auth off: auth endpoints 404 `auth_off`, `GET /me` local, existing auth-off tests unchanged.

Gate: `uv run ruff check . && uv run ruff format --check . && uv run pytest -q` green; regenerate API types
(`uv run python scripts/export_openapi.py && (cd apps/web && npm run gen:api)`); web typecheck still passes.

## T2 — web (Claude, `agent/p21-claude-auth-web`, worktree `../axiom-bim-dev-p21-t2`, after T1 merges)

Owned paths: `apps/web/src/api/client.ts` (sign-in/out), new `apps/web/src/pages/SignIn.tsx`,
`apps/web/src/pages/Invite.tsx`, `apps/web/src/pages/Account.tsx`, `apps/web/src/pages/Members.tsx`, the shell
and router entries for them, `apps/web/src/api/queries.ts` (new hooks), i18n en/ru/kk, `apps/web/e2e/team.spec.ts`.

- Sign-in screen: name + password (token paste kept behind "Use an API token" for scripts/CLI users); sign-out in
  the shell; a 401 on an expired session returns to sign-in with a notice.
- `/invite/:code`: shows project and role; new-user form (name, password, confirm) or "Join as <name>" when
  signed in.
- Account: change password; personal tokens list/create (show once, copy)/revoke.
- Project Members (owners see controls, others read-only): members with role select and remove, invite create
  with copyable link, open invites with revoke, audit log table.
- Playwright on the auth-on server: owner invites → second browser context accepts → signs in → sees the project
  with the invited role; viewer cannot see member controls; last-owner demotion shows the 409 message; logout
  then back button does not show project data.

## Order and review

T1 (Codex) first; Claude reviews T1 read-only and runs the gate, then merges. T2 (Claude) builds on merged main;
Opus review; lead runs the full backend + web + Playwright gates, updates the status table, pushes private
`origin` only. Security review (security-reviewer agent) on T1 before merge.

## Status

| Task | Owner | Branch | State |
|---|---|---|---|
| T1 | Codex | agent/p21-codex-auth-backend | merged 793dbeb (8acf05a + lead fixes fa4fce7 from security review: scrypt outside the throttle lock, password-change throttle); pytest 824 passed |
| T2 | Claude | agent/p21-claude-auth-web | merged 99ebd18 (befadac + review fixes 47ac025: sign-out clears caches before logout, existing-user sign-in on the invite page, join keeps the tab session); Opus + security review approved; web 40 unit, Playwright 29 passed (2 corpus skips), pytest 824 passed |
