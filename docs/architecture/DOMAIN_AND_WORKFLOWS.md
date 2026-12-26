# Domain and Workflows

> Scope: the Job/Company/Application/Note domain, the application lifecycle,
> quick-add with idempotency, events vs audit logs, and archive/unarchive —
> traced through `app/models.py`, `app/schemas.py`, `app/routes.py`, and
> `app/services/tracker_service.py`. Companion diagrams:
> [07-application-lifecycle.mmd](diagrams/07-application-lifecycle.mmd),
> [08-quick-add-idempotency.mmd](diagrams/08-quick-add-idempotency.mmd),
> [15-end-to-end-request-lifecycle.mmd](diagrams/15-end-to-end-request-lifecycle.mmd).
> Related: [ANALYTICS_ARCHITECTURE.md](ANALYTICS_ARCHITECTURE.md),
> [FRONTEND_ARCHITECTURE.md](FRONTEND_ARCHITECTURE.md).
>
> Verification taxonomy (verbatim): `VERIFIED IMPLEMENTED`,
> `PARTIALLY IMPLEMENTED`, `NOT IMPLEMENTED`, `CONFIGURED BUT UNVERIFIED`,
> `PRODUCTION VERIFIED`, `UNKNOWN / NEEDS VERIFICATION`. Nothing here is
> marked `PRODUCTION VERIFIED`: this slice traced source and test code only.

## 1. Domain model

```text
User 1───* Company 1───* Job 1───1 Application 1───* Note
              │              │            │
              └─ user_id     └─ user_id   ├─ * ApplicationEvent (also user_id)
                                          └─ (audit_logs reference actor + resource)
User 1───* IdempotencyKey        User 1───* AuditLog
```

| Entity | Table / model | Key fields | Ownership |
|---|---|---|---|
| User | `users`, `app/models.py:31` | `email` unique, `password_hash`, `full_name`, `timezone` default `Asia/Dhaka` (line 38) | root |
| Company | `companies`, `app/models.py:57` | `name`, `website`, `location`; unique `(user_id, name, location)` (line 59) | `user_id` FK cascade |
| Job | `jobs`, `app/models.py:74` | `title`, `location`, `salary_min/max`, `source_url`, `deadline` (Date, line 100), `work_mode` (`remote`/`hybrid`/`onsite`, check line 82), `tags` JSONB list (line 102), `currency` 3-letter (line 85), `description` | `user_id` FK cascade; `company_id` FK `SET NULL` (line 92) |
| Application | `applications`, `app/models.py:132` | `status` (7-value check, line 135), `applied_at` (Date), `follow_up_due_at` (Date, line 150), `next_step`, `archived_at`, `archive_reason` (lines 152–155) | **no `user_id`** — owned transitively via its job; unique `job_id` (line 139) makes Job↔Application 1:1 (`uselist=False`, line 116) |
| Note | `notes`, `app/models.py:167` | `body`, `created_at` | via application; FK cascade |
| ApplicationEvent | `application_events`, `app/models.py:226` | `event_type` (8-value check, line 229), `from_stage`, `to_stage`, `summary`, `occurred_at` | `user_id` + `application_id`, both cascade |
| AuditLog | `audit_logs`, `app/models.py:243` | `actor_type` (`web_jwt`/`mcp_pat`/`mcp_oauth`), token/OAuth identifiers, `action`, `resource_type/id`, `outcome` (`success`/`rejected`/`error`) | `user_id` cascade; `token_id` FK `SET NULL` |
| IdempotencyKey | `idempotency_keys`, `app/models.py:211` | `key`, `operation`, `payload_hash`, `status_code`, `response_body` JSONB; unique `(user_id, operation, key)` (line 213) | `user_id` cascade |

Ownership enforcement is by query scoping, not row-level security (RLS
presence in the deployed database is `UNKNOWN / NEEDS VERIFICATION` from
this repo). The shared lookups are `get_company`
(`app/services/tracker_service.py:141`), `own_job` (line 150), and
`own_application` (line 160) — each filters by `user.id` (applications via
the job join) and raises `ServiceError(404)` rather than 403, so existence
of another user's row is not disclosed. Nested foreign keys are validated
the same way: job create/patch check `company_id` belongs to the caller
(`app/routes.py:352`, `app/services/tracker_service.py:746`), application
create checks the job (`app/routes.py:480`), and note patch/delete join
through application→job to the owner (`app/routes.py:632`).

Input normalisation lives in `app/schemas.py`: tags are trimmed, lowercased,
de-duplicated, capped at 20 tags of 64 chars (line 35); currency is
uppercased and must be 3 alpha chars (line 52); description is stripped,
empty becomes null (line 63); timezone must be a valid IANA name (line 26);
quick-add additionally trims required/optional text and defaults currency to
`BDT` when a salary is present without one (lines 386–407).

## 2. Application lifecycle

Statuses are `saved, applied, screening, interview, offer, rejected,
accepted` (`APPLICATION_STATUSES`, `app/models.py:121`; enum
`app/schemas.py:16`; frontend mirror `frontend/lib/api.ts:2`).

**There is no transition guard.** Any status may move to any other status —
including `accepted → saved` or `rejected → interview` — through
`_patch_application` (`app/services/tracker_service.py:665`), which accepts
whatever `status` the patch carries. The only ordering knowledge in the
system is presentational (`NEXT_STAGE`, `frontend/lib/utils.ts:8`) and
analytical (`STAGE_ORDER`, `app/services/analytics_service.py:25`). Status:
free-form lifecycle `VERIFIED IMPLEMENTED`; guarded state machine
`NOT IMPLEMENTED`.

Creation paths into the lifecycle:

| Path | Entry stage | Event written? | Audit written? |
|---|---|---|---|
| Quick-add (REST/MCP) | payload `stage`, default `saved` (`app/schemas.py:367`) | `created` with `to_stage` (`app/services/tracker_service.py:626`) | yes (line 631) |
| Web drawer / import / duplicate / restore | form stage, then `POST /applications` (`app/routes.py:474`) | **no** | **no** |
| Mark applied (jobs view) | `applied` via `POST /applications` (`frontend/app/page.tsx:428`) | **no** | **no** |

Stage changes after creation go through one shared function:
`move_application_stage` (line 703), `patch_application_rest` (line 718),
and `set_follow_up` (line 728) all funnel into `_patch_application`
(line 665). On PostgreSQL it first takes a `SELECT … FOR UPDATE` row lock
(lines 670–673; SQLite skips it), verifies ownership, applies the updates,
defaults `applied_at` when entering `applied` (§4), writes a
`stage_changed` event if the status changed (with optional free-text
`reason` appended to the summary, lines 685–690) **or** a `follow_up_set`
event if only follow-up/next-step changed (lines 692–694), always writes an
audit row whose action is `move_application_stage`, `set_follow_up`, or
`update_application` (lines 691–698), and commits once. A patch that changes
both stage and follow-up records only the stage event. A patch that changes
nothing still writes an audit row. Notes are added via
`add_application_note` (line 767): blank bodies are rejected (422), the note
row, a `note_added` event, and an audit row commit together (lines
775–781). Editing or deleting an existing note (`app/routes.py:644`, `:658`)
writes neither event nor audit.

## 3. Employer deadline vs personal follow-up

These are deliberately separate concepts, and the separation is
`VERIFIED IMPLEMENTED` end to end:

| | Employer deadline | Personal follow-up |
|---|---|---|
| Storage | `jobs.deadline` (Date) `app/models.py:100` | `applications.follow_up_due_at` (Date despite the `_at` suffix) `app/models.py:150`, plus `next_step` text |
| Meaning | When the posting closes | When the user plans to chase |
| Set via | Job create/patch, quick-add `job_deadline` (`app/schemas.py:375`) | Application patch, `set_follow_up`, quick-add `follow_up_due_at` (`app/schemas.py:378`), legacy reminder sync |
| Summary counts | `employer_deadlines_due_soon/overdue` (`app/services/tracker_service.py:260`) | `follow_ups_due_soon/overdue` (line 264), excluding rejected/accepted |
| Deadlines feed | `employer_deadlines` section, jobs with no application or a non-archived one, any status (`app/services/tracker_service.py:420`) | `follow_ups` section, non-archived and not rejected/accepted (line 433) |
| Serialised as | `job_deadline` (`app/services/tracker_service.py:196`) | `follow_up_due_at` (line 208) |

`get_upcoming_deadlines` (`app/services/tracker_service.py:411`) bounds
`days_ahead` to 0–90 and `limit` to 1–50, computes `today` in the user's
timezone, returns overdue-then-upcoming items per section with totals and a
`has_more` flag (lines 491–510), and states the separation in its `note`
field. `get_pipeline_summary` (line 230) uses the same today and a 7-day
horizon for `/stats`. The frontend, by contrast, renders deadline urgency
from browser-local dates (`frontend/lib/utils.ts:17`) — see
[FRONTEND_ARCHITECTURE.md](FRONTEND_ARCHITECTURE.md) §7.

## 4. `applied_at` defaulting — four different rules

`applied_at` is a plain date; who fills it depends on the path:

| Path | Rule | Evidence |
|---|---|---|
| Quick-add | If absent and stage ∈ {applied, screening, interview, offer, accepted} (not `rejected`), set to today in the user's timezone | `app/services/tracker_service.py:610` |
| Stage move/patch | If entering `applied` specifically and currently null, set to user-timezone today; entering screening+ directly does not set it | `app/services/tracker_service.py:678` |
| REST create | Only when initial status is exactly `applied` | `app/routes.py:481` |
| Web drawer | Browser-local today is stamped into the form when any non-saved stage (including `rejected`) is picked, and sent explicitly | `frontend/components/AddJobDrawer.tsx:166`; `frontend/app/page.tsx:292` |

Consequences: the same real-world action can record different applied dates
depending on surface and browser timezone, and an application moved
`saved → screening` via MCP can end up past-applied with `applied_at` still
null, which analytics then treats via cohort-date fallback (created date)
and excludes from velocity/median. Status: `PARTIALLY IMPLEMENTED` as a
consistent rule; each path is `VERIFIED IMPLEMENTED` as coded.

## 5. Shared service layer and actors

`app/services/tracker_service.py` is the single business-logic
implementation for REST and remote MCP; local stdio MCP reaches it through
REST. The module docstring states the contract (lines 1–8): thin wrappers,
no global/current user, principal passed per request. That is borne out:
every function takes `db`, `user`, and for writes an `Actor`
(lines 48–76) carrying `actor_type` (`web_jwt`/`mcp_pat`/`mcp_oauth`),
scopes, and token/OAuth identifiers for audit. `_require_write` (line 79)
raises 403 unless `tracker:write` is present and is called first by every
mutating service function (quick-add line 524, `_patch_application`
line 669, `update_job_details` line 742, `add_application_note` line 770,
archive/unarchive lines 791/810). REST wrappers build the actor from
`AuthContext` (`app/routes.py:373` and siblings) and translate
`ServiceError` to `HTTPException` (`app/routes.py:95`).

Not everything goes through the service: company CRUD, job create/delete,
application create/delete, note patch/delete, and auth/token management are
implemented directly in `app/routes.py` (e.g. lines 261–339, 346–361,
459–466, 474–497, 591–598, 644–665). Those paths write no events and no
audit rows (§7). The service-layer claim is therefore
`PARTIALLY IMPLEMENTED`: true for quick-add, patch/move/follow-up, job
details patch, notes creation, archive/unarchive, search, details,
deadlines, and summary; not true for plain CRUD creates/deletes.

Read models: `search_applications` (line 303) validates stage/work-mode,
bounds limit 1–100, scopes to the owner, excludes archived unless
`include_archived`, supports query/company/work-mode/tag/follow-up-range
filters and follow-up/deadline/newest sorts; `search_applications_dict`
(line 358) caps MCP limit at 50 and adds `has_more`.
`get_application_details` (line 369) returns the application with job
description, latest 10 events, latest 50 notes (bodies truncated to 2000
chars, flagged `untrusted_text`), totals, and `untrusted_text_fields`.
Serialisers (`company_dict`/`job_dict`/`application_dict`, lines 181–217)
rename fields for agent consumption (`stage`, `applied_date`,
`job_deadline`) and omit `description` unless requested.

## 6. Quick-add and idempotency — deep dive

Entry points: `POST /jobs/quick-add` with optional `Idempotency-Key` header
(max 255 chars) (`app/routes.py:365`), remote MCP tool
(`app/mcp_remote.py:207`), local MCP tool via REST
(`mcp_server/server.py:94`, `mcp_server/client.py:226`). All converge on
`quick_add_application` (`app/services/tracker_service.py:515`).

### 6.1 Preconditions and payload hash

1. `_require_write(actor)` — read-scoped actors get 403 before anything
   else (line 524).
2. Payload is validated/normalised as `QuickAddIn` (line 525; schema
   `app/schemas.py:364`): role/company required and trimmed, stage default
   `saved`, tags/currency/description cleaned, salary order checked,
   currency defaulted to `BDT` with salary.
3. The idempotency key is stripped; empty becomes null. For agent actors
   (`mcp_pat`, `mcp_oauth`) a key is **required** — missing key is HTTP 400
   (lines 526–528). Web JWT callers may omit it, in which case no
   idempotency record is stored and retries duplicate.
4. Canonical payload = `json.dumps(model_dump(mode="json"), sort_keys=True,
   separators=(",", ":"))`; `payload_hash` = SHA-256 hex of that string
   (lines 529–530). Because hashing happens **after** Pydantic
   normalisation, payloads that differ only in tag case/order-of-keys/
   surrounding whitespace hash identically; tag order, title/company case,
   and location text still matter.

### 6.2 Replay and conflict

If a key is present, an existing `(user_id, operation="quick_add_application",
key)` row is looked up before any writes (lines 541–548). `replay`
(lines 533–539): same hash → return the stored `response_body` with
`idempotent_replay: true` and the stored status code (always 201 as
written); different hash → `ServiceError(409,
"idempotency_key_reused_with_different_payload")`. Keys never expire and
are scoped per user and operation. The stored body is the original response
(company/job/application/note ids, stage, applied date, possible duplicates,
`idempotent_replay: false`); replay flips the flag on a copy, so the stored
row is not mutated.

### 6.3 Possible-duplicate warnings (never a block)

Inside the transaction, the latest 200 of the user's jobs are scanned
(lines 550–553). A candidate is a possible duplicate when the source URL
matches exactly after trimming (case-sensitive), or the normalised company
name matches **and** the normalised title is equal or
`SequenceMatcher` ratio ≥ 0.82 (lines 555–579; normalisation lowercases and
collapses non-alphanumerics, line 98). At most 10 warnings are returned with
`match_reason` `same_url` or `same_company_similar_title`. Creation proceeds
regardless — legitimate reposts are not blocked. Jobs older than the latest
200 are invisible to this check.

### 6.4 Atomic creation

Still in one transaction (lines 583–645):

1. Company resolution: load all the user's companies; prefer normalised
   name+location match, else normalised name match, else create
   (lines 583–599). Note the DB unique constraint is on raw
   `(user_id, name, location)` (`app/models.py:59`), so case/whitespace
   variants rely on this application-level matching; concurrent creates can
   still race into duplicates or a unique-violation.
2. Job insert with work mode/tags/currency/description/deadline, `flush`
   (lines 600–609).
3. `applied_date` defaulting per §4; application insert, `flush`
   (lines 610–620).
4. Optional initial note insert (lines 621–625). No `note_added` event is
   written for it — only the `created` event below.
5. `created` event (summary "Application created at stage …", `to_stage`
   set) and audit row (lines 626–631).
6. Response body assembled; idempotency row inserted with status 201 when a
   key is present (lines 632–643).
7. Single `db.commit()` (line 644). Any exception rolls back everything:
   `ServiceError` re-raised after rollback (lines 646–648), generic
   exceptions rolled back and re-raised (lines 660–662) — no orphaned
   company/job/application/note/event/audit rows from a failed quick-add.

### 6.5 Concurrency

There is no pre-insert lock on the idempotency key. Two concurrent requests
with the same key can both pass the replay lookup and both build rows; the
loser fails at commit/flush on the unique `(user_id, operation, key)`
constraint, rolls back (discarding its company/job/application), re-looks-up
the winner's row, and replays it (lines 649–658). If the integrity error
came from something else (e.g. the company unique constraint) and no
idempotency row exists, the caller gets 409 "Quick-add conflicted with an
existing record" (line 659). This is correct-but-optimistic concurrency:
safe outcome, wasted work, and a generic 409 for non-idempotency conflicts.
Status: `VERIFIED IMPLEMENTED`.

Client-side uncertainty handling complements this: the local MCP client
makes one write attempt and, on timeout/gateway error, returns an
"uncertain — verify, retry only with the exact same Idempotency-Key"
result instead of blindly retrying (`mcp_server/client.py:181`).

## 7. Events vs audit logs

Two separate tables with separate purposes (`app/models.py:226` vs `:243`):

- **`application_events`** — business timeline shown to the user/agent:
  what happened to this application. Written by `record_event`
  (`app/services/tracker_service.py:109`), summary truncated to 1000 chars.
- **`audit_logs`** — accountability: which actor (web JWT, PAT, OAuth
  client) performed which action on which resource, with outcome. Written
  by `record_audit` (line 118), which records `token_id` only for PAT
  actors and OAuth identifiers only for OAuth actors.

Writer matrix (verified by searching all call sites):

| Mutation | Event | Audit |
|---|---|---|
| Quick-add create | `created` | `quick_add_application` success |
| Stage change (move/patch) | `stage_changed` | `move_application_stage` success |
| Follow-up/next-step change only | `follow_up_set` | `set_follow_up` success |
| Other application patch (e.g. `applied_at` only, no-op) | — | `update_application` success |
| Job details patch | — | `update_job_details` success |
| Note added (incl. REST note create) | `note_added` | `add_application_note` success |
| Archive / unarchive (actual transition only) | `archived` / `unarchived` | `archive_application` / `unarchive_application` success |
| Remote MCP write attempted with read scope | — | action = tool name, outcome `rejected` (`record_rejected_write`, line 134; called `app/mcp_remote.py:118`, `:535`) |
| REST create company/job/application, import, duplicate | — | — |
| REST delete job/application/company/note, note patch, company patch | — | — |
| REST PAT scope rejection (403 in `app/deps.py:113`) | — | — (rejected before service; only remote-MCP rejections are audited) |
| `recruiter_replied`, `follow_up_sent` | legal event types (`app/models.py:229`) with **no writer** | n/a |

Failures inside a transaction roll back their event/audit rows with
everything else, so the audit log records successes and remote-MCP scope
rejections, not general errors; the `error` outcome value exists in the
check constraint (`app/models.py:248`) but no code writes it. Deleting a job
or application cascades to its events and notes (`app/models.py:144`,
`:171`, `:233`), erasing that slice of history; audit rows survive because
they reference resources by string id, not FK. Status: separation
`VERIFIED IMPLEMENTED`; coverage `PARTIALLY IMPLEMENTED`.

## 8. Archive / unarchive

Archive is a soft, reversible flag orthogonal to stage:
`archive_application` (`app/services/tracker_service.py:786`) requires
write scope, verifies ownership, trims the reason to 500 chars, and — only
if not already archived — stamps `archived_at` (UTC now), stores the reason,
writes `archived` event + audit, and commits. Re-archiving is a silent
no-op: the original timestamp/reason are kept and no second event/audit is
written (lines 794–804). `unarchive_application` (line 807) mirrors it:
clears `archived_at` and `archive_reason`, writes `unarchived` event +
audit, stage untouched. REST routes: `POST /applications/{id}/archive`
(optional `{reason}` body) and `/unarchive` (`app/routes.py:564`, `:579`).
MCP exposes archive but not unarchive (remote `app/mcp_remote.py:307`,
local `mcp_server/server.py:156`); unarchive is REST/web only.

Exclusion matrix for archived applications:

| Surface | Archived behaviour |
|---|---|
| `search_applications` / `GET /applications` | excluded unless `include_archived=true` (`app/services/tracker_service.py:328`) |
| `GET /jobs` | job hidden if its application is archived, unless `include_archived=true`; jobs with no application always shown (`app/routes.py:400`) |
| Pipeline summary / `/stats` | excluded from `by_status` and totals; reported as `archived_count` (`app/services/tracker_service.py:235`) |
| Analytics | excluded from all active metrics; `archived_count` all-time ([ANALYTICS_ARCHITECTURE.md](ANALYTICS_ARCHITECTURE.md) §3.2) |
| Deadlines feed | follow-ups excluded; employer deadline hidden when its application is archived (`app/services/tracker_service.py:426`, `:440`) |
| Web pipeline board | always excluded (`frontend/app/page.tsx:504`) |
| Web jobs/applications views | hidden unless "Show archived" (`frontend/app/page.tsx:505`, `:521`) |
| Direct reads | `GET /applications/{id}`, details, events, notes still return archived rows |
| Mutations | **not blocked**: move/patch/note/update-job on an archived application succeed, because `own_application` does not check `archived_at` (line 160) |

Status: `VERIFIED IMPLEMENTED`, with mutation-while-archived as a noted
behaviour rather than a guard.

## 9. Deletion

Hard deletion exists only in REST (and therefore the web UI):
`DELETE /jobs/{id}` (`app/routes.py:459`), `DELETE /applications/{id}`
(line 591), `DELETE /companies/{id}` (line 331; jobs keep their rows with
`company_id` set null), `DELETE /notes/{id}` (line 658). PAT scope rules
apply by method (`tracker:write` required, `app/deps.py:108`), but no MCP
tool deletes — remote and local tool lists contain no delete tool, and
archive is the agent-facing alternative. Deletes write no event/audit and
cascade as described in §7. The web "undo" is recreation with new ids, not
restoration ([FRONTEND_ARCHITECTURE.md](FRONTEND_ARCHITECTURE.md) §6.3).

## 10. Test evidence (inspected, not executed in this slice)

`tests/test_phase3.py`: `test_quick_add_idempotency_duplicates_events_audit`
(line 73) covers replay, duplicate warnings, and event/audit rows;
`test_read_pat_403_and_pat_requires_idempotency_key` (line 117) covers scope
and missing-key rejection; `test_atomic_rollback_no_orphans` (line 130)
covers mid-transaction failure; `test_user_isolation_and_write_events`
(line 142) covers cross-user isolation and write events.
`tests/test_phase5.py`: `test_archive_excludes_and_unarchive_restores`
(line 190) covers the exclusion matrix and single event/audit on archive.
These were read as intent evidence; pass/fail belongs to the testing
document.

## 11. Summary status table

| Capability | Status |
|---|---|
| Domain model, 1:1 job↔application, ownership scoping with 404s | `VERIFIED IMPLEMENTED` |
| Deadline vs follow-up separation | `VERIFIED IMPLEMENTED` |
| Stage lifecycle | `VERIFIED IMPLEMENTED` as free-form; transition guard `NOT IMPLEMENTED` |
| Consistent `applied_at` defaulting across surfaces | `PARTIALLY IMPLEMENTED` |
| Shared service layer for REST + remote MCP | `PARTIALLY IMPLEMENTED` (plain CRUD bypasses it) |
| Quick-add atomicity, duplicate warnings, idempotent replay/409 | `VERIFIED IMPLEMENTED` |
| Events vs audit separation | `VERIFIED IMPLEMENTED`; writer coverage `PARTIALLY IMPLEMENTED` |
| Archive/unarchive + exclusion matrix | `VERIFIED IMPLEMENTED` |
| MCP hard delete | `NOT IMPLEMENTED` (by design; archive instead) |
| Production data integrity, RLS, live concurrency behaviour | `UNKNOWN / NEEDS VERIFICATION` |
