# Executive Summary

Verification taxonomy (verbatim): `VERIFIED IMPLEMENTED`, `PARTIALLY IMPLEMENTED`, `NOT IMPLEMENTED`, `CONFIGURED BUT UNVERIFIED`, `PRODUCTION VERIFIED`, `UNKNOWN / NEEDS VERIFICATION`. Code is source of truth; no live production check was run in this audit, so nothing here is newly labelled `PRODUCTION VERIFIED`.

## Verdict
A coherent single-backend modular monolith: REST, local stdio MCP, and remote `/mcp` share much of `app/services/tracker_service.py`; credential types are cleanly separated (PAT/web JWT rejected at `/mcp`, OAuth token rejected as web session); owner-scoping was verified on traced lookups; quick-add idempotency and OAuth PKCE/rotation are real. Main weaknesses are incomplete event history from web CRUD, a write PAT's REST hard-delete power, conditional JWT-secret fallback, stale bootstrap schema, and absent CI/IaC.

## Maturity rubric (evidence-based, no percentages)
Scale: 1 ad-hoc, 2 functional, 3 structured, 4 hardened, 5 operated.
| Area | Level | Basis |
|---|---|---|
| Backend/domain | 3 | service layer partial; CRUD bypass |
| Auth/MCP | 3 | strong separation; races, localStorage JWT |
| Data | 3 | 15 tables; drift, RLS unknown |
| Frontend | 2 | one 1,077-line client component, 100-row cap |
| Analytics | 2 | formulas real, event history incomplete |
| Testing/ops | 2 | 48+10 tests pass; no CI, Docker untested |

## Top 5 priorities
1. Fail startup if `JWT_SECRET` unset/short; separate web/OAuth signing keys (`app/security.py:13-23`).
2. Deny PAT hard-deletes (or audit + explicit delete scope) (`app/routes.py:332-665`, `app/deps.py:108-114`).
3. Route web create/stage/delete through service layer writing events+audit; add `recruiter_replied` writer.
4. Regenerate `schema.sql`/compose bootstrap from models+migrations; test migrations in CI.
5. Add CI (backend, mcp_server, frontend typecheck/test), pagination beyond 100 rows, `/mcp` rate/body limits.
