-- Phase 5: soft-archive for applications (no hard delete in MCP).
-- Idempotent: safe to re-run. Rollback block at bottom (manual only).
BEGIN;

ALTER TABLE applications ADD COLUMN IF NOT EXISTS archived_at TIMESTAMPTZ;
ALTER TABLE applications ADD COLUMN IF NOT EXISTS archive_reason VARCHAR(500);
CREATE INDEX IF NOT EXISTS idx_applications_archived_at
    ON applications (archived_at);

-- Archive/unarchive are business timeline events.
ALTER TABLE application_events
    DROP CONSTRAINT IF EXISTS application_events_event_type_check;
ALTER TABLE application_events
    ADD CONSTRAINT application_events_event_type_check
    CHECK (event_type IN ('created','stage_changed','follow_up_set',
                          'note_added','recruiter_replied','follow_up_sent',
                          'archived','unarchived'));

COMMIT;

-- Rollback (manual, destructive to Phase 5 archive state only):
-- BEGIN;
-- ALTER TABLE applications DROP COLUMN IF EXISTS archive_reason;
-- ALTER TABLE applications DROP COLUMN IF EXISTS archived_at;
-- COMMIT;
