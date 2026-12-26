# P0/P1 Hardening Sprint Report (v0.13.0)

Issue: #11. Status: `PRODUCTION VERIFIED` — migration, deploy,
live smoke, and CI all passed 2026-12-26. Issue #11 closed.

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

## Verification

- Backend: 58 passed. MCP: 10 passed. Frontend test + build passed.
- CI: GitHub Actions run 2 succeeded (PostgreSQL schema + all
  migrations, backend + MCP tests, frontend build).
- Production: event-types migration applied, `APP_ENV=production`
  set, v0.13.0 deployed; `/health` v0.13.0, `/health/db` ok,
  frontend 200.
- Live smoke passed: login, quick-add, PAT archive allowed, PAT
  hard-delete 403, unarchive, analytics median/stale fields,
  daily-triage 200, unauthenticated `/mcp` 401, oversized body 413.
  Test records/tokens cleaned up; counts only.

## Remaining audit follow-ups (outside this surgical spec)

LocalStorage session/CSP, RLS policies, frontend >100-row pagination,
prompt-injection residual risk, analytics load-all scaling, separate
web/OAuth signing keys.
