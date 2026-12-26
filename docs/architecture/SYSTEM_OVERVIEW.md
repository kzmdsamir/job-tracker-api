# System Overview — Job Tracker / Career Intelligence OS

> Evidence-driven snapshot from source code, manifests, migrations and tests
> inspected 2026-12-26. Version in code: **0.12.0** (`app/main.py:22`,
> `frontend/package.json:3`). No secrets or PII are reproduced; environment
> variables are named only (see [DEPLOYMENT_INFRASTRUCTURE.md](DEPLOYMENT_INFRASTRUCTURE.md)).
> Terms are defined in [GLOSSARY.md](GLOSSARY.md).

## Verification taxonomy

Used verbatim throughout this package:

- `VERIFIED IMPLEMENTED` — direct executable evidence in source/migrations/tests.
- `PARTIALLY IMPLEMENTED` — some logic exists; required behaviour/guards missing.
- `NOT IMPLEMENTED` — no implementation evidence in the repository.
- `CONFIGURED BUT UNVERIFIED` — config/wiring exists; runtime not verified here.
- `PRODUCTION VERIFIED` — direct live evidence cited; never assumed.
- `UNKNOWN / NEEDS VERIFICATION` — repo lacks sufficient evidence (live DB, RLS,
  hosted env values).

## Product purpose

A per-user job-application tracker: companies, jobs, applications across a
7-stage pipeline (`saved, applied, screening, interview, offer, rejected,
accepted` — `frontend/lib/api.ts:2-3`), notes, deadlines/follow-ups, analytics
and daily triage. The same data is exposed three ways: a web UI, a REST API,
and MCP tools for AI hosts (local stdio and remote Streamable HTTP).

## Actors

| Actor | Path | Auth |
|---|---|---|
| Human user (browser) | Next.js frontend → REST | JWT (`localStorage` key `job_tracker_token`, `frontend/app/page.tsx:78,209`) |
| Local AI host | `mcp_server/` (stdio) → REST over `httpx` | Scoped PAT from environment (`mcp_server/client.py:132-133`) |
| Remote AI host | Streamable HTTP `/mcp` | OAuth 2.1 access token (`app/mcp_remote.py:58-75,147-162`) |
| Operator | Render / Vercel / Supabase dashboards | `UNKNOWN / NEEDS VERIFICATION` (no infra-as-code in repo) |

## System context

Diagram: [diagrams/01-system-context.mmd](diagrams/01-system-context.mmd).

- **Frontend** — Next.js single-page shell (`frontend/app/page.tsx`, 1077 lines)
  with views: pipeline, jobs, companies, applications, analytics, settings
  (`frontend/app/page.tsx:637,765,877,933,1024,1031`); components in
  `frontend/components/` (`AnalyticsView`, `SettingsView`, `AddJobDrawer`,
  `JobCard`, `KanbanColumn`, `KpiStrip`, `PipelineToolbar`, `ui`).
- **Backend** — FastAPI app (`app/main.py:55`), routers for auth, companies,
  jobs, applications, notes, stats, analytics (`app/routes.py:57-63`), OAuth +
  well-known metadata (`app/oauth.py:44-45`), remote MCP mounted last at `/`
  serving only `/mcp` (`app/main.py:140`, `app/mcp_remote.py:366-369`).
- **Database** — PostgreSQL via SQLAlchemy 2.0 + psycopg 3 (`app/database.py`,
  `requirements.txt`); 15 tables modelled in `app/models.py:31-370`
  (users, companies, jobs, applications, notes, api_tokens, idempotency_keys,
  application_events, audit_logs, and six `oauth_*` tables).
- **Local MCP** — Python MCP SDK `MCPServer`, stdio transport, no direct DB
  access (`mcp_server/server.py:19,23,252`); calls REST via `httpx`
  (`mcp_server/client.py`).
- **Shared service layer** — `app/services/tracker_service.py` (821 lines) and
  `app/services/analytics_service.py` (391 lines) back REST and remote MCP;
  local MCP reaches the same logic through REST.

## High-level layered architecture

Diagram: [diagrams/02-high-level-architecture.mmd](diagrams/02-high-level-architecture.mmd).

Presentation (Next.js) → API/auth (FastAPI routers, `app/deps.py`,
`app/security.py`, origin guard + rate limit + CORS middleware in
`app/main.py:68-102`) → Service (`app/services/`) → Data access (SQLAlchemy
models/session, `app/models.py`, `app/database.py`) → PostgreSQL. MCP is a
parallel presentation layer: local stdio via REST, remote HTTP directly onto
the service layer (`app/mcp_remote.py:29`).

Request paths traced in code:

- **Web:** component state → `frontend/lib/api.ts` (`API_URL` from
  `NEXT_PUBLIC_API_URL`, line 1) → Bearer JWT → middleware → router
  (`app/routes.py`) → Pydantic schemas (`app/schemas.py`) → service/ORM →
  PostgreSQL → JSON → UI state.
- **Local MCP:** AI host → stdio → `mcp_server/server.py` tool handler →
  `mcp_server/client.py` (`httpx`, env PAT) → REST route → scope check →
  service → DB.
- **Remote MCP:** AI host → `POST /mcp` → origin guard (`app/main.py:69-88`) →
  OAuth bearer verification incl. audience/resource (`app/mcp_remote.py:58-75`)
  → tool handler re-verifies principal per request (`app/mcp_remote.py:97-134`)
  → shared service → DB. No global mutable user state was found in this path.

## Phase 1–5 evolution (verified against code, not roadmap)

| Phase | Claim | Evidence | Status |
|---|---|---|---|
| 1 | Hashed revocable PATs, JWT-only token mgmt, dual Bearer auth, 5 read MCP tools (stdio) | `app/models.py:184-210` (`api_tokens`), `app/routes.py:209,230,242`, `mcp_server/server.py:30-92` | `VERIFIED IMPLEMENTED` |
| 2 | Persisted extras: `users.timezone`, job `work_mode/tags/currency/description`, application `follow_up_due_at/next_step`, legacy localStorage sync | `migrations/2026-12-26_phase2_job_extras.sql`, `frontend/lib/extrasSync.ts`, `frontend/app/page.tsx:80,188` | `VERIFIED IMPLEMENTED` |
| 3 | Idempotency keys, application events, audit logs, atomic quick-add, 5 write MCP tools, no MCP delete | `migrations/2026-12-26_phase3_writes_events_audit.sql`, `app/services/tracker_service.py:515` (`quick_add_application`), `mcp_server/server.py:93-160` | `VERIFIED IMPLEMENTED` |
| 4 | Remote Streamable HTTP `/mcp`, OAuth 2.1 + PKCE, RFC 9728 metadata, shared service layer, stdio kept | `app/mcp_remote.py`, `app/oauth.py:113-119,223,417`, `migrations/2026-12-26_phase4_oauth_remote_mcp.sql` | `VERIFIED IMPLEMENTED` (see resource caveat below) |
| 5 | Analytics + daily triage, soft archive, 3 MCP resources, 3 MCP prompts, Analytics UI | `app/services/analytics_service.py:130,297`, `app/routes.py:564,579,686,700`, `mcp_server/server.py:161-251`, `frontend/components/AnalyticsView.tsx` | `VERIFIED IMPLEMENTED` (remote-resource caveat below) |

Tool inventory (both MCP surfaces): 12 tools — `get_tracker_identity`,
`get_pipeline_summary`, `search_applications`, `get_application_details`,
`get_upcoming_deadlines`, `quick_add_application`, `move_application_stage`,
`update_job_details`, `set_follow_up`, `add_application_note`,
`get_pipeline_analytics`, `archive_application`
(`mcp_server/server.py:30-160`, `app/mcp_remote.py:166-317`). No hard-delete
MCP tool exists on either surface. Resources:
`jobtracker://pipeline/summary`, `jobtracker://deadlines/upcoming`,
`jobtracker://analytics/overview`; prompts: `daily_triage`, `prep_followup`,
`interview_prep` (`app/services/prompt_templates.py:19,43,57`).

### Known discrepancies / caveats found during inspection

1. **Remote MCP resources are a workaround, not native handlers.** The SDK
   cannot inject request `Context` into static resource handlers, so the
   registered handlers raise `401` (`app/mcp_remote.py:318-340`) and an ASGI
   guard intercepts `resources/read` JSON-RPC to serve them after OAuth
   verification (`app/mcp_remote.py:392-510`). Status:
   `PARTIALLY IMPLEMENTED` at the SDK layer; behaviour is test-covered
   (`tests/test_phase4.py`, `tests/test_phase5.py`).
2. **No CI/CD or hosting IaC in repo.** No `.github/workflows/`, no
   `render.yaml`, no `vercel.json` were found. Deploys are therefore
   `CONFIGURED BUT UNVERIFIED` from the repo alone; see
   [DEPLOYMENT_INFRASTRUCTURE.md](DEPLOYMENT_INFRASTRUCTURE.md).
3. **Production status is claimed, not re-verified here.** Git history and
   `docs/reports/` claim v0.11.0/v0.12.0 live smoke checks (commits
   `c5b7791`, `61cb1a9`). This audit did not call production, so live state is
   `UNKNOWN / NEEDS VERIFICATION`, not `PRODUCTION VERIFIED`.
4. **RLS:** only `api_tokens` enables row-level security in migrations
   (`migrations/2026-12-25_api_tokens.sql:18`); no RLS policies were found.
   Production RLS posture on other tables: `UNKNOWN / NEEDS VERIFICATION`.
   App-level per-user scoping is the evidenced isolation mechanism
   (e.g. `own_job`/`own_application`, `app/services/tracker_service.py:150,160`).

## Tech stack & exact version inventory

From `requirements.txt`, `mcp_server/requirements.txt`, `frontend/package.json`
(pinned unless shown as a range):

| Layer | Component | Version |
|---|---|---|
| Backend | Python (Docker base `python:3.12-slim`, `Dockerfile:2`) | 3.12 |
| Backend | FastAPI / Uvicorn[standard] | 0.168.5 / 0.58.0 |
| Backend | Pydantic | 2.14.4 |
| Backend | SQLAlchemy / psycopg[binary] | 2.0.36 / 3.2.3 |
| Backend | PyJWT / python-multipart / python-dotenv | 2.10.1 / 0.0.20 / 1.0.1 |
| Backend + MCP | `mcp` (official Python SDK, `MCPServer` API) | 2.4.1 |
| MCP client | httpx | 0.29.0 |
| Tests | pytest | 8.3.4 |
| Frontend | Next.js / React / React DOM | 15.5.9 / 19.1.0 / 19.1.0 |
| Frontend | TypeScript / @types/node / @types/react | ^5 / ^22 / ^19 |
| Local DB | PostgreSQL (`docker-compose.yml`) | 16-alpine |
| Frontend config | `next.config.ts` empty config; `tsconfig.json` strict, `noEmit`, bundler resolution | — |

No Tailwind or component library is in `frontend/package.json`; styling is
custom CSS (`frontend/app/globals.css`) with light/dark theme via
`document.documentElement.dataset.theme` (`frontend/app/page.tsx:67,150-153`).

## Cross-references

- Deployment/hosting/env names: [DEPLOYMENT_INFRASTRUCTURE.md](DEPLOYMENT_INFRASTRUCTURE.md)
- Tests actually run for this audit: [TESTING_AND_QUALITY.md](TESTING_AND_QUALITY.md)
- Diagrams: [01-system-context.mmd](diagrams/01-system-context.mmd),
  [02-high-level-architecture.mmd](diagrams/02-high-level-architecture.mmd),
  [12-deployment-infrastructure.mmd](diagrams/12-deployment-infrastructure.mmd)
