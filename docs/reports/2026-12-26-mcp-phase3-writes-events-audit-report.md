# MCP Phase 3 — Reliable Writes, Events, and Audit Logs

Date: 2026-12-26
Issue: https://github.com/kzmdsamir/job-tracker-api/issues/8
Version: backend v0.10.0 (production verified)

## Implemented

- New tables/models: `idempotency_keys` (unique user+operation+key,
  payload hash, stored status/response), `application_events`
  (business timeline), `audit_logs` (actor/client/tool accountability).
  Events and audit logs are separate tables.
- Migration: `migrations/2026-12-26_phase3_writes_events_audit.sql`
  (idempotent, commented rollback).
- `POST /jobs/quick-add`: one transaction reuses/creates company
  (case-insensitive trimmed name), creates job + application + optional
  note + `created` event + audit log + idempotency record.
  - PAT callers must send `Idempotency-Key`; web JWT optional.
  - Same key + same payload returns the stored response
    (`idempotent_replay: true`); same key + different payload → `409`
    `idempotency_key_reused_with_different_payload`.
  - Possible duplicates (same URL, or same company + similar title)
    return `possible_duplicates[]` warnings and never block creation.
  - `applied_date` defaults in the user's stored timezone for
    applied-and-later stages when not explicitly provided.
- Stage moves, follow-up updates, notes, job updates, and quick-add
  record audit logs (`web_jwt` vs `mcp_pat`, token id/label).
  Stage/follow-up/note/creation also record application events.
  Concurrent stage changes serialize on the application row
  (`SELECT ... FOR UPDATE` on PostgreSQL).
- `GET /applications/{id}/events` (bounded, owner-only);
  `get_application_details` returns the latest 10 events.
- MCP stdio server: 10 tools total. New write tools
  `quick_add_application`, `move_application_stage`,
  `update_job_details`, `set_follow_up`, `add_application_note`.
  No delete/archive tools, no Streamable HTTP, no OAuth 2.1.
  Writes require `tracker:write`; no tool accepts `user_id`.
- Write retry rule: retry only with the exact same idempotency key;
  otherwise timeouts/gateway errors return `status: "uncertain"` with
  instructions not to claim success or blindly re-create.

## Verification (local)

- Backend + MCP test suites: **41 passed**.
  - Atomic rollback: forced mid-transaction failure leaves zero
    orphaned company/job/application/event/audit rows.
  - Idempotency replay keeps one row; different payload → `409`.
  - Repeat posting succeeds with `possible_duplicates[]`, company reused.
  - `tracker:read` PAT → `403` on quick-add, stage move, job update, note.
  - Cross-user mutation/read of events → `404`.
  - Audit logs record `actor_type="mcp_pat"` and token label; web
    actions record `web_jwt`.
  - MCP client: same-key retry, uncertain timeout without retry,
    events in application details.
- Stdio tool list verified with pinned SDK: exactly 10 tools.

## Production checklist (complete)

- [x] Run `migrations/2026-12-26_phase3_writes_events_audit.sql` on Supabase prod; verify the 3 tables exist.
- [x] Push/deploy Render v0.10.0; verify `/health` and `/health/db`.
- [x] Live smoke with temporary `tracker:read,tracker:write` PAT:
      quick-add → retry same key (count +1 only) → move stage →
      set follow-up → add note → details shows events → clean up test
      record and revoke PAT (confirm `401` after revoke).

## Production verification (2026-12-26)

- Render `/health` ok on **v0.10.0**; `/health/db` ok.
- Temporary PAT (`tracker:read` + `tracker:write`) over stdio MCP:
  exactly 10 tools listed; identity confirmed PAT auth and scopes.
- `quick_add_application` created one test record (totals 30/27/30 →
  31/28/31); retry with the same idempotency key returned
  `idempotent_replay: true` with the same IDs and no extra rows.
- `move_application_stage` (saved → applied, applied date defaulted in
  Asia/Dhaka), `update_job_details`, `set_follow_up`, and
  `add_application_note` all succeeded.
- `get_application_details` returned events `created`,
  `stage_changed`, `follow_up_set`, `note_added` and both notes.
- Test record cleaned up (notes/application/job/company deleted);
  totals restored to 30/27/30.
- Test PAT revoked; follow-up REST call returned `401` and the MCP
  identity call was rejected as expired/revoked. No credential or PAT
  stored or reported; smoke script deleted.
