# P0/P1 Hardening Sprint Report (v0.13.0)

Issue: #11. Status: code/tests complete locally; production migration,
deploy, and live smoke pending. Do not close #11 until those pass.

## Fixes

1. JWT fail-closed outside explicit development/test; missing,
   placeholder, or <32-char `JWT_SECRET` refuses boot. Dev/test uses an
   ephemeral per-process secret. Web/OAuth `typ` purpose claims added;
   legacy web tokens without `typ` remain accepted until expiry.
2. PAT hard DELETE on companies/jobs/applications/notes returns 403
   with rejected audit rows. Soft-archive remains `tracker:write`.
   JWT hard delete still works and is audited.
3. `schema.sql` synced to all 15 models (columns/types/PK/FK/unique/
   indexes), with an automated model-vs-schema consistency test.
4. Web CRUD routes through shared service events/audit. Explicit event
   writer `POST /applications/{id}/events` supports employer-response
   types. Analytics splits median stage-change vs median first
   employer response (`null`, sample 0 when none) and stale employer
   vs user activity clocks; user notes do not reset stale.
5. OAuth code redemption and refresh rotation use atomic conditional
   UPDATEs; threaded race test yields exactly one winner each.
6. Remote `/mcp` streams with `MCP_MAX_BODY_BYTES` cap (default
   256KB, 413) and per-principal/IP rate limit (default 120/min,
   429 + `Retry-After`).
7. Stdio/remote parity: identical 12 tool names, shared summary and
   deadlines shapes (`GET /deadlines`, legacy fallback), structured
   error envelopes on both transports.
8. GitHub Actions CI: PostgreSQL schema + all migrations + backend
   pytest, MCP tests, frontend `npm ci`/test/build. No prod secrets.

## Verification (local)

- Backend: full pytest suite (see final count in issue comment).
- MCP: `pytest -q mcp_server/tests` — 10 passed.
- Frontend: `npm test` passed; `npm run build` passed.
- PostgreSQL schema/migration apply runs in CI (no local psql/docker
  in the build environment); first hosted CI run must be checked.

## Production steps (parent browser)

1. Supabase SQL Editor: run
   `migrations/2026-12-26_hardening_event_types.sql` verbatim.
2. Confirm Render env: strong `JWT_SECRET` (>=32 chars, not a
   placeholder) and `APP_ENV=production`. The app will refuse to boot
   otherwise — that is intentional fail-closed behavior.
3. Render manual deploy latest commit; verify `/health` v0.13.0 and
   `/health/db` ok; frontend 200.
4. Live smoke: web login, PAT archive allowed + PAT hard-delete 403,
   analytics median/stale fields, remote MCP tools/list = 12,
   unauthenticated `/mcp` 401, oversized `/mcp` body 413.
5. Tick/close issue #11 and update sheets only after smoke passes.

## Remaining audit follow-ups (outside this surgical spec)

LocalStorage session/CSP, RLS policies, frontend >100-row pagination,
prompt-injection residual risk, analytics load-all scaling, separate
web/OAuth signing keys.
