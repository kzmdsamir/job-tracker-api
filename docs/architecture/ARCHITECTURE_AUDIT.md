# Architecture Audit

Verification taxonomy (verbatim): `VERIFIED IMPLEMENTED`, `PARTIALLY IMPLEMENTED`, `NOT IMPLEMENTED`, `CONFIGURED BUT UNVERIFIED`, `PRODUCTION VERIFIED`, `UNKNOWN / NEEDS VERIFICATION`. Code is source of truth; no live production check was run in this audit, so nothing here is newly labelled `PRODUCTION VERIFIED`.

## 1. Hardcoded JWT fallback; same key web+OAuth
**Status (v0.13.0): CLOSED in code** — fail-closed JWT validation, ephemeral dev/test secret only, `typ` purpose separation. Same signing key remains; rotation/separate keys still recommended.
- **Evidence:** `app/security.py:13-23`
- **Severity:** Critical if unset in prod / High
- **Why it matters / scenario:** Forge web JWT if deployed secret unset
- **Recommended practical fix:** Fail-fast; separate keys; rotate

## 2. Write PAT hard-deletes via REST, unaudited
**Status (v0.13.0): CLOSED** — PAT hard DELETE returns 403 with rejected audit; soft-archive remains allowed.
- **Evidence:** `app/routes.py:332-665; app/deps.py:108-114`
- **Severity:** High
- **Why it matters / scenario:** Stolen write PAT destroys records despite MCP no-delete
- **Recommended practical fix:** Block PAT DELETE or delete scope+audit

## 3. 7-day JWT localStorage, no revocation/CSP
- **Evidence:** `frontend/lib/api.ts; app/security.py`
- **Severity:** High
- **Why it matters / scenario:** XSS exfiltrates long-lived full-scope session
- **Recommended practical fix:** HttpOnly cookie/short token, CSP, revocation

## 4. Bootstrap schema 9 tables behind
**Status (v0.13.0): CLOSED** — `schema.sql` covers all 15 models; consistency test + CI PostgreSQL apply.
- **Evidence:** `schema.sql; docker-compose.yml`
- **Severity:** High (fresh installs)
- **Why it matters / scenario:** Compose cannot serve OAuth/quick-add/archive
- **Recommended practical fix:** Generate schema; migration test

## 5. Web CRUD bypasses events/audit; recruiter_replied unwritten
**Status (v0.13.0): CLOSED** — web CRUD uses shared service events/audit; explicit employer-response event writer; median/stale honesty split.
- **Evidence:** `app/routes.py; tracker_service.py:626`
- **Severity:** Medium
- **Why it matters / scenario:** Analytics undercounts; response rate stage-only
- **Recommended practical fix:** Service-layer all mutations; reply writer

## 6. OAuth races, grant_types unenforced, revoke unauthenticated
**Status (v0.13.0): PARTIALLY CLOSED** — atomic code/refresh claims with race test. Grant-type/revoke notes remain lower-risk follow-ups.
- **Evidence:** `app/oauth.py`
- **Severity:** Medium
- **Why it matters / scenario:** Double code/refresh issue
- **Recommended practical fix:** Atomic conditional updates/locking

## 7. No CI/IaC; tests SQLite create_all, migrations untested
**Status (v0.13.0): CI CLOSED in repo** — GitHub Actions backend PostgreSQL/MCP/frontend; first hosted run still to verify. IaC absent.
- **Evidence:** `pytest.ini; tests/`
- **Severity:** Medium
- **Why it matters / scenario:** Postgres/JSONB drift ships unseen
- **Recommended practical fix:** CI with Postgres + migrations

## 8. RLS only api_tokens, no policies
- **Evidence:** `migrations/2026-12-25_api_tokens.sql`
- **Severity:** Medium
- **Why it matters / scenario:** App-layer isolation only; prod unknown
- **Recommended practical fix:** Policies or document service-role model

## 9. /mcp no rate limit, unbounded body buffer pre-auth
**Status (v0.13.0): CLOSED** — streaming 256KB default body cap (413) + per-principal/IP rate limit (429 + Retry-After).
- **Evidence:** `app/mcp_remote.py:411-421`
- **Severity:** Medium
- **Why it matters / scenario:** Memory/DoS
- **Recommended practical fix:** Body cap + limiter

## 10. Frontend 100-row silent truncation, non-atomic edits
- **Evidence:** `frontend/app/page.tsx:103`
- **Severity:** Medium
- **Why it matters / scenario:** Board/KPI/export incomplete at scale
- **Recommended practical fix:** Server pagination; quick-add for web

## 11. Prompt injection via job text to write agents
- **Evidence:** `prompt_templates.py; mcp_remote.py`
- **Severity:** Medium
- **Why it matters / scenario:** Untrusted text steers mutations
- **Recommended practical fix:** Truncate/label, approval-first writes

## 12. Analytics load-all Python; archived leave history
- **Evidence:** `analytics_service.py`
- **Severity:** Low
- **Why it matters / scenario:** Slow at scale; metrics shift retroactively
- **Recommended practical fix:** SQL aggregation; cohort snapshots

## Hardening sprint note
Findings 3 (localStorage session), 8 (RLS policies), 10 (frontend
pagination), 11 (prompt-injection residual risk), and 12 (analytics
scale) were outside the surgical P0/P1 spec and remain open follow-ups.
Production v0.13.0 requires the event-types migration, deploy, and live
smoke before any `PRODUCTION VERIFIED` label.
