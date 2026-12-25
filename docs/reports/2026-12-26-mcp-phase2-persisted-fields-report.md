# MCP Phase 2 — Persisted Job Details, Follow-ups, and Timezone

Date: 2026-12-26  
Issue: https://github.com/kzmdsamir/job-tracker-api/issues/7  
Version: backend/frontend v0.9.0

## Implemented

- Typed PostgreSQL fields, with no opaque JSONB job-extras blob:
  - `users.timezone` — IANA-validated, default `Asia/Dhaka`, exposed in
    auth/profile responses and updateable through `PATCH /auth/me`.
  - `jobs.work_mode` — `remote`, `hybrid`, or `onsite`.
  - `jobs.tags` — normalized lowercase JSONB string array with GIN index.
  - `jobs.currency` — validated 3-letter ISO code; defaults to `BDT`
    when salary is present and no currency is supplied.
  - `jobs.description` — separate from personal application notes.
  - `applications.follow_up_due_at` — separate from the employer
    deadline in `jobs.deadline`.
- REST create/patch/list/detail responses return the persisted fields.
  Jobs and applications filter by `work_mode` and `tag`; applications also
  filter/sort by follow-up date.
- `applied_at` defaults from the authenticated user's stored timezone only
  when entering `applied` without an explicit date. Explicit backdated
  entries are preserved.
- Stats report employer deadlines and personal follow-ups separately:
  due soon and overdue counts for each, computed in the user's timezone.
- Frontend edits now write work mode, tags, currency, description, and
  follow-up date directly to the API. New edits are no longer saved only
  to browser storage.
- Safe legacy sync:
  - Shows a subtle banner when unsynced `job_tracker_extras_v1` data exists.
  - Backfills only null/empty server fields; server values always win.
  - Legacy reminders become `follow_up_due_at` only when empty.
  - Legacy notes become persistent application notes only when no
    identical note already exists.
  - Marks `job_tracker_extras_v1_synced=true` only after every write
    succeeds.
  - Keeps the raw `job_tracker_extras_v1` backup intact.
- MCP remains local-first, read-only, stdio-only, and limited to the same
  five tools. No write/delete tools, Streamable HTTP, or OAuth 2.1 were
  added.
  - `search_applications` accepts `work_mode` and `tag` and returns the
    persisted fields.
  - `get_application_details` returns description, follow-up date, and
    backend notes, with untrusted-text markers.
  - `get_upcoming_deadlines` returns separate `employer_deadlines` and
    `follow_ups` sections in the user's stored timezone.
  - `get_pipeline_summary` returns separate employer/follow-up counts.

## Migration

Idempotent migration:
`migrations/2026-12-26_phase2_job_extras.sql`

It adds the typed columns, constraints, and indexes, backfills the default
timezone and empty tag arrays, and includes a commented manual rollback.
Production order is migration first, then Render backend deploy, then the
frontend deploy. This ordering prevents the new frontend sync from running
against an API that does not yet persist the fields.

## Verification

- Backend: 29 tests passed.
- MCP client: 5 tests passed.
- Frontend legacy-sync test passed, including server-value preservation
  and duplicate-note skipping.
- Frontend TypeScript check passed.
- Frontend production build passed.

## Production checklist

- [x] Run the Phase 2 migration on Supabase production and verify columns.
- [x] Deploy Render backend v0.9.0 and verify `/health` and `/health/db`.
- [x] Deploy Vercel frontend and verify the production page.
- [x] Run a live read-only MCP smoke test with a temporary PAT, revoke it,
      and confirm revoked access returns `401`.

## Production verification (2026-12-26)

- Migration ran on Supabase production; verification query returned all
  6 columns: `users.timezone`, `jobs.work_mode`, `jobs.tags`,
  `jobs.currency`, `jobs.description`, `applications.follow_up_due_at`.
- Render `/health` reports version `0.9.0` with status ok; `/health/db`
  reports database ok. Vercel frontend returns HTTP 200.
- Live stdio MCP smoke test with a temporary `tracker:read` PAT:
  - Exactly 5 read-only tools listed.
  - `get_tracker_identity`: PAT auth, `tracker:read` scope, stored
    timezone returned.
  - `get_pipeline_summary`: separate employer-deadline and follow-up
    due-soon/overdue counts, `follow_up_due_at_persisted: true`.
  - `search_applications`: items include `work_mode`, `tags`,
    `currency`, `job_deadline`, and `follow_up_due_at`.
  - `get_application_details`: persisted fields, job `description`
    key, and backend notes returned.
  - `get_upcoming_deadlines`: separate `employer_deadlines` and
    `follow_ups` sections in the stored timezone.
  - Temporary PAT revoked (HTTP 204); a follow-up REST call with the
    revoked PAT returned `401`, and the MCP identity call was rejected
    as expired/revoked. No test token remains active.
