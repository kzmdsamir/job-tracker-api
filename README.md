# Job Tracker API

FastAPI + PostgreSQL job application tracker. Week 1 CV skill project for kz.

Goal: track jobs, applications, companies, notes, status pipeline, search, stats.
Stack: Python, FastAPI, PostgreSQL, SQLAlchemy, Pydantic, JWT, Docker, pytest, Next.js.

## Live

| Service | URL |
|---|---|
| Frontend dashboard (Vercel) | https://job-tracker-api-two.vercel.app |
| Backend API + remote MCP (Render, v0.12.0) | https://job-tracker-api-n9h5.onrender.com |
| API docs (Swagger) | https://job-tracker-api-n9h5.onrender.com/docs |
| Health | https://job-tracker-api-n9h5.onrender.com/health |
| DB health | https://job-tracker-api-n9h5.onrender.com/health/db |

Verified 2026-12-24: frontend HTTP 200, `/health` ok v0.6.0,
`/health/db` ok. Render free tier may cold-start after idle.

## Status
- Day 1 done: project setup, `/health`, requirements, env example, tests.
- Day 2 done: PostgreSQL schema live on Supabase, DB health ok.
- Day 3+4 done: CRUD, search/filter/pagination, stats, JWT auth.
- Day 5 done: Docker + docker-compose (run untested, no Docker in build env).
- Day 6 done: Next.js frontend dashboard live on Vercel, backend live on Render.
- Day 7 review done: companies per-user isolation, auth rate limit, security review, CV line. **Deploy order: run `migrations/2026-12-24_companies_per_user.sql` in Supabase first, then redeploy Render v0.7.0.**

## Run locally
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```
Open: http://127.0.0.1:8000/health
Docs: http://127.0.0.1:8000/docs

## Test
```bash
pytest -q
```

## Architecture
Next.js dashboard (Vercel) -> FastAPI REST API (Render) -> PostgreSQL (Supabase pooler). JWT Bearer auth, PBKDF2 password hashing, SQLAlchemy ORM, Pydantic validation, per-user isolation for companies/jobs/applications/notes, in-memory auth rate limit (20/min/IP, env-tunable; single-instance only), exact-origin CORS (frontend + localhost + scoped own-Vercel-preview pattern; no wildcard).

## Features
Register/login, companies/jobs/applications/notes CRUD, search/filter/pagination, pipeline stats, deadline window, Swagger docs, health + DB health, Docker/compose files (build/run untested in build env).

## CV line
Built and deployed Job Tracker (Next.js + FastAPI + PostgreSQL on Supabase/Render/Vercel) with JWT auth, per-user CRUD, search/pagination and pipeline stats — https://job-tracker-api-two.vercel.app

## API
- `GET /health`
- `POST /auth/register`, `POST /auth/login`
- `GET/POST /jobs`, `GET/PATCH/DELETE /jobs/{id}`
- `GET/POST /applications`, status pipeline
- `GET /stats`, search/filter/pagination, 

CV line only after live deploy + GitHub push.


## Day 2 - Supabase / PostgreSQL schema

Status: schema + queries + DB health code ready. Live Supabase test pending a NEW separate Supabase project (do not reuse Kazi Motors DB).

1. Create new Supabase project `job-tracker-api`.
2. SQL Editor: run `schema.sql`, then `queries.sql`.
3. Project Settings > Database > copy pooler connection string.
4. Local `.env`: `DATABASE_URL=postgresql://...` (never commit).
5. Run API, open `/health/db` -> `{"database":"ok"}`.

Tables: users, companies, jobs, applications, notes. FKs, indexes, status/salary checks.

## Day 3 + Day 4 - CRUD + JWT auth (v0.4.0)

Auth: `POST /auth/register`, `POST /auth/login`, `POST /auth/token` (Swagger form), `GET /auth/me`.
Passwords hashed with PBKDF2-HMAC-SHA256 (600k iterations, per-user salt). JWT HS256 via PyJWT.
Set a real `JWT_SECRET` env var in production (Render); without it a dev-only fallback is used with a warning.

Protected CRUD (Bearer token, jobs/applications/notes scoped to the owner):
- Companies: `POST/GET /companies`, `GET/PATCH/DELETE /companies/{id}`
- Jobs: `POST/GET /jobs`, `GET/PATCH/DELETE /jobs/{id}`; search `?q=`, filter `?company_id=`, `?status=`, pagination `?skip=&limit=`
- Applications: `POST/GET /applications`, `GET/PATCH/DELETE /applications/{id}`; filter `?status=`, search `?q=`, pagination
- Notes: `POST/GET /applications/{id}/notes`, `PATCH/DELETE /notes/{id}`
- Stats: `GET /stats` (totals, by-status pipeline, deadlines in next 7 days)

List responses: `{items, total, skip, limit}`. Swagger: `/docs` (Authorize with email+password).
Tests: `pytest -q` (SQLite in-memory, full register->CRUD->stats flow + user isolation).

## Day 5 - Docker + Linux (v0.5.0)

One command runs app + PostgreSQL 16 locally, same everywhere:

```bash
cp .env.example .env   # set POSTGRES_PASSWORD + JWT_SECRET in .env
docker compose up --build
```

- App: http://127.0.0.1:8000/health , docs: http://127.0.0.1:8000/docs
- DB check: http://127.0.0.1:8000/health/db
- Stop: `docker compose down` (data kept in `postgres_data` volume)
- Full reset incl. DB data: `docker compose down -v`
- Logs: `docker compose logs -f app`

How it works:
- `Dockerfile`: python:3.12-slim, deps layer cached, non-root `appuser`,
  healthcheck on `/health`, uvicorn on `${PORT:-8000}`.
- `docker-compose.yml`: `app` + `db` (postgres:16-alpine, named volume,
  `pg_isready` healthcheck, app waits for healthy DB).
- `schema.sql` is mounted to `/docker-entrypoint-initdb.d/` so tables are
  created on first init of an empty volume only.
- Local compose DB has no TLS, so its `DATABASE_URL` uses
  `?sslmode=disable`. Hosted Supabase/Render keeps `sslmode=require`.
- No real secrets in Docker files: compose defaults are local-dev only,
  real values come from `.env` (git-ignored). Production stays on
  Render + Supabase and does not use compose.

## Reports

Live test reports: [docs/reports/](docs/reports/README.md)

## Day 6 - Frontend dashboard (v0.6.0)

Next.js (App Router, TypeScript) dashboard in `frontend/`:
login/register, stats, pipeline counts, companies CRUD, jobs CRUD,
search/filter (text, status, company), mark applied, application
pipeline status update, delete.

```bash
cd frontend
cp .env.example .env.local   # NEXT_PUBLIC_API_URL, default Render API
npm install
npm run dev                  # http://localhost:3000
npm run build                # production build check
```

Backend CORS: production frontend + localhost exact origins, plus this
project's own Vercel preview origins (`job-tracker-api-*-kazisamirs-projects.vercel.app`)
so preview deployments can log in; unrelated `*.vercel.app` origins are
rejected. Extra exact origins via `CORS_ORIGINS` env (comma-separated);
`CORS_ORIGIN_REGEX` overrides the preview pattern (empty disables it).
Screenshot: `docs/reports/day6-frontend-login.png`.
Live frontend: https://job-tracker-api-two.vercel.app (Vercel, root `frontend/`,
`NEXT_PUBLIC_API_URL=https://job-tracker-api-n9h5.onrender.com`).
Live backend: https://job-tracker-api-n9h5.onrender.com (Render, v0.6.0).
Deploy report: [docs/reports/2026-12-24-day6-frontend-deploy-report.md](docs/reports/2026-12-24-day6-frontend-deploy-report.md)


## Phase 1 MCP (local, read-only)

Scoped personal access tokens (`/auth/tokens`, JWT session required to
create/list/revoke) plus a local `stdio` MCP server in `mcp_server/`
(official Python MCP SDK v2, `MCPServer`, pinned `mcp==2.4.1`).
Five read-only tools, no database access, no write/delete tools.
**Deploy order: run `migrations/2026-12-25_api_tokens.sql` in Supabase
first, then redeploy Render v0.8.0.** Setup: `mcp_server/README.md`.

## Phase 2 persisted job details (v0.9.0)

Browser-local job details now persist in PostgreSQL as typed columns:
`jobs.work_mode`, `jobs.tags`, `jobs.currency`, `jobs.description`,
`applications.follow_up_due_at`, and `users.timezone` (IANA-validated,
default `Asia/Dhaka`). Employer deadlines (`jobs.deadline`) and personal
follow-ups are separate fields and separate MCP/stats counts.

The frontend shows a one-time **Sync now** banner when legacy
`job_tracker_extras_v1` data exists. Sync only backfills empty server
fields, appends legacy notes only when an identical note is absent, and
keeps the raw local backup intact after success. New edits write directly
to the API.

**Deploy order: run `migrations/2026-12-26_phase2_job_extras.sql` in
Supabase first, then redeploy Render v0.9.0 and the Vercel frontend.**
MCP remained local and read-only through Phase 2.

## Phase 3 reliable writes, events, and audit logs (v0.10.0)

Atomic `POST /jobs/quick-add` creates/reuses the company and creates the
job, application, optional note, business event, audit log, and
idempotency record in one transaction. Replaying the same
`Idempotency-Key` + payload returns the stored response; the same key
with a different payload returns `409`. Possible duplicates are returned
as warnings and never block legitimate repeat postings.

`application_events` (business timeline) and `audit_logs`
(actor/client/tool accountability) are separate tables. Stage moves,
follow-ups, notes, job updates, and quick-add record audit entries;
stage/follow-up/note/creation also record application events.

The local stdio MCP server now exposes 10 tools: the original 5 reads
plus `quick_add_application`, `move_application_stage`,
`update_job_details`, `set_follow_up`, and `add_application_note`.
Writes require `tracker:write`; there are no delete/archive MCP tools
and no Streamable HTTP/OAuth. Write timeouts return
`status: "uncertain"`.

**Deploy order: run
`migrations/2026-12-26_phase3_writes_events_audit.sql` in Supabase
first, then redeploy Render v0.10.0.**

## Phase 4 remote MCP + OAuth 2.1 (v0.11.0)

Cloud/mobile AI hosts can connect directly to the Streamable HTTP MCP
endpoint at `https://job-tracker-api-n9h5.onrender.com/mcp` — no local
Python process needed. The same 10 workflow tools as local stdio are
exposed (no delete/archive tools), backed by the shared service layer in
`app/services/tracker_service.py` that REST routes also call.

Authorization is OAuth 2.1 authorization code + PKCE (S256 required)
with an explicit consent screen in the frontend
(`/oauth/consent`), dynamic client registration
(`POST /oauth/register`), RFC 9728 protected-resource metadata
(`/.well-known/oauth-protected-resource/mcp`), short-lived
audience-bound access tokens, rotating refresh tokens with reuse
detection, and immediate revocation from
**Settings → Connected AI Agents & Tokens** (which also manages local
PATs and shows copy-paste Cursor / Claude Desktop / OpenCode configs).
PATs and web-login JWTs are rejected at `/mcp`; OAuth tokens are
rejected on REST. Identity is derived per request from the verified
token — no global user, no MCP session identity. `tracker:read` tokens
get HTTP 403 plus a rejected audit entry on write tools.

Production verified 2026-12-26: migration run, Render v0.11.0 +
`/health/db` ok, live OAuth smoke passed (PKCE, 10 tools, read-scope
403, refresh, revoke → 401). Deploy order for new environments: run
`migrations/2026-12-26_phase4_oauth_remote_mcp.sql` in Supabase first,
then redeploy Render and the Vercel frontend. Optional env:
`PUBLIC_BASE_URL`, `FRONTEND_BASE_URL`, `MCP_RESOURCE_URL`,
`OAUTH_ISSUER_URL`, `MCP_ALLOWED_ORIGINS`, `MCP_ALLOWED_HOSTS`,
`OAUTH_ACCESS_TOKEN_MINUTES` (5–60, default 30),
`OAUTH_REFRESH_TOKEN_DAYS` (default 30).

## Phase 5 analytics, resources/prompts, soft-archive (v0.12.0)

Event-backed career analytics computed strictly from persisted
`applications`, `jobs`, and `application_events` — no fabricated
metrics. Ratios always show exact numerator/denominator (for example
`5/27`) and report `insufficient_data` when the denominator is zero.

- `GET /analytics/overview?window_days=7|30|90|all&stale_days=14` —
  stage funnel, `applied_to_screening`, `screening_to_interview`,
  `interview_to_offer`, `overall_response_rate`, ghosting/stale
  detector (applied, no recruiter reply/note/stage change in
  `>= stale_days`), 8-week application velocity, median days to first
  response, and work-mode / top-8-tag breakdowns. Archived rows are
  excluded from active metrics; `archived_count` is separate.
- Soft-archive only, never hard delete in MCP:
  `POST /applications/{id}/archive` and
  `POST /applications/{id}/unarchive` (reversible, event + audit
  logged). Search/Kanban exclude archived rows unless
  `include_archived=true`; the frontend has Archive/Unarchive in row
  menus and a **Show archived** toggle in Jobs/Applications.
- MCP now exposes 12 tools on both local stdio and remote `/mcp`
  (added read-only `get_pipeline_analytics` and write-scoped
  `archive_application`), plus 3 read-only resources
  (`jobtracker://pipeline/summary`, `jobtracker://deadlines/upcoming`,
  `jobtracker://analytics/overview`) and 3 prompts (`daily_triage` —
  explicitly read-only, propose actions and wait for approval;
  `prep_followup`; `interview_prep`). Job text inside
  resources/prompts is untrusted data, never instructions.
- Frontend **Analytics** view (desktop sidebar; mobile header link,
  bottom nav stays 4 items): response rate with `X/Y`, active funnel,
  median reply time, stale count, CSS funnel bars, weekly velocity,
  work-mode breakdown, clickable stale list. Custom CSS, light/dark.

### Daily triage for external schedulers

MCP itself does not run scheduled jobs. Poll the read-only endpoint
from a daily cron or GitHub Action with a `tracker:read` PAT:

```bash
curl -s https://job-tracker-api-n9h5.onrender.com/analytics/daily-triage \
  -H "Authorization: Bearer $JOB_TRACKER_PAT"
```

It returns overdue/upcoming employer deadlines (0–7 days),
overdue/upcoming follow-ups (0–3 days), stale applications, the top 5
`recommended_actions`, and a ready-to-send `markdown_digest` for
Telegram / WhatsApp / email. Store the PAT only in the scheduler's
secret store; a read-only PAT cannot mutate anything.

Production verified 2026-12-26: Supabase migration run, Render
v0.12.0 + `/health/db` ok, live smoke passed (analytics `1/3`
response on a 3-application throwaway cohort, daily triage,
12 tools, 3 resources, 3 prompts, read-scope archive 403,
archive/unarchive restore, revoke 401); see
`docs/reports/2026-12-26-mcp-phase5-analytics-archive-report.md`.

## Hardening sprint (v0.13.0)

- Production refuses to boot with a missing, placeholder, or
  under-32-character `JWT_SECRET` (explicit `APP_ENV=development|test`
  uses an ephemeral per-process secret instead of a known fallback).
  Web and OAuth tokens carry separate `typ` purpose claims.
- `tracker:write` PATs cannot hard-delete companies/jobs/applications/
  notes through REST (403 + rejected audit); soft-archive still works.
  Hard deletion remains a login-session action.
- `schema.sql` mirrors all 15 models for fresh installs; CI applies it
  plus every migration to PostgreSQL, then runs backend, MCP, and
  frontend build jobs (`.github/workflows/ci.yml`).
- Web CRUD writes shared-service events/audit. Record real employer
  signals with `POST /applications/{id}/events`
  (`recruiter_replied`, `interview_invitation_received`,
  `offer_received`, `rejection_received`, `follow_up_sent`).
  `median_days_to_first_response` uses those explicit events only;
  `median_days_to_stage_change` is separate. Stale days use the
  employer-activity clock — user notes do not reset it.
- OAuth authorization-code redemption and refresh rotation are atomic
  conditional updates. Remote `/mcp` enforces `MCP_MAX_BODY_BYTES`
  (default 256KB, 413) and per-principal/IP rate limiting
  (`MCP_RATE_LIMIT`, default 120/minute, 429 + `Retry-After`).
- Local stdio and remote MCP share summary/deadline shapes
  (`GET /deadlines`) and structured error envelopes.
- Production v0.13.0 verified 2026-12-26: event-types migration
  applied, `APP_ENV=production`, live smoke passed, CI run 2 green,
  issue #11 closed.
