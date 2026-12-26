# MCP Tools, Resources & Prompts — Reference

Exhaustive catalog of both MCP surfaces in `job-tracker-api`: local stdio
(`mcp_server/server.py` + `mcp_server/client.py`, PAT → REST) and remote
Streamable HTTP (`app/mcp_remote.py`, OAuth → shared service layer).
**12 tools, 3 resources, 3 prompts** on each surface; identical registered
names/URIs. No hard-delete tool exists on either surface.

Diagrams: [09-mcp-architecture.mmd](diagrams/09-mcp-architecture.mmd) ·
[10-mcp-tool-sequences.mmd](diagrams/10-mcp-tool-sequences.mmd) ·
Related: [MCP_ARCHITECTURE.md](MCP_ARCHITECTURE.md) ·
[AUTHENTICATION_SECURITY.md](AUTHENTICATION_SECURITY.md)

Conventions: **Scope** = minimum credential scope (read tools accept
`tracker:read` *or* `tracker:write` remotely, `app/mcp_remote.py:120-123`;
locally the REST method rule applies, `app/deps.py:108-114`). "Tables" =
DB tables read (R) / written (W) via the service/REST path. All tools are
owner-scoped to the authenticated principal; foreign IDs return 404-style
errors (AUTHENTICATION_SECURITY §8). Text fields (`description`,
`next_step`, note bodies, titles) are **untrusted data** — see §5.
Taxonomy: every item below is `VERIFIED IMPLEMENTED` in code unless a row
says otherwise; live-host behavior is `UNKNOWN / NEEDS VERIFICATION`.

## 1. Tools — parity matrix

| # | Tool | R/W | Scope | Local (stdio) | Remote (`/mcp`) | Underlying implementation |
|---|---|---|---|---|---|---|
| 1 | `get_tracker_identity` | Read | read | `mcp_server/server.py:30-33` → `client.py:286-295` `GET /auth/me` | `app/mcp_remote.py:166-170` | `tracker_service.get_tracker_identity` (`app/services/tracker_service.py:221-227`) / REST `me` (`app/routes.py:158-169`) |
| 2 | `get_pipeline_summary` | Read | read | `server.py:36-39` → `client.py:304-333` `GET /stats` (reshaped) | `app/mcp_remote.py:172-176` | `tracker_service.get_pipeline_summary` (`:230-300`) / REST `stats` (`app/routes.py:669-673`) |
| 3 | `search_applications` | Read | read | `server.py:42-68` → `client.py:335-369` `GET /applications` | `app/mcp_remote.py:178-190` | `tracker_service.search_applications_dict` (`:303-366`) / REST list (`app/routes.py:500-523`) |
| 4 | `get_application_details` | Read | read | `server.py:71-74` → `client.py:371-418` (3 REST calls) | `app/mcp_remote.py:192-196` | `tracker_service.get_application_details` (`:369-408`) |
| 5 | `get_upcoming_deadlines` | Read | read | `server.py:77-89` → `client.py:420-563` (2–4 REST calls, client aggregation) | `app/mcp_remote.py:198-204` | `tracker_service.get_upcoming_deadlines` (`:411-511`) |
| 6 | `quick_add_application` | Write | write | `server.py:93-109` → `client.py:226-248` `POST /jobs/quick-add` + `Idempotency-Key` | `app/mcp_remote.py:206-236` | `tracker_service.quick_add_application` (`:515-662`) / REST (`app/routes.py:365-376`) |
| 7 | `move_application_stage` | Write | write | `server.py:112-117` → `client.py:250-256` `PATCH /applications/{id}` | `app/mcp_remote.py:238-248` | `tracker_service.move_application_stage` (`:703-715`) → `_patch_application` (`:665-700`) |
| 8 | `update_job_details` | Write | write | `server.py:120-129` → `client.py:258-269` `PATCH /jobs/{id}` | `app/mcp_remote.py:250-268` | `tracker_service.update_job_details` (`:738-764`) / REST (`app/routes.py:448-456`) |
| 9 | `set_follow_up` | Write | write | `server.py:132-136` → `client.py:271-277` `PATCH /applications/{id}` | `app/mcp_remote.py:270-278` | `tracker_service.set_follow_up` (`:728-735`) → `_patch_application` |
| 10 | `add_application_note` | Write | write | `server.py:139-142` → `client.py:279-284` `POST /applications/{id}/notes` | `app/mcp_remote.py:280-290` | `tracker_service.add_application_note` (`:767-783`) / REST (`app/routes.py:601-612`) |
| 11 | `get_pipeline_analytics` | Read | read | `server.py:145-152` → `client.py:567-574` `GET /analytics/overview` | `app/mcp_remote.py:292-304` | `analytics_service.get_pipeline_analytics` (`app/services/analytics_service.py:130-288`) / REST (`app/routes.py:686-697`) |
| 12 | `archive_application` | Write | write | `server.py:155-158` → `client.py:582-590` `POST /applications/{id}/archive` | `app/mcp_remote.py:306-316` | `tracker_service.archive_application` (`:786-804`) / REST (`app/routes.py:564-576`) |

Write-tool set is also declared for the remote guard:
`WRITE_TOOLS` / `READ_TOOLS` (`app/mcp_remote.py:32-47`). Unarchive has
**no MCP tool** on either surface (REST only, `app/routes.py:579-588`) —
`NOT IMPLEMENTED` for MCP, by design or omission; archive is reversible
only via the web/REST.

## 2. Tool specifications

Parameter types/defaults are identical on both surfaces unless noted.
Remote handlers additionally take an injected `ctx: Context` (not a tool
parameter). Dates are `YYYY-MM-DD` strings at the MCP boundary.

### 1. `get_tracker_identity()`
- Params: none. Output: `{user_id, email, full_name, auth_type, scopes, timezone}`.
- Drift: `auth_type` is `"pat"` locally, `"mcp_oauth"` remotely.
- Tables: R `users` (+ `api_tokens` locally for PAT verification).
- Errors: 401 invalid/expired credential.

### 2. `get_pipeline_summary()`
- Params: none. Counts in user timezone; employer deadlines vs follow-ups
  reported separately; archived excluded from active counts.
- Remote output (full service dict): `total_jobs`, `total_companies`,
  `total_applications`, `by_status`, `by_stage` (same dict twice),
  `upcoming_deadlines_7d`, `overdue_deadlines`,
  `employer_deadlines_due_soon/overdue`, `follow_ups_due_soon/overdue`,
  `timezone`, `active_applications`, `closed_applications`,
  `archived_count`, `total_applications_including_archived`
  (`app/services/tracker_service.py:287-300`).
- Local output (reshaped, **drift**): drops `by_status`, `archived_count`,
  `total_applications_including_archived`; adds
  `upcoming_job_deadlines_0_7_days`, `overdue_job_deadlines`,
  `follow_up_due_at_persisted: true`, `note` (`mcp_server/client.py:306-333`).
- Tables: R `jobs`, `companies`, `applications`.

### 3. `search_applications(query?, stage?, company?, work_mode?, tag?, limit=20, offset=0, include_archived=false)`
- All params optional. `stage` ∈ `saved|applied|screening|interview|offer|rejected|accepted`;
  `work_mode` ∈ `remote|hybrid|onsite`; invalid values → 422
  (`app/services/tracker_service.py:316-319`). `limit` clamped 1–50 on both
  MCP surfaces (`:358-359`; `mcp_server/client.py:31-32,346`), `offset` ≥ 0.
- Output: `{items[], total, limit, offset, has_more}`; each item is the
  application dict (below) **without** job description. Archived excluded
  unless `include_archived`.
- Tables: R `applications`, `jobs`, `companies`. Errors: 401/403 scope, 422.

Application dict shape (remote `application_dict`,
`app/services/tracker_service.py:203-217`; local `_application`,
`mcp_server/client.py:83-103` — same keys): `application_id`, `stage`,
`applied_date`, `follow_up_due_at`, `next_step`, `archived_at`,
`archive_reason`, `work_mode`, `tags`, `currency`, `job_deadline`,
`job{id,title,company{id,name,location,website},location,work_mode,tags,salary_min,salary_max,currency,source_url,job_deadline[,description]}`,
`created_at`, `updated_at`. Local truncates strings (title/location 255,
next_step 1000, archive_reason 500); remote does not truncate.

### 4. `get_application_details(application_id: int)` (required)
- Output: application dict **with** `job.description`, plus
  `events[]` (latest 10: `id,event_type,from_stage,to_stage,summary,occurred_at`),
  `events_total`, `notes[]` (latest 50: `id,body≤2000,created_at,untrusted_text:true`),
  `notes_total`, `notes_truncated`,
  `untrusted_text_fields: ["next_step","job.description","notes[].body"]`
  (`app/services/tracker_service.py:391-408`; local mirror
  `mcp_server/client.py:406-418`, which tolerates a 404 events endpoint for
  older backends, `:391-405`).
- Tables: R `applications`, `jobs`, `companies`, `notes`,
  `application_events`. Errors: 404 foreign/missing id.

### 5. `get_upcoming_deadlines(days_ahead=7, include_overdue=true, limit=20)`
- `days_ahead` clamped 0–90, `limit` 1–50. Employer deadlines
  (`jobs.deadline`) and personal follow-ups
  (`applications.follow_up_due_at`) are separate sections, computed in the
  user's stored timezone; archived and `rejected`/`accepted` follow-ups
  excluded.
- Output: `{today, timezone, days_ahead, employer_deadlines[], follow_ups[],
  employer_deadlines_total, follow_ups_total, overdue_total, upcoming_total,
  limit, has_more, follow_up_due_at_persisted, note}`; items carry
  `type`, `kind` (`overdue|upcoming`), ids, title, company, work_mode, tags,
  currency, dates, `days_from_today` (follow-ups also `stage`, `next_step`).
- Drift: identical keys, but local aggregates client-side
  (`mcp_server/client.py:420-563`) vs remote service query
  (`app/services/tracker_service.py:411-511`); local truncates `next_step`.
- Tables: R `jobs`, `applications`, `companies` (+ `users` timezone).

### 6. `quick_add_application(role_title, company_name, stage="saved", location?, work_mode?, tags?, salary_min?, salary_max?, currency?, job_url?, job_deadline?, applied_date?, next_step?, follow_up_due_at?, description?, initial_note?, idempotency_key?)`
- Required: `role_title`, `company_name` (non-blank, ≤255). Validation via
  `QuickAddIn` (`app/schemas.py:364-407`): stage/work_mode enums, tags ≤20
  × ≤64 chars normalized lowercase, currency 3-letter (defaults `BDT` when
  salary present), description ≤10,000, salary order checked.
- Atomic transaction: reuse-or-create company (normalized name/location
  match, owner-scoped), create job + application (+ optional note), record
  `created` event + audit row, store idempotency response — one commit,
  rollback leaves no orphans (`app/services/tracker_service.py:549-662`).
- Idempotency: key auto-generated (UUID) if omitted on both MCP surfaces
  and returned in the result; agent writes without a key are rejected at
  the service layer (`:527-528`), so the auto-generation is what satisfies
  it. Same key + same payload → stored response with
  `idempotent_replay: true`; same key + different payload → 409.
  Possible-duplicate warnings (same URL, or same company + similar title
  ≥0.82) are returned, never blocking (`:550-581`).
- Output: `{company_id, company_name, job_id, application_id, note_id,
  stage, applied_date, possible_duplicates[], idempotent_replay,
  idempotency_key, status: "created"}` — `status` is forced to `"created"`
  even on replay; trust `idempotent_replay`. Local timeout/gateway failure
  → `{status: "uncertain", idempotency_key, message}` (retry only with the
  same key).
- Tables: W `companies` (maybe), `jobs`, `applications`, `notes` (maybe),
  `application_events`, `audit_logs`, `idempotency_keys`; R `jobs`,
  `companies` for duplicate/company matching. Errors: 403 read scope
  (audited remotely), 409 idempotency conflict, 422 validation.

### 7. `move_application_stage(application_id, new_stage, applied_date?, next_step?, reason?)`
- Required: `application_id`, `new_stage` (enum; invalid → 422). Entering
  `applied` defaults `applied_date` to today in user timezone if unset
  (`app/services/tracker_service.py:678-684`). `reason` ≤500 via REST
  schema; embedded in the `stage_changed` event summary (`:685-690`) —
  untrusted text in later reads.
- Output: application dict. Tables: W `applications`,
  `application_events` (on change), `audit_logs`. Row-locked on Postgres
  (`:670-673`). Errors: 403/404/422; local uncertain-write shape possible.

### 8. `update_job_details(job_id, title?, location?, work_mode?, tags?, salary_min?, salary_max?, currency?, job_url?, job_deadline?, description?)`
- Required: `job_id`; all other params optional, only provided fields
  change (`job_url`→`source_url`, `job_deadline`→`deadline`). Validation via
  `JobPatch` (`app/schemas.py:226-245`); salary order re-checked after merge
  (`app/services/tracker_service.py:754-761`). No `company_id` parameter on
  MCP (REST patch supports it with ownership check, `:746-747`).
- Output: job dict **with** description. Tables: W `jobs`, `audit_logs`;
  R `companies`. Errors: 403/404/422.

### 9. `set_follow_up(application_id, next_step, follow_up_due_at?)`
- Required: `application_id`, `next_step` (string; **no length cap** in
  schema). Omitting `follow_up_due_at` leaves the existing date unchanged —
  there is no way to clear it via MCP (REST patch can null it).
- Output: application dict. Tables: W `applications`,
  `application_events` (`follow_up_set` on change), `audit_logs`.

### 10. `add_application_note(application_id, content)`
- Required: both; blank content → 422 (`app/services/tracker_service.py:771-773`);
  no length cap on stored body.
- Output: `{id, application_id, body (≤2000), created_at}`.
- Tables: W `notes`, `application_events` (`note_added`), `audit_logs`.

### 11. `get_pipeline_analytics(window_days=30, stale_days=14)`
- `window_days` must be 30 or 90 at MCP (REST also accepts `all`; the tool
  parameter is `int`, so all-time is unreachable via MCP); invalid → 422
  (`app/services/analytics_service.py:134-137`). `stale_days` clamped 1–365.
- Output: event-backed funnel/conversions/response rate with exact
  numerator/denominator (`insufficient_data` on zero denominator), stale
  applications, weekly velocity, median time-to-response, work-mode/tag
  breakdowns, archived count, methodology, `untrusted_text_fields`
  (`app/services/analytics_service.py:130-288`). Archived excluded from
  active metrics. Identical payload both surfaces (local passes REST JSON
  through verbatim).
- Tables: R `applications`, `jobs`, `companies`, `application_events`.

### 12. `archive_application(application_id, reason?)`
- Soft-archive only: sets `archived_at` + optional `archive_reason`
  (truncated 500), records `archived` event + audit; already-archived is a
  no-op success (`app/services/tracker_service.py:786-804`). Record, notes,
  and events remain; excluded from pipeline/search/analytics by default.
- Output: application dict. Tables: W `applications`,
  `application_events`, `audit_logs`. Reversal: REST unarchive only.

## 3. Resources (3)

| URI | Name | Content | Local | Remote |
|---|---|---|---|---|
| `jobtracker://pipeline/summary` | `pipeline_summary` | Pipeline counts (tool 2 payload) | `mcp_server/server.py:162-166` via client summary (reshaped shape) | Guard-served `svc.get_pipeline_summary` (full shape) |
| `jobtracker://deadlines/upcoming` | `deadlines_upcoming` | Deadlines/follow-ups, 7 days + overdue, limit 50 | `server.py:169-175` | Guard-served `svc.get_upcoming_deadlines(days_ahead=7, include_overdue=True, limit=50)` |
| `jobtracker://analytics/overview` | `analytics_overview` | 30-day analytics (tool 11 defaults) | `server.py:178-183` | Guard-served `get_pipeline_analytics(window_days=30)` |

All `mime_type: application/json`, body is a JSON string. Scope: read
(`tracker:read` or `tracker:write`). Remote serving is special:
registered SDK handlers fail closed (`app/mcp_remote.py:318-340`) and
`McpWriteScopeGuard` answers authenticated `resources/read` directly from
the verified token (`app/mcp_remote.py:382-388,450-508`); invalid token
falls through to the SDK 401 challenge, insufficient scope gets HTTP 403.
Batch/non-dict JSON-RPC resource reads bypass the guard and hit the
fail-closed handler (`PARTIALLY IMPLEMENTED` edge). Local resources inherit
the PAT scope of the process; a read PAT suffices.

## 4. Prompts (3)

| Prompt | Args | Behavior | Local | Remote |
|---|---|---|---|---|
| `daily_triage` | none | Read-only, approval-first triage plan; embeds current triage snapshot JSON (≤12,000 chars); instructs use of the 3 resources/read tools; forbids mutation until user approves each action | `mcp_server/server.py:193-213` (inline template + `GET /analytics/daily-triage`) | `app/mcp_remote.py:342-347` → `prompt_templates.daily_triage_prompt` (`app/services/prompt_templates.py:19-40`) |
| `prep_followup` | `application_id: str` (required) | Draft ≤120-word follow-up from saved notes/events; no invented facts; show draft, send nothing; embeds application JSON ≤12,000 chars | `server.py:216-231` | `app/mcp_remote.py:349-354` → `prep_followup_prompt` (`prompt_templates.py:43-54`) |
| `interview_prep` | `application_id: str` (required) | Prep checklist from description/tags/notes; flag unconfirmed items; embeds application JSON ≤12,000 chars | `server.py:234-248` | `app/mcp_remote.py:356-361` → `interview_prep_prompt` (`prompt_templates.py:57-67`) |

Notes: `application_id` is typed `str` and `int()`-cast in handlers
(non-numeric → error). Remote prompts run under read-tool scope checks
(`get_pipeline_analytics` / `get_application_details` names passed to
`_call`, `app/mcp_remote.py:345-361`); local prompts need a read-capable
PAT. All three embed the untrusted-text warning before the JSON snapshot
(`app/services/prompt_templates.py:13-16`; local `_UNTRUSTED`,
`mcp_server/server.py:187-190`). Local templates are hand-mirrored copies,
not imports of `prompt_templates` — wording drift is possible
(`PARTIALLY IMPLEMENTED` sharing). Prompts themselves never mutate; the
risk is the host model acting on embedded untrusted text afterwards.

## 5. Cross-cutting behavior

- **Errors**: remote tool errors are `ValueError("<status>: <detail>")`
  (401 invalid token, 403 scope, 404 foreign/missing, 409 idempotency,
  422 validation); guard adds HTTP 403 `insufficient_scope` JSON for
  read-token write calls. Local errors are `TrackerError` with
  `status_code`; writes may return `{status: "uncertain", …}` instead of
  raising (MCP_ARCHITECTURE §5).
- **Audit**: every successful write tool writes an `audit_logs` row with
  actor type (`mcp_pat`/`mcp_oauth`), token/client identity, action,
  resource (`app/services/tracker_service.py:118-137`); remote
  scope-rejected writes write a `rejected` row. Reads are not audited.
- **Bounds**: search/deadlines limit ≤50, notes in details ≤50 (body
  ≤2000), events ≤10, analytics stale list ≤50, prompt JSON ≤12,000 chars.
  Unbounded: `next_step`, note storage, remote description/next_step
  serialization.
- **No user_id parameter anywhere**; identity is credential-derived only.
- **Test coverage (existence; not re-run in this audit)**:
  `tests/test_phase4.py:175` (remote tools write+audit), `:202` (read-scope
  403), `:308` (no delete tools); `tests/test_phase5.py:317` (remote
  analytics/resources/prompts), `:381` (read-scope resources vs archive);
  `mcp_server/tests/test_client.py:306` (stdio tools/resources/prompts
  registered), `:16,105,153,222,243,258,275` (client behavior).
