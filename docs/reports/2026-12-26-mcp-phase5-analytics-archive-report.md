# MCP Phase 5 — analytics, resources/prompts, soft-archive, daily triage

Date: 2026-12-26. Status: **done in production v0.12.0, live smoke passed 2026-12-26**. Counts only
in this report; no private data.

## What shipped in code (v0.12.0)

- `app/services/analytics_service.py`: event-backed analytics strictly
  from persisted `applications`/`jobs`/`application_events`, user-scoped,
  user timezone. Funnel counts, exact numerator/denominator conversion
  ratios (`insufficient_data` on zero denominator), ghosting/stale
  detector (applied, no recruiter reply/note/stage change in
  `>= stale_days`, oldest first), 8-week velocity, median days to first
  response (`null` when no data), work-mode + top-8-tag breakdowns.
  Archived rows excluded from active metrics, `archived_count` separate.
- REST: `GET /analytics/overview?window_days=30|90|all`,
  `GET /analytics/daily-triage` (overdue/upcoming deadlines 0–7d,
  follow-ups 0–3d, stale, top-5 recommended actions, markdown digest),
  `POST /applications/{id}/archive`, `POST /applications/{id}/unarchive`,
  `include_archived` on application/job lists.
- Soft-archive: `applications.archived_at` + `archive_reason`
  (migration `2026-12-26_phase5_archive_analytics.sql`, idempotent,
  event types `archived`/`unarchived`). No hard delete in MCP.
- MCP (remote `/mcp` + local stdio, SDK v2 `MCPServer`, shared
  services): 12 tools (added `get_pipeline_analytics` read,
  `archive_application` write), 3 resources
  (`jobtracker://pipeline/summary`, `jobtracker://deadlines/upcoming`,
  `jobtracker://analytics/overview`), 3 prompts (`daily_triage`
  read-only approval-first, `prep_followup`, `interview_prep`).
  Job text is untrusted in resources/prompts. Remote static-resource
  reads are authenticated per request at the HTTP guard (this SDK
  cannot inject Context into static resource handlers); identity comes
  only from the verified OAuth token, no global/session user.
- Frontend: Analytics view (headline cards with `X/Y`, CSS funnel,
  velocity bars, work-mode, clickable stale list; light/dark custom
  CSS), Archive/Unarchive row actions, Show archived toggles, mobile
  bottom nav 4 items + Analytics header link.

## Tests

- Backend: **48 passed** (6 new Phase 5: exact event fixtures for
  conversions/ghosting/median/work-mode/tags, zero-application
  insufficient_data, archive exclusion + unarchive restore, daily
  triage + read-PAT 403 on archive, remote tools/resources/prompts,
  read-scope resource read + archive 403 with rejected audit).
- Stdio client: **10 passed** (2 new Phase 5).
- Frontend: `tsc --noEmit`, unit test, production build passed.
  Local visual check (throwaway data): Analytics light + dark rendered
  correctly; mobile bottom nav = 4 items.

## Production verification (2026-12-26)

- Supabase migration `2026-12-26_phase5_archive_analytics.sql` run;
  Render `/health` v0.12.0, `/health/db` ok; frontend HTTP 200,
  deployed bundle contains Analytics/Show archived and dark-theme CSS
  (light/dark visual check was done locally pre-deploy).
- Live smoke (throwaway account, counts only, tokens/clients revoked,
  script deleted): seeded 3 applications (1 screening, 1 stale,
  1 fresh). `GET /analytics/overview` with read PAT: cohort 3,
  response rate `1/3`, stale 1. `GET /analytics/daily-triage`:
  upcoming deadlines 1, overdue follow-ups 1, stale 1,
  recommended actions 3, markdown digest present.
  Read-PAT archive attempt: 403.
- Remote MCP OAuth read scope: tools/list 12 (no delete),
  `get_pipeline_analytics` cohort 3, resources/list + read all 3,
  prompts/list + get all 3 (`daily_triage` READ-ONLY, untrusted-text
  guard present), read-scope `archive_application`: 403.
- Write scope archive: cohort 3→2, archived 1, stale 1→0;
  REST unarchive restored cohort 3, archived 0, stale 1.
  Client revoke 204 ×2, subsequent MCP call 401, PAT revoked.
- Issue #10 ticked and closed after this smoke.
