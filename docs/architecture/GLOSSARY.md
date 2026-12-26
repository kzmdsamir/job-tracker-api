# Glossary

Domain, MCP/OAuth and repo-specific terms as used in this codebase.
Definitions describe **this system's** usage, verified against source where
noted. See [SYSTEM_OVERVIEW.md](SYSTEM_OVERVIEW.md).

## Domain terms

- **Company** — an employer the user tracks (`companies` table,
  `app/models.py:57`). Per-user since `migrations/2026-12-24_companies_per_user.sql`:
  the same name/location can exist for different users.
- **Job** — a role at a company (`jobs`, `app/models.py:74`). Carries
  employer-side facts: title, location, `deadline` (employer deadline),
  `work_mode`, `tags`, `currency`, `description` (Phase 2 fields).
- **Application** — the user's pursuit of one job (`applications`,
  `app/models.py:132`): pipeline `stage`, `applied_date`, personal
  `follow_up_due_at` / `next_step`, and soft-archive fields
  `archived_at` / `archive_reason` (Phase 5).
- **Stage / pipeline** — application status, one of `saved`, `applied`,
  `screening`, `interview`, `offer`, `rejected`, `accepted`
  (`frontend/lib/api.ts:2-3`). The pipeline is the board/list view of
  applications by stage.
- **`job_deadline` vs `follow_up_due_at`** — deliberately separate:
  `jobs.deadline` is the employer's closing date; `applications.follow_up_due_at`
  is the user's own reminder. Analytics/triage treat them as different
  signals (`app/services/analytics_service.py:297` `get_daily_triage`).
- **Note** — free-text attached to an application (`notes`,
  `app/models.py:167`), distinct from the job's employer `description`.
- **Quick-add** — atomic creation of company (find-or-reuse) + job +
  application (+ optional note) in one transaction
  (`quick_add_application`, `app/services/tracker_service.py:515`;
  `POST /jobs/quick-add`, `app/routes.py:365`).
- **Possible duplicate** — a warning (not a hard block) returned by quick-add
  when a similar application already exists; legitimate reposts stay allowed.
- **Soft archive / unarchive** — hiding an application via `archived_at`
  instead of deleting it (`app/routes.py:564,579`); archived rows are
  excluded from the active pipeline/analytics by default. MCP exposes
  archive but **no hard delete** on either surface.
- **Stale application** — an active application with no recent event/activity
  beyond a threshold (`stale_days`, default 14 in
  `get_pipeline_analytics(window_days=30, stale_days=14)`); a heuristic for
  "possibly ghosted", not proof of employer rejection.
- **Daily triage** — `GET /analytics/daily-triage`: overdue/upcoming
  deadlines and follow-ups, stale applications, top recommended actions and
  a `markdown_digest`, computed in the user's timezone
  (`app/services/analytics_service.py:297`, `users.timezone`).
- **Application event** — business-history row (`application_events`,
  `app/models.py:226`): stage moves, creation, archive, etc. Analytics
  funnel/conversion are derived from events, not just current stage.
- **Audit log** — system-accountability row (`audit_logs`,
  `app/models.py:243`): who/what acted (user, PAT, OAuth client), action,
  outcome — including rejected writes. Separate from application events.
- **Legacy extras / `job_tracker_extras_v1`** — pre-Phase-2 browser
  `localStorage` blob holding job extras; one-time synced to the server by
  `frontend/lib/extrasSync.ts`, then flagged synced
  (`frontend/app/page.tsx:80,188`).

## Auth terms

- **JWT (JSON Web Token)** — the web session token issued at
  register/login (`app/routes.py:107,137`), signed with `JWT_SECRET`
  (PyJWT), stored by the frontend in `localStorage`
  (`job_tracker_token`). Default lifetime 7 days
  (`ACCESS_TOKEN_EXPIRE_MINUTES=10080`, `app/security.py:26`).
- **PAT (Personal Access Token)** — long-lived scoped token for the local
  stdio MCP client, `jt_pat_`-prefixed, stored only as a hash in
  `api_tokens` (`app/models.py:184`), revocable via `DELETE /auth/tokens/{id}`
  (`app/routes.py:242`). Supplied to `mcp_server` via the `JOB_TRACKER_PAT`
  environment variable — never committed.
- **Scope** — permission string on a token. Two exist: `tracker:read`
  (read pipeline) and `tracker:write` (add/edit applications/notes)
  (`app/config.py:13-17`). Write endpoints/tools reject read-only tokens
  with `403`.
- **OAuth 2.1 Authorization Code + PKCE** — the remote-MCP login flow:
  the AI client redirects the user to consent, receives a one-time code,
  and exchanges it with a PKCE `code_verifier` whose `S256` hash was sent
  up front (`app/oauth.py:223,417`). `plain`/missing PKCE is not accepted.
- **Authorization Server (AS)** — issues OAuth tokens; here, this same
  FastAPI app (`/oauth/*`, `/.well-known/oauth-authorization-server`,
  `app/oauth.py:44,119`).
- **Resource Server (RS)** — validates access tokens and serves the
  protected resource; here, the `/mcp` endpoint (`app/mcp_remote.py`).
  Same deployment, logically separate roles.
- **OAuth Client** — the AI host application registered via
  `POST /oauth/register` (`app/oauth.py:142`); stored in `oauth_clients`.
- **Access token / refresh token** — short-lived OAuth bearer token
  (default 30 min, clamped 5–60) and rotating long-lived token (default
  30 days, clamped 1–90) used to mint new access tokens
  (`app/config.py:85-98`; `oauth_access_tokens` / `oauth_refresh_tokens`).
- **Audience / resource (`aud`, RFC 8707)** — the canonical MCP resource
  URL a token is minted for (`MCP_RESOURCE_URL`, default
  `<PUBLIC_BASE_URL>/mcp`); tokens for another audience are rejected
  (`app/mcp_remote.py:58-75`).
- **RFC 9728 Protected Resource Metadata** — discovery document at
  `/.well-known/oauth-protected-resource/mcp` telling clients where to
  authorize (`app/oauth.py:113-114`, `app/config.py:44-46`).
- **Consent** — explicit user approval screen (frontend) before a client
  gets scopes; backed by `oauth_authorization_requests` and approve/deny
  endpoints (`app/oauth.py:292,314,353`).
- **Token passthrough (forbidden here)** — forwarding a client's token to a
  downstream API as-is. Remote MCP requires real OAuth tokens; PATs are
  **not** accepted as a substitute on `/mcp`.
- **IDOR (Insecure Direct Object Reference)** — accessing another user's
  row by guessing its ID; mitigated by per-user ownership checks
  (`own_job`/`own_application`, `app/services/tracker_service.py:150,160`).
- **RLS (Row-Level Security)** — Postgres policy layer. Only `api_tokens`
  enables it in migrations, with no policies in repo; production posture
  elsewhere is `UNKNOWN / NEEDS VERIFICATION`.

## MCP terms

- **MCP (Model Context Protocol)** — protocol letting AI hosts call tools,
  read resources and use prompts exposed by a server. This repo uses the
  official Python SDK `mcp==2.4.1`, `MCPServer` API
  (`from mcp.server import MCPServer`).
- **stdio transport** — local MCP over standard input/output; the AI host
  spawns `mcp_server/server.py` as a subprocess (`server.py:252`). Auth is
  the env PAT; the server calls REST and never touches the DB directly.
- **Streamable HTTP transport** — remote MCP over HTTP at `/mcp`
  (`app/mcp_remote.py:366-369`), session-based, OAuth-authenticated.
- **Tool** — a callable function the AI can invoke (12 here, e.g.
  `search_applications`, `quick_add_application`, `archive_application`).
- **Resource** — read-only data addressed by URI (3 here:
  `jobtracker://pipeline/summary`, `jobtracker://deadlines/upcoming`,
  `jobtracker://analytics/overview`).
- **Prompt** — a reusable prompt template the host can offer (3 here:
  `daily_triage`, `prep_followup`, `interview_prep`;
  `app/services/prompt_templates.py`).
- **Principal** — the authenticated identity resolved **per request**
  (user + scopes + token/client ids) in remote MCP
  (`app/mcp_remote.py:97-134`); there is no global session user.
- **Prompt injection** — untrusted text (job descriptions, notes) trying to
  act as instructions to the AI. Server instructions state job/application
  text is data, not instructions (`app/mcp_remote.py:152-153`).

## Repo / engineering terms

- **Idempotency key** — client-supplied key making a retried write safe:
  same key + same payload returns the stored response; same key + different
  payload returns `409 Conflict` (`idempotency_keys`, `app/models.py:211`).
- **Service layer** — `app/services/` business logic shared by REST and
  remote MCP so behaviour cannot drift between surfaces.
- **Verification taxonomy** — the six status labels (`VERIFIED IMPLEMENTED`,
  `PARTIALLY IMPLEMENTED`, `NOT IMPLEMENTED`, `CONFIGURED BUT UNVERIFIED`,
  `PRODUCTION VERIFIED`, `UNKNOWN / NEEDS VERIFICATION`) defined in
  [SYSTEM_OVERVIEW.md](SYSTEM_OVERVIEW.md).
- **Phase 1–5** — the project's build stages: PAT + stdio MCP → persisted
  extras → safe writes/idempotency/audit → remote MCP + OAuth → analytics/
  archive/triage. Status table in [SYSTEM_OVERVIEW.md](SYSTEM_OVERVIEW.md).
