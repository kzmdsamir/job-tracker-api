# Analytics Architecture

> Scope: `app/services/analytics_service.py`, its REST and MCP surfaces, and
> how the frontend renders the result. Companion diagram:
> [11-analytics-data-flow.mmd](diagrams/11-analytics-data-flow.mmd).
> Related: [DOMAIN_AND_WORKFLOWS.md](DOMAIN_AND_WORKFLOWS.md),
> [FRONTEND_ARCHITECTURE.md](FRONTEND_ARCHITECTURE.md).
>
> Verification taxonomy (verbatim): `VERIFIED IMPLEMENTED`,
> `PARTIALLY IMPLEMENTED`, `NOT IMPLEMENTED`, `CONFIGURED BUT UNVERIFIED`,
> `PRODUCTION VERIFIED`, `UNKNOWN / NEEDS VERIFICATION`. Nothing here is
> marked `PRODUCTION VERIFIED`: this slice traced source and test code; it
> did not run the suite or probe a deployment.

## 1. Verdict

Analytics is a **read-only, in-Python computation** over one user's persisted
`applications`, `jobs`, and `application_events`. It writes nothing, caches
nothing, and fabricates nothing: every ratio carries its exact
numerator/denominator and reports `insufficient_data` instead of dividing by
zero (`app/services/analytics_service.py:33`). That honesty is real, but it
rests on an event history that is only partially written — web-UI creation
records no `created` event, and two event types the metrics read
(`recruiter_replied`, `follow_up_sent`) have no writer anywhere in the
codebase. The service compensates with current status and `applied_at`, so
headline conversions stay meaningful while median reply time and staleness
quietly undercount.

| Feature | Status | Evidence |
|---|---|---|
| `GET /analytics/overview` (30/90/all, stale threshold) | `VERIFIED IMPLEMENTED` | Route `app/routes.py:686`; window parsing `app/routes.py:677`; service `app/services/analytics_service.py:130` |
| `GET /analytics/daily-triage` | `VERIFIED IMPLEMENTED` | Route `app/routes.py:700`; service `app/services/analytics_service.py:297` |
| MCP `get_pipeline_analytics(window_days=30, stale_days=14)` | `VERIFIED IMPLEMENTED` | Remote `app/mcp_remote.py:293`; local stdio `mcp_server/server.py:146` delegating to REST via `mcp_server/client.py:567` |
| MCP resource `jobtracker://analytics/overview` | `VERIFIED IMPLEMENTED` | Remote payload builder `app/mcp_remote.py:382` (fixed 30-day window, line 388); local `mcp_server/server.py:178` |
| Event-backed funnel/conversions/response rate | `PARTIALLY IMPLEMENTED` | Reached-stage logic `app/services/analytics_service.py:78` is sound, but event writers are incomplete (§9) and the funnel bars are current-stage counts (§4.2) |
| Stale detection | `VERIFIED IMPLEMENTED` as coded; "ghosting" is `NOT IMPLEMENTED` as a distinct concept | `app/services/analytics_service.py:97`; the word ghosted appears only as frontend copy (`frontend/components/AnalyticsView.tsx:94`) |
| Weekly velocity, median reply, work-mode/tag breakdowns | `VERIFIED IMPLEMENTED` with the caveats in §5–§7 | `app/services/analytics_service.py:192`, `:208`, `:222` |
| Scheduled/pushed daily triage | `NOT IMPLEMENTED` in this repo | The endpoint docstring says "for external schedulers" (`app/routes.py:706`); no scheduler, cron, or notification code exists in `app/`, `frontend/`, or `mcp_server/` |
| Analytics caching/materialisation | `NOT IMPLEMENTED` | Every call reloads all rows (§2) |

## 2. Surfaces and data loading

Three surfaces share one implementation:

- **REST**: `GET /analytics/overview?window_days=30|90|all&stale_days=14`
  (`app/routes.py:686`). `window_days` is parsed from a string so `all` is
  legal; anything else is HTTP 422 (`app/routes.py:677`). `stale_days` is
  bounded 1–365 by the query declaration (`app/routes.py:689`).
  `GET /analytics/daily-triage?stale_days=14` (`app/routes.py:700`). Both
  depend on `get_current_user`, which resolves through `get_auth_context`
  (`app/deps.py:140`): a web JWT, or a PAT — and PAT scope is enforced by
  method, so a `tracker:read` PAT can read analytics while a write-only
  scope set cannot (`app/deps.py:108`). Service errors are translated to
  HTTP by `_service_call` (`app/routes.py:95`) for overview; daily-triage
  calls the service directly (`app/routes.py:707`).
- **Remote MCP**: tool `get_pipeline_analytics`
  (`app/mcp_remote.py:293`) calls the service in-process; the
  `daily_triage` prompt (`app/mcp_remote.py:342`) calls
  `get_daily_triage` and formats it via prompt templates. The analytics
  resource returns a fixed `window_days=30` overview
  (`app/mcp_remote.py:388`).
- **Local stdio MCP**: `get_pipeline_analytics`
  (`mcp_server/server.py:146`) and the resource
  (`mcp_server/server.py:178`) go through `JobTrackerClient` HTTP calls to
  the REST endpoints (`mcp_server/client.py:567`, `:576` for triage). The
  local client does no analytics maths of its own.
- **Frontend**: `AnalyticsView` reads the REST overview only
  (`frontend/components/AnalyticsView.tsx:33`); there is no daily-triage UI.

`_load` (`app/services/analytics_service.py:59`) fetches **all** of the
user's applications (joined to job and company, ownership via
`Job.user_id == user.id`, line 64) and **all** of the user's
`application_events` (`ApplicationEvent.user_id == user.id`, line 69),
ordered deterministically, then groups events by application in Python.
There is no SQL aggregation, no window pushdown, and no pagination: cost is
linear in the user's total history on every call, including for a 30-day
window. Correct at personal-tracker scale; the first thing to revisit if
accounts grow.

## 3. Core definitions

All formulas below are exact transcriptions of the code.

### 3.1 Today, timezone, cohort date

- `today = svc.today_for_user(user, now)`
  (`app/services/analytics_service.py:138`), which converts the current UTC
  instant into `user.timezone` (falling back to `Asia/Dhaka` for a missing
  or invalid zone, `app/services/tracker_service.py:84`) and takes the date
  (`app/services/tracker_service.py:91`). The user's timezone defaults to
  `Asia/Dhaka` (`app/models.py:38`) and is IANA-validated on write
  (`app/schemas.py:26`).
- **Cohort date** (`_cohort_date`, `app/services/analytics_service.py:50`):
  `applied_at` if set, otherwise the `created_at` instant converted to the
  user's timezone. `applied_at`, `jobs.deadline`, and
  `applications.follow_up_due_at` are plain `Date` columns with no timezone
  (`app/models.py:100`, `:149`); only timestamps are converted. Naive
  timestamps are assumed UTC before conversion (lines 45–47, 54–56).
- **Event date** (`_event_date`, line 43): `occurred_at` converted to the
  user's timezone, naive assumed UTC.

### 3.2 Cohort, active, archived

From `get_pipeline_analytics` (`app/services/analytics_service.py:130`):

- `window_days` must be 30, 90, or `None` (all); anything else raises
  `ServiceError(422)` (line 135). `stale_days` is clamped to 1–365
  (line 137) — note the REST layer already bounds it, but direct service/MCP
  callers get clamping instead of an error.
- `archived_count` = applications with `archived_at` set, **all-time**,
  regardless of window (line 140).
- `active` = `archived_at is None` (line 141). Archived applications are
  excluded from every active metric below, including retroactively: archiving
  an application removes it from historical velocity and conversions, not
  just from "current" counts.
- `cohort` = active applications whose cohort date is on/after
  `window_start = today - (window_days - 1)` (lines 146–147), i.e. an
  inclusive window of exactly `window_days` calendar days ending today.
  There is **no upper bound**: a future `applied_at` is included in the
  cohort (and in conversions/breakdowns) even though it cannot appear in
  velocity or staleness yet. For `all`, cohort = active (line 142).

### 3.3 Reached stages and responded

- Stage order for "at least" comparisons: saved 0, applied 1, screening 2,
  interview 3, offer 4, accepted 5 (`STAGE_ORDER`, line 25). `rejected` has
  no ordinal and maps to −1 in comparisons (line 160).
- **Reached set** (`_reached_stages`, line 78) = {current status} ∪
  {every event's `from_stage` and `to_stage`} ∪ {`applied` if `applied_at`
  is set}. History is therefore reconstructed from three sources, and a
  skipped stage still counts as reached through the ordinal comparison: an
  application created directly at `interview` counts as having reached
  applied and screening (lines 157–161).
- **Responded** (`_responded`, line 90) = reached set intersects
  `PAST_APPLIED = {screening, interview, offer, accepted, rejected}`
  (line 29), or any event has type `recruiter_replied` (line 94). A
  rejection counts as a response. But a currently-`rejected` application
  with no `applied_at` and no events never enters the applied cohort, so it
  contributes to neither numerator nor denominator (§4.3).

### 3.4 Ratio shape

`_ratio(n, d)` (line 33) returns
`{numerator, denominator, rate, display, status}` where
`rate = round(n/d, 4)` or `None` when `d = 0`, `display = "n/d"`, and
`status = "ok"` or `"insufficient_data"`. No metric ever emits a bare
percentage without its counts.

## 4. Overview metrics — exact formulas

Response assembly: `app/services/analytics_service.py:253`.

### 4.1 Counts

- `cohort_size = len(cohort)`, `applied_cohort_size` = cohort members that
  reached at least `applied` (lines 163, 260–261).
- `archived_count` as in §3.2. `window_days` echoes `30`, `90`, or `"all"`;
  `window_start` is null for all-time (lines 257–258). `today`, `timezone`
  (raw stored string, or `Asia/Dhaka` if falsy — an invalid stored zone is
  echoed even though computation fell back, line 256), `stale_days`
  (clamped), and `generated_at` (real UTC now, line 254 — it ignores the
  injectable `now` used for `today`, so the two can disagree in tests) are
  included for provenance.

### 4.2 `by_stage` and `funnel` — current stage, not reached

`by_stage` counts cohort members by **current** status across all seven
statuses (lines 149–151). `funnel` is the same counts as an ordered list
saved→applied→screening→interview→offer→accepted→rejected (lines 264–268).
These are snapshot counts: an application that reached interview and was
then rejected appears under `rejected`, not `interview`. The frontend bars
render `by_stage` for applied→accepted
(`frontend/components/AnalyticsView.tsx:127`), so the visual "funnel" is not
the conversion funnel of §4.3 and need not narrow monotonically.

### 4.3 Conversions and response rate

Denominators are nested reached-cohorts (lines 163–165): applied cohort,
screening cohort (reached ≥ screening), interview cohort (reached ≥
interview). Then (lines 166–186):

- `applied_to_screening` = |applied cohort ∩ reached ≥ screening| / |applied cohort|
- `screening_to_interview` = |screening cohort ∩ reached ≥ interview| / |screening cohort|
- `interview_to_offer` = |interview cohort ∩ reached ≥ offer| / |interview cohort|
- `overall_response_rate` = |applied cohort ∩ responded| / |applied cohort|,
  also duplicated at top level (line 270).

Because reached-ness is ordinal, `applied_to_screening`'s numerator equals
the screening cohort size whenever every screening-reached application also
reached applied — which is always true by ordinal construction. There is no
`offer_to_accepted` or rejection-rate metric.

### 4.4 Stale applications

`_stale_applications` (`app/services/analytics_service.py:97`), called with
**all active** applications, not the window cohort (lines 188–190) — stale
is window-independent:

- Candidates: `archived_at is None` and current status exactly `applied`
  (line 104). Screening-or-later applications can never be stale, however
  long they sit.
- `last_activity` starts at the cohort date and advances to the latest event
  date among `QUALIFYING_ACTIVITY = {recruiter_replied, note_added,
  stage_changed}` (lines 30, 106–109). Notably `created`, `follow_up_set`,
  `follow_up_sent`, `archived`, and `unarchived` do **not** reset staleness,
  while adding your own note does.
- `days_stale = (today - last_activity).days`; stale iff
  `days_stale >= stale_days` (lines 110–111) — exactly 14 counts at the
  default, despite the frontend's ">14d" label.
- Items carry application/job ids, title, company, stage, applied date, last
  activity date, `days_stale`, `next_step`, `follow_up_due_at`, and
  `untrusted_text_fields: ["title", "next_step"]` (lines 113–125). Sorted by
  `days_stale` descending, then application id (line 126); the list is
  capped at 50 while `stale_total` reports the full count (line 127).

### 4.5 Weekly velocity

Lines 192–206: the last 8 Monday-start weeks in the user's timezone,
including the current partial week. Each bucket counts **active**
applications with `applied_at` inside that Monday–Sunday span. Differences
from the cohort definition: archived applications are excluded
retroactively, the `created_at` fallback is not used (no `applied_at`, no
count), and the selected `window_days` has no effect.

### 4.6 Median days to first response

Lines 208–220: for cohort members with `applied_at` set, find the earliest
`stage_changed` event whose `to_stage ∈ PAST_APPLIED` and whose event date
is on/after `applied_at`; the sample is that delta in whole days.
`median_days_to_first_response = statistics.median(samples)` (so `.5` values
are possible), with `median_sample_size` and `median_status`
(`ok`/`insufficient_data`) alongside (lines 274–276). Excluded by
construction: `recruiter_replied` events (a reply that doesn't move stage
never counts), applications created directly past applied via quick-add
(their `created` event is not a `stage_changed`), applications whose stage
was set at REST creation, and negative deltas from backdated events.

### 4.7 Work-mode and tag breakdowns

`breakdown` (lines 222–241) buckets the **applied cohort** and reports
`{key, count, responded, response_rate}` per bucket, where responded uses
§3.3. Work mode uses fixed keys `remote, hybrid, onsite, unknown` (null
work mode → `unknown`), always emitting all four rows including zero counts
(lines 243–246); the frontend hides zero rows
(`frontend/components/AnalyticsView.tsx:171`). Tags use the top 8 tags by
frequency in the applied cohort (`Counter.most_common(8)`, lines 247–251);
an application with multiple tags is counted once per tag, so tag counts
can sum above the applied cohort. Tag keys are used as stored — schemas
lowercase tags on write (`app/schemas.py:35`), but analytics does not
re-normalise, so legacy/direct-DB case variants would split buckets. The
frontend renders tag counts only, not their response rates
(`frontend/components/AnalyticsView.tsx:183`).

### 4.8 Methodology and untrusted text

Every overview carries a `methodology` string restating the cohort and
archived rules (lines 279–285) and
`untrusted_text_fields: ["stale_applications[].title",
"stale_applications[].next_step"]` (lines 286–287). Titles and next steps
are user/employer text and must be treated as data, never instructions —
the module docstring states this explicitly (lines 1–9).

## 5. Daily triage

`get_daily_triage` (`app/services/analytics_service.py:297`) is a read-only
digest builder; nothing in the repo schedules or sends it (§1).

Inputs: `svc.get_upcoming_deadlines(days_ahead=7, include_overdue=True,
limit=50)` for employer deadlines and follow-ups (lines 303–307), a second
call with `days_ahead=3` for follow-ups (lines 311–313), and the stale list
over active applications (lines 317–321). Deadline semantics come from
`tracker_service.get_upcoming_deadlines`
(`app/services/tracker_service.py:411`): employer deadlines are
`jobs.deadline` for jobs with no application or a non-archived application,
with **no status filter** (a rejected application's job deadline still
appears); follow-ups are `applications.follow_up_due_at` excluding archived
and rejected/accepted. Each section is truncated to the limit after merging
overdue+upcoming (`app/services/analytics_service.py` relies on
`app/services/tracker_service.py:491`), and triage returns the truncated
lists without totals — truncation is silent to the consumer.

Recommended actions (lines 323–352) are built with fixed priorities:
1 = overdue follow-up, 2 = overdue employer deadline, 3 = employer deadline
within 0–2 days, 4 = follow-up within 0–3 days, 5 = stale application.
Sorted by (priority, due date, application id) and cut to the top 5. The
same application can generate several actions (e.g. overdue follow-up and
stale); there is no de-duplication.

`markdown_digest` (lines 354–375) lists the five section counts, the top
actions, and a read-only/untrusted-text footer. Title/company text is
sanitised by `_clean_digest_text` (line 291): whitespace collapsed,
`[`/`]`/backtick replaced, truncated to 90 characters. The structured
response (lines 377–391) returns `generated_at`, `today`, `timezone`,
`stale_days`, the four deadline/follow-up lists, stale items/total,
`recommended_actions`, `markdown_digest`, and
`untrusted_text_fields: ["*.title", "*.next_step"]`.

## 6. Where the numbers can mislead

1. **Incomplete event history.** `created` events are written only by
   quick-add (`app/services/tracker_service.py:626`). The web UI creates
   applications via `POST /applications` (`app/routes.py:474`), which writes
   no event and no audit row; import/duplicate/restore take the same path.
   Reached-stage maths survives via current status + `applied_at`, but
   median reply time (§4.6) and stale last-activity (§4.4) have no event to
   read for those applications until a later stage change or note.
2. **Dead event types.** `recruiter_replied` and `follow_up_sent` are legal
   per the check constraint (`app/models.py:229`) and are read by analytics
   (lines 30, 94), but no code path writes them. Response rate therefore
   only ever moves on stage progression, and a recruiter reply recorded as
   a note resets staleness (via `note_added`) without counting as a
   response. Status: `PARTIALLY IMPLEMENTED`.
3. **Archiving rewrites history.** Because archived rows leave every active
   metric (§3.2), archiving old rejected applications raises historical
   response/conversion rates and lowers past velocity. `archived_count` is
   the only trace in the payload.
4. **Future-dated applications** enter the cohort and conversions
   immediately (§3.2); a future `applied_at` also cannot be stale and is
   absent from velocity until its week arrives.
5. **Two response rates.** The pipeline KPI strip recomputes response rate
   from current stages with a different denominator
   (`frontend/components/KpiStrip.tsx:10`); see
   [FRONTEND_ARCHITECTURE.md](FRONTEND_ARCHITECTURE.md) §8.
6. **Snapshot funnel.** `by_stage`/`funnel` are current-stage counts (§4.2),
   not reached counts, despite the frontend heading "Conversion funnel".
7. **Stale ≠ ghosted, and stale is narrow.** Only `applied`-stage
   applications qualify, own notes reset the clock, and follow-up scheduling
   does not (§4.4). "Ghosted" is frontend copy, not a computed state.
8. **Silent truncation.** Stale list caps at 50 (total is reported);
   triage deadline/follow-up lists cap at 50 per section with no total
   (§5). Tag breakdown caps at 8 tags (§4.7).

## 7. Test evidence (inspected, not executed in this slice)

`tests/test_phase5.py` contains the analytics fixtures:
`test_analytics_exact_event_fixtures` (line 135) asserts exact cohort size,
`by_stage`, conversion displays/rates (`2/5`, `1/2`, `0/1`, response `3/5`),
stale total and `days_stale`, median and sample size, 8 velocity buckets,
and work-mode/tag breakdowns, plus `window_days=all` acceptance and
`window_days=7` rejection; `test_analytics_zero_applications_insufficient_data`
(line 177) asserts null rates with `insufficient_data`;
`test_archive_excludes_and_unarchive_restores` (line 190) asserts archived
exclusion from overview, lists, and stats and restoration on unarchive;
`test_daily_triage_and_read_pat_scope` (line 241) asserts triage sections,
digest content, and read-PAT access with write rejection;
`test_remote_mcp_analytics_resources_prompts` (line 317) asserts the MCP
tool/resource/prompt surface; `test_remote_read_scope_can_read_resources_but_not_archive`
(line 381) asserts read-scope resource access and archive rejection with a
rejected audit row. Local-client analytics delegation is covered in
`mcp_server/tests/test_client.py:281`. These tests were read as evidence of
intended behaviour; this document does not claim they pass — running them
belongs to the testing document.

## 8. Summary status table

| Capability | Status |
|---|---|
| Overview endpoint + MCP tool/resource, exact ratios, insufficient-data handling | `VERIFIED IMPLEMENTED` |
| Cohort/window/timezone rules as coded | `VERIFIED IMPLEMENTED` |
| Conversions/response rate grounded in events + current status | `PARTIALLY IMPLEMENTED` (incomplete writers, dead `recruiter_replied`) |
| Funnel as reached-stage visualisation | `PARTIALLY IMPLEMENTED` (API funnel and UI bars are current-stage) |
| Stale detection | `VERIFIED IMPLEMENTED`; ghosting classification `NOT IMPLEMENTED` |
| Velocity / median / breakdowns | `VERIFIED IMPLEMENTED` with §4.5–§4.7 caveats |
| Daily triage digest | `VERIFIED IMPLEMENTED`; scheduling/delivery `NOT IMPLEMENTED` in repo |
| Deployed analytics behaviour and data quality in production | `UNKNOWN / NEEDS VERIFICATION` |
