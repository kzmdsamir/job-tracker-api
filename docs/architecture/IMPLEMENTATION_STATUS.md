# Implementation Status — Phase 1–5 Matrix

Verification taxonomy (verbatim): `VERIFIED IMPLEMENTED`, `PARTIALLY IMPLEMENTED`, `NOT IMPLEMENTED`, `CONFIGURED BUT UNVERIFIED`, `PRODUCTION VERIFIED`, `UNKNOWN / NEEDS VERIFICATION`. Code is source of truth; no live production check was run in this audit, so nothing here is newly labelled `PRODUCTION VERIFIED`.

| Phase | Feature | Evidence | Status | Gap / Risk |
|---|---|---|---|---|
| 1 | Hashed revocable PATs, JWT-only token mgmt, dual auth, scopes, rate limit | api_tokens model/migration; deps scope checks | `VERIFIED IMPLEMENTED` | In-memory limiter; PAT non-expiring default |
| 1 | Local stdio MCP, SDK v2 MCPServer, httpx, no DB, 5 read tools | mcp_server/server.py, client.py | `VERIFIED IMPLEMENTED` | Hardening parity test covers tools/summary/deadlines/errors |
| 2 | timezone/work_mode/tags/currency/description/follow_up_due_at | models + phase2 migration | `VERIFIED IMPLEMENTED` | next_step has no migration |
| 2 | Legacy localStorage sync server-wins | frontend/lib/extrasSync.ts:48 | `PARTIALLY IMPLEMENTED` | Skipped/>100-row jobs can mark synced |
| 3 | Idempotency/events/audit tables, atomic quick-add, 409/replay, duplicate warnings | tracker_service quick_add; phase3 migration | `VERIFIED IMPLEMENTED` | Remote auto-key retry can duplicate |
| 3 | 5 write tools, tracker:write, no MCP delete | both MCP surfaces | `VERIFIED IMPLEMENTED` | PAT hard-delete blocked 403 + rejected audit (hardening) |
| 4 | Shared service, remote /mcp, Origin/CORS, OAuth PKCE S256, RFC9728, consent, connected apps | app/mcp_remote.py, app/oauth.py, SettingsView | `VERIFIED IMPLEMENTED` | Atomic conditional code/refresh claims (hardening) |
| 4 | Remote resources | guard intercepts resources/read app/mcp_remote.py:392-510; handlers raise 401 :318-340 | `PARTIALLY IMPLEMENTED` | SDK-layer workaround |
| 5 | Analytics/triage formulas numerator/denominator, stale, velocity, median | analytics_service.py | `VERIFIED IMPLEMENTED` | Web CRUD events + explicit employer-response writer; median/stale split (hardening) |
| 5 | Soft-archive/unarchive, include_archived | phase5 migration, routes, MCP archive | `VERIFIED IMPLEMENTED` | Mutations while archived allowed |
| 5 | 3 resources + 3 prompts both surfaces, daily_triage read-only | mcp_remote.py:324-356; mcp_server/server.py:162-234 | `VERIFIED IMPLEMENTED` | Remote resource guard caveat |
| 5 | Analytics frontend, funnel, archive toggle, themes | AnalyticsView.tsx, page.tsx | `VERIFIED IMPLEMENTED` | KPI response-rate differs from analytics |
| 0 | CI | `.github/workflows/ci.yml` Postgres schema+migrations, MCP, frontend | `VERIFIED IMPLEMENTED` | render.yaml/vercel.json/RLS policies still absent |
| 0 | Live prod state, deployed secrets, Supabase RLS | no live check in audit | `UNKNOWN / NEEDS VERIFICATION` | Prior reports are claims, not re-verified |

Detail: [BACKEND_ARCHITECTURE.md](BACKEND_ARCHITECTURE.md), [AUTHENTICATION_SECURITY.md](AUTHENTICATION_SECURITY.md), [MCP_TOOLS_RESOURCES_PROMPTS.md](MCP_TOOLS_RESOURCES_PROMPTS.md), [ANALYTICS_ARCHITECTURE.md](ANALYTICS_ARCHITECTURE.md).

## Hardening sprint (v0.13.0, issue #11)

| Item | Evidence | Status |
|---|---|---|
| JWT fail-closed + `typ` purpose separation | `app/config.py`, `app/security.py`, `tests/test_hardening.py` | `VERIFIED IMPLEMENTED` |
| PAT hard-delete blocked + rejected audit; archive allowed | `app/deps.py`, service delete guards | `VERIFIED IMPLEMENTED` |
| `schema.sql` synced to 15 models | schema consistency test; CI PostgreSQL apply | `VERIFIED IMPLEMENTED` |
| Event history + analytics honesty | shared CRUD service, `POST /applications/{id}/events`, median/stale split | `VERIFIED IMPLEMENTED` |
| OAuth atomic code/refresh claims | conditional UPDATEs + threaded race test | `VERIFIED IMPLEMENTED` |
| Remote `/mcp` body cap + per-principal/IP rate limit | `McpWriteScopeGuard`, 413/429 tests | `VERIFIED IMPLEMENTED` |
| stdio/remote parity | `GET /deadlines`, shared summary/error envelope, contract test | `VERIFIED IMPLEMENTED` |
| CI | `.github/workflows/ci.yml` | `CONFIGURED BUT UNVERIFIED` until first GitHub run |
| Production v0.13.0 | migration/deploy/live smoke by parent | `UNKNOWN / NEEDS VERIFICATION` |
