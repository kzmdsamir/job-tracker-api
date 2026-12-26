# API Reference

Complete REST catalog traced from route decorators in `app/main.py`,
`app/routes.py`, and `app/oauth.py`, plus the `/mcp` mount. Request/response
models are in `app/schemas.py` unless noted "untyped dict" (handler returns
a plain dict with no `response_model`, so the shape is whatever the service
returns). No example payloads with real data are shown — field names and
types only.

Related: [BACKEND_ARCHITECTURE.md](BACKEND_ARCHITECTURE.md) ·
[DATABASE_ARCHITECTURE.md](DATABASE_ARCHITECTURE.md) ·
[DATABASE_ERD.md](DATABASE_ERD.md)

## Verification taxonomy (verbatim)

- `VERIFIED IMPLEMENTED` — Direct executable evidence in source code, migrations, and/or tests.
- `PARTIALLY IMPLEMENTED` — Some logic exists, but required behavior/edge cases/guards are missing.
- `NOT IMPLEMENTED` — No implementation evidence found in the repository.
- `CONFIGURED BUT UNVERIFIED` — Config/wiring exists, but runtime behavior is not verified.
- `PRODUCTION VERIFIED` — Direct deployment/live smoke evidence present (cite exact source; never assume).
- `UNKNOWN / NEEDS VERIFICATION` — Repository lacks sufficient evidence (e.g., live DB state, RLS, secrets on Render/Vercel/Supabase).

Every endpoint below is `VERIFIED IMPLEMENTED` in code (decorator +
handler traced). Live behaviour of any deployment is
`UNKNOWN / NEEDS VERIFICATION` — this audit contacted no live system.

## Conventions

### Authentication column meanings

| Label | Meaning |
|---|---|
| Public | No bearer token required |
| JWT or PAT (read) | Web JWT, or PAT containing `tracker:read` |
| JWT or PAT (write) | Web JWT, or PAT containing `tracker:write` |
| JWT only | Web JWT; PATs get 403 even with `tracker:write` |
| OAuth client | OAuth client credentials / code / refresh token as described; no user session |
| OAuth bearer | MCP OAuth access token (audience-bound); PATs and web JWTs rejected |

Mechanics: PAT scope is enforced by HTTP method in the auth dependency —
GET/HEAD/OPTIONS require `tracker:read`, all other methods require
`tracker:write` (`app/deps.py:108-114`). A write-only PAT therefore cannot
read, and a read-only PAT cannot mutate anything, including DELETE.
PATs are additionally blocked from `/auth/tokens`, `/oauth/clients`, and
`/oauth/authorize-requests` paths (`app/deps.py:105-107`). OAuth access
tokens are rejected on REST (audience/token-use claims checked in
`app/security.py:69-78`); PATs and web JWTs are rejected at `/mcp`
(`app/oauth.py:593-605`). Missing/invalid/expired/revoked credentials →
401 with `WWW-Authenticate: Bearer` (`app/deps.py:40-45`); missing scope →
403 (`app/deps.py:113-114`); PAT rate limit (default 120/min/token,
in-memory) → 429 with `Retry-After` (`app/deps.py:48-59`).

### Pagination

List endpoints return `Page[T]` = `{items, total, skip, limit}`
(`app/schemas.py:340-344`). `skip` defaults 0 (≥0); `limit` defaults 20
(1–100), except application events (default 10, 1–50). Ordering is
newest-first (`id DESC`) unless a `sort` parameter says otherwise.

### Errors

| Status | When |
|---|---|
| 400 | OAuth protocol errors (`{error, error_description}`, `app/oauth.py:94-99`); quick-add by an agent actor without `Idempotency-Key` (`app/services/tracker_service.py:526-527`) |
| 401 | Missing/invalid/expired/revoked token; bad login credentials (`app/routes.py:126-134`); invalid OAuth client (`app/oauth.py:431-432`) |
| 403 | Missing scope; PAT attempting token/client management; disallowed `Origin` on guarded paths (`app/main.py:82-87`) |
| 404 | Resource not found **or owned by another user** (existence is not leaked) |
| 409 | Duplicate email on register; duplicate company name+location; application already exists for job; idempotency key reused with different payload |
| 410 | Expired OAuth consent request (`app/oauth.py:287-288`) |
| 422 | Pydantic validation failure (framework default); invalid `window_days` (`app/routes.py:677-683`); invalid stage/work-mode in service layer |
| 429 | Auth-endpoint or PAT rate limit |
| 503 | Database not configured (`app/database.py:125-128`) |

Error body is FastAPI's `{"detail": …}` except OAuth endpoints, which use
`{"error": …, "error_description": …}` with `Cache-Control: no-store`.

### Shared models (`app/schemas.py`)

- `WorkMode`: `remote | hybrid | onsite` (`:10-13`).
  `ApplicationStatus`: `saved | applied | screening | interview | offer |
  rejected | accepted` (`:16-23`). No transition restrictions — any stage
  can move to any stage.
- Tags are normalized server-side: trimmed, lowercased, deduped, ≤20 tags,
  ≤64 chars each (`:35-49`). Currency is uppercased and must be 3 letters
  (`:52-60`); if a salary is present without currency, currency defaults
  to `BDT` (`:219-222`). Salary bounds must be ≥0 and `salary_max >=
  salary_min` (`:211-218`).
- Timezone fields must be valid IANA names (`:26-32`); default
  `Asia/Dhaka` (`:81`).

## Health and root (`app/main.py`)

| Method & path | Auth | Response | Source |
|---|---|---|---|
| `GET /health` | Public | `{status:"ok", service, version}` — static, does not check DB | `app/main.py:116-117` |
| `GET /health/db` | Public | 200 always; `{status:"ok"\|"degraded", database, detail?}` where detail is a safe error category, never a DSN/message | `app/main.py:121-123`, `app/database.py:136-146` |
| `GET /` | Public | Service index: version, docs/health/mcp/well-known paths | `app/main.py:127-137` |

FastAPI also serves `/docs`, `/redoc`, `/openapi.json` by default (not
disabled in `app/main.py:55-65`).

## Auth and PAT management (`/auth`, `app/routes.py:57`)

| Method & path | Auth | Request → Response | Status / side effects | Source |
|---|---|---|---|---|
| `POST /auth/register` | Public (rate-limited) | `RegisterIn{email, password(8–128), full_name?, timezone?}` → `TokenOut{access_token, token_type:"bearer", user:UserOut}` | 201; creates user, returns 7-day JWT. 409 if email registered. Race on unique email can 500 (check-then-insert) | `app/routes.py:108-123`, `app/schemas.py:77-84` |
| `POST /auth/login` | Public (rate-limited) | `LoginIn{email, password}` → `TokenOut` | 200; 401 on bad credentials (same message for unknown email) | `app/routes.py:138-143` |
| `POST /auth/token` | Public (rate-limited) | OAuth2 password form (`username`=email, `password`) → `TokenOut` | 200; exists so Swagger UI Authorize works | `app/routes.py:147-155` |
| `GET /auth/me` | JWT or PAT (read) | → `UserOut{id, email, full_name, timezone, created_at, auth_type, scopes}` | `auth_type` is `jwt` or `pat`; scopes reflect the credential | `app/routes.py:159-169` |
| `PATCH /auth/me` | JWT only | `UserPatch{full_name?, timezone?}` → `UserOut` | Partial update; `timezone:null` is ignored rather than clearing | `app/routes.py:173-193` |
| `POST /auth/tokens` | JWT only | `ApiTokenCreate{label, scopes⊆{tracker:read,tracker:write} (default [read]), expires_at? (must be future)}` → `ApiTokenCreated` = `ApiTokenOut` + raw `token` | 201; **raw PAT returned exactly once**; only SHA-256 hash + 12-char prefix stored | `app/routes.py:210-227`, `app/schemas.py:116-162` |
| `GET /auth/tokens` | JWT only | → `list[ApiTokenOut{id, label, token_prefix, scopes, created_at, expires_at, revoked_at, last_used_at}]` | Newest first; includes revoked tokens; never returns hashes/raw tokens | `app/routes.py:231-239` |
| `DELETE /auth/tokens/{token_id}` | JWT only | → empty | 204; soft-revoke (sets `revoked_at`), idempotent; 404 if not owned | `app/routes.py:243-257` |

No logout, password-change, or password-reset endpoint exists —
`NOT IMPLEMENTED`. JWTs cannot be revoked before expiry.

## Companies (`/companies`, `app/routes.py:58`)

All endpoints are owner-scoped; another user's company returns 404.

| Method & path | Auth | Request → Response | Notes | Source |
|---|---|---|---|---|
| `POST /companies` | JWT or PAT (write) | `CompanyIn{name, website?, location?}` → `CompanyOut{id, user_id, name, website, location, created_at}` | 201; 409 on duplicate `(user, name, location)`. No audit/event | `app/routes.py:262-275` |
| `GET /companies` | JWT or PAT (read) | Query `q?` (name/location substring, case-insensitive), `skip`, `limit` → `Page[CompanyOut]` | | `app/routes.py:279-296` |
| `GET /companies/{company_id}` | JWT or PAT (read) | → `CompanyOut` | | `app/routes.py:304-309` |
| `PATCH /companies/{company_id}` | JWT or PAT (write) | `CompanyPatch{name?, website?, location?}` → `CompanyOut` | Partial; 409 on uniqueness clash. No audit/event | `app/routes.py:313-328` |
| `DELETE /companies/{company_id}` | JWT or PAT (write) | → empty | 204; hard delete; jobs keep existing with `company_id` set NULL (FK `ON DELETE SET NULL`). No audit | `app/routes.py:332-338` |

## Jobs (`/jobs`, `app/routes.py:59`)

`JobIn`/`JobPatch` fields: `title, company_id?, location?, salary_min?,
salary_max?, source_url?, deadline? (date), work_mode?, tags[],
currency?, description? (≤10000 chars)` (`app/schemas.py:194-245`).
`JobOut` adds `id, user_id, created_at, company:CompanyOut|null`
(`app/schemas.py:248-265`). `deadline` is the **employer** deadline.

| Method & path | Auth | Request → Response | Notes | Source |
|---|---|---|---|---|
| `POST /jobs` | JWT or PAT (write) | `JobIn` → `JobOut` | 201; `company_id` ownership validated (404 if foreign). No application is created, no audit/event | `app/routes.py:347-361` |
| `POST /jobs/quick-add` | JWT or PAT (write) | `QuickAddIn` + optional `Idempotency-Key` header (≤255 chars) → `QuickAddOut` | See below | `app/routes.py:366-376` |
| `GET /jobs` | JWT or PAT (read) | Query `q?` (title/location/company), `company_id?`, `status?`, `deadline_from?`, `deadline_to?`, `work_mode?`, `tag?`, `sort?=deadline\|newest`, `include_archived=false`, `skip`, `limit` → `Page[JobOut]` | Jobs whose application is archived are excluded unless `include_archived`; jobs with no application are always included | `app/routes.py:379-436` |
| `GET /jobs/{job_id}` | JWT or PAT (read) | → `JobOut` | | `app/routes.py:440-445` |
| `PATCH /jobs/{job_id}` | JWT or PAT (write) | `JobPatch` → `JobOut` | Via shared service; writes audit row; `tags:null` clears to `[]`; salary order re-checked after merge (422) | `app/routes.py:449-456`, `app/services/tracker_service.py:738-763` |
| `DELETE /jobs/{job_id}` | JWT or PAT (write) | → empty | 204; hard delete cascades to application, notes, events. No audit | `app/routes.py:460-466` |

### `POST /jobs/quick-add` detail

`QuickAddIn{role_title, company_name, stage=saved, location?, work_mode?,
tags[], salary_min?, salary_max?, currency?, job_url?, job_deadline?,
applied_date?, next_step?, follow_up_due_at?, description?, initial_note?}`
(`app/schemas.py:364-407`) →
`QuickAddOut{company_id, company_name, job_id, application_id, note_id?,
stage, applied_date?, possible_duplicates[], idempotent_replay}`
(`app/schemas.py:410-429`).

- One DB transaction: company find-or-create (normalized name match),
  job, application, optional note, `created` event, audit row,
  idempotency record (`app/services/tracker_service.py:515-662`).
- `Idempotency-Key` is **required** when the actor is a PAT (400 without
  it) and optional for web JWT (`app/services/tracker_service.py:526-527`).
  Replay with identical payload returns the stored body with
  `idempotent_replay:true` and the stored status (201); same key with a
  different payload → 409.
- Possible duplicates (same URL, or same company + similar title) are
  returned as warnings and never block creation.
- `applied_date` defaults to today in the user's timezone when stage is
  applied-or-later and no date is given
  (`app/services/tracker_service.py:609-613`).

## Applications (`/applications`, `app/routes.py:60`)

`ApplicationOut{id, job_id, status, applied_at, follow_up_due_at,
next_step, archived_at, archive_reason, created_at, updated_at,
job:JobOut|null}` (`app/schemas.py:295-308`). Ownership is via the job.
`follow_up_due_at` is the **personal** follow-up date, distinct from the
employer's `jobs.deadline`.

| Method & path | Auth | Request → Response | Notes | Source |
|---|---|---|---|---|
| `POST /applications` | JWT or PAT (write) | `ApplicationIn{job_id, status=applied, applied_at?, follow_up_due_at?, next_step?}` → `ApplicationOut` | 201; job ownership validated; 409 if the job already has an application (unique `job_id`); `applied_at` defaults to user-local today when status=applied. **No `created` event/audit** | `app/routes.py:475-497` |
| `GET /applications` | JWT or PAT (read) | Query `q?` (title/company), `company?`, `status?`, `work_mode?`, `tag?`, `follow_up_from?`, `follow_up_to?`, `sort?=follow_up\|deadline\|newest`, `include_archived=false`, `skip`, `limit` → `Page[ApplicationOut]` | Archived excluded by default; shared service query | `app/routes.py:501-523`, `app/services/tracker_service.py:303-355` |
| `GET /applications/{application_id}` | JWT or PAT (read) | → `ApplicationOut` (job+company embedded) | | `app/routes.py:527-532` |
| `GET /applications/{application_id}/events` | JWT or PAT (read) | `skip`, `limit` (default 10, ≤50) → `Page[ApplicationEventOut{id, application_id, event_type, from_stage, to_stage, summary, occurred_at}]` | Newest first | `app/routes.py:536-550` |
| `PATCH /applications/{application_id}` | JWT or PAT (write) | `ApplicationPatch{status?, applied_at?, follow_up_due_at?, next_step?, reason?}` → `ApplicationOut` | Via shared service: stage change writes `stage_changed` event (reason appended to summary), follow-up change writes `follow_up_set`; always writes audit. Entering `applied` backfills `applied_at` if empty | `app/routes.py:554-561`, `app/services/tracker_service.py:665-725` |
| `POST /applications/{application_id}/archive` | JWT or PAT (write) | Optional body `ArchiveIn{reason?}` → `ApplicationOut` | Soft-archive; idempotent (re-archive is a no-op returning current state, original reason kept); event + audit on first archive | `app/routes.py:565-576`, `app/services/tracker_service.py:786-803` |
| `POST /applications/{application_id}/unarchive` | JWT or PAT (write) | → `ApplicationOut` | Clears `archived_at`/`archive_reason`; idempotent; event + audit on change | `app/routes.py:580-588`, `app/services/tracker_service.py:807-821` |
| `DELETE /applications/{application_id}` | JWT or PAT (write) | → empty | 204; hard delete cascades notes + events. No audit | `app/routes.py:592-598` |
| `POST /applications/{application_id}/notes` | JWT or PAT (write) | `NoteIn{body}` → `NoteOut{id, application_id, body, created_at}` | 201; via shared service; `note_added` event + audit; body trimmed, blank → 422 | `app/routes.py:605-612`, `app/services/tracker_service.py:767-782` |
| `GET /applications/{application_id}/notes` | JWT or PAT (read) | `skip`, `limit` → `Page[NoteOut]` | Newest first | `app/routes.py:616-629` |

## Notes (`/notes`, `app/routes.py:61`)

| Method & path | Auth | Request → Response | Notes | Source |
|---|---|---|---|---|
| `PATCH /notes/{note_id}` | JWT or PAT (write) | `NotePatch{body}` → `NoteOut` | Owner-scoped via application→job join. No event/audit | `app/routes.py:645-655` |
| `DELETE /notes/{note_id}` | JWT or PAT (write) | → empty | 204; hard delete. No audit | `app/routes.py:659-665` |

## Stats and analytics

| Method & path | Auth | Request → Response | Notes | Source |
|---|---|---|---|---|
| `GET /stats` | JWT or PAT (read) | → `StatsOut{total_jobs, total_companies, total_applications, by_status, upcoming_deadlines_7d, overdue_deadlines, employer_deadlines_due_soon, employer_deadlines_overdue, follow_ups_due_soon, follow_ups_overdue, timezone, active_applications, closed_applications, archived_count}` | Counts are owner-scoped, archived excluded from stage counts, deadline/follow-up windows computed in user timezone. Service also returns `by_stage` and `total_applications_including_archived`, which `StatsOut` filters out | `app/routes.py:670-673`, `app/schemas.py:347-361`, `app/services/tracker_service.py:230-300` |
| `GET /analytics/overview` | JWT or PAT (read) | Query `window_days=30\|90\|all` (default 30), `stale_days=14` (1–365) → untyped dict | Funnel (current stage), conversions + response rate with numerator/denominator, stale list + total, 8-week velocity, median days to first response + sample size, work-mode/tag breakdowns, `methodology`, `untrusted_text_fields`. Invalid `window_days` → 422 | `app/routes.py:687-697`, `app/services/analytics_service.py:130-288` |
| `GET /analytics/daily-triage` | JWT or PAT (read) | Query `stale_days=14` (1–365) → untyped dict | Overdue/upcoming (0–7d) employer deadlines, overdue/upcoming (0–3d) follow-ups, stale applications, top-5 `recommended_actions`, `markdown_digest`. Read-only; designed for external schedulers with a read PAT | `app/routes.py:701-707`, `app/services/analytics_service.py:297-391` |

## OAuth 2.1 and discovery (`app/oauth.py`)

Authorization server and MCP resource server are the same process.
Scopes: `tracker:read`, `tracker:write` (`app/config.py:13`).

| Method & path | Auth | Request → Response | Notes | Source |
|---|---|---|---|---|
| `GET /.well-known/oauth-protected-resource` and `GET /.well-known/oauth-protected-resource/mcp` | Public | → `{resource, authorization_servers[], scopes_supported, bearer_methods_supported:["header"], resource_name}` | RFC 9728 metadata; one handler, two paths | `app/oauth.py:103-116` |
| `GET /.well-known/oauth-authorization-server` | Public | → issuer, authorization/token/registration/revocation endpoints, `response_types_supported:["code"]`, grant types, `code_challenge_methods_supported:["S256"]`, token/revocation auth methods | | `app/oauth.py:120-138` |
| `POST /oauth/register` | Public (rate-limited) | JSON `{redirect_uris[1..10], grant_types?, response_types?, token_endpoint_auth_method?, scope?, client_name?}` → 201 `{client_id, client_name, redirect_uris, grant_types, response_types, scope, token_endpoint_auth_method, client_secret?}` | Dynamic registration, unauthenticated. Redirect URIs must be HTTPS or loopback HTTP, no fragment (`app/oauth.py:78-85`). Secret returned once, hash stored. Errors: `invalid_client_metadata` / `invalid_redirect_uri` / `invalid_scope` (400) | `app/oauth.py:143-193` |
| `GET /oauth/authorize` | Public (browser redirect) | Query `response_type=code, client_id, redirect_uri, scope?, state?, code_challenge, code_challenge_method=S256, resource?` → 302 to frontend consent page with `request_id`, or 302 back to the registered redirect URI with `error` (+`state`) | Unknown client / unregistered redirect URI → 400 JSON, never redirects. PKCE S256 mandatory; scope must be subset of client's; resource must match the MCP resource if present. Consent request TTL 15 min | `app/oauth.py:224-276` |
| `GET /oauth/authorize-requests/{request_id}` | JWT only | → `{request_id, client_id, client_name, redirect_uri, scopes, scope_descriptions, resource, expires_at}` | 404 if unknown/decided, 410 if expired | `app/oauth.py:293-311` |
| `POST /oauth/authorize-requests/{request_id}/approve` | JWT only | → `{redirect_url}` containing `code` (+`state`) | Creates/refreshes the user↔client grant (un-revokes), issues single-use code (TTL 10 min, hash stored), marks request decided. Frontend performs the redirect | `app/oauth.py:315-350` |
| `POST /oauth/authorize-requests/{request_id}/deny` | JWT only | → `{redirect_url}` containing `error=access_denied` (+`state`) | Marks request decided | `app/oauth.py:354-366` |
| `POST /oauth/token` | OAuth client (rate-limited) | Form-encoded. `grant_type=authorization_code`: `code, redirect_uri, code_verifier, client_id` (+ client secret via Basic or form if confidential). `grant_type=refresh_token`: `refresh_token, client_id, scope?` (narrowing only), `resource?` → `{access_token, token_type:"Bearer", expires_in, refresh_token, scope}` with `Cache-Control: no-store` | Code is single-use, client/redirect/PKCE verified. Refresh rotates every use; reuse of a rotated/revoked refresh token revokes its whole family. Access token TTL default 30 min (clamped 5–60), refresh default 30 days (clamped 1–90). Errors: `invalid_client` 401, `invalid_grant`/`invalid_scope`/`invalid_target`/`unsupported_grant_type` 400. Registered `grant_types` are not enforced | `app/oauth.py:418-500` |
| `POST /oauth/revoke` | Public (rate-limited) | Form `token` → 200 `{}` always | Revokes refresh family and/or access-token `jti` if recognized; unknown tokens still 200 (RFC 7009 shape). No client authentication is performed | `app/oauth.py:504-525` |
| `GET /oauth/clients` | JWT only | → list of grants `{client_id, client_name, redirect_uris, scopes, resource, created_at, last_used_at, revoked_at}` | Connected-apps listing for the signed-in user | `app/oauth.py:530-547` |
| `DELETE /oauth/clients/{client_id}` | JWT only | → empty | 204; revokes the grant plus all its access and refresh tokens for this user; 404 if no grant | `app/oauth.py:551-577` |

## Remote MCP (`POST /mcp`)

Streamable HTTP, stateless, JSON responses; mounted at `/` last so REST
wins (`app/main.py:139-140`, `app/mcp_remote.py:366-379`). Auth: OAuth
bearer only. Unauthenticated/invalid → SDK 401 challenge with resource
metadata; read-only token calling a write tool → real HTTP 403
`insufficient_scope` plus a `rejected` audit row
(`app/mcp_remote.py:510-556`). Write-only tokens may call read tools
(read-or-write check, `app/mcp_remote.py:120-123`) — unlike REST PATs.

Tools (12): read — `get_tracker_identity`, `get_pipeline_summary`,
`search_applications`, `get_application_details`, `get_upcoming_deadlines`,
`get_pipeline_analytics`; write — `quick_add_application`,
`move_application_stage`, `update_job_details`, `set_follow_up`,
`add_application_note`, `archive_application`
(`app/mcp_remote.py:32-47`, handlers `:166-316`). There is no delete or
unarchive tool. `quick_add_application` accepts an `idempotency_key`;
if omitted the server generates one, so timeout retries without a
caller-supplied key can duplicate (`app/mcp_remote.py:218`).
`get_pipeline_analytics` accepts `window_days` 30 or 90 only (all-time is
REST-only).

Resources (3): `jobtracker://pipeline/summary`,
`jobtracker://deadlines/upcoming`, `jobtracker://analytics/overview` —
served by the scope guard from the request token because static resource
handlers cannot receive request context in this SDK; the registered
handlers fail closed if reached directly (`app/mcp_remote.py:318-340`,
`app/mcp_remote.py:450-508`).

Prompts (3): `daily_triage` (read-only, approval-first),
`prep_followup(application_id)`, `interview_prep(application_id)`
(`app/mcp_remote.py:342-361`, text in
`app/services/prompt_templates.py:19-67`).

Local stdio MCP exposes the same 12 tool names, 3 resources, and 3
prompts, implemented as REST calls with a PAT from the environment
(`mcp_server/server.py:30-252`, `mcp_server/client.py:106-135`); writes are
single-attempt with explicit uncertain-outcome signalling
(`mcp_server/client.py:181-224`).

## Endpoint count

49 REST paths (3 health/root, 8 auth, 5 companies, 6 jobs, 10
applications, 2 notes, 1 stats, 2 analytics, 9 OAuth, 3 well-known paths
served by 2 handlers) + `POST /mcp`. Counted from decorators in
`app/main.py`, `app/routes.py`, `app/oauth.py`.
