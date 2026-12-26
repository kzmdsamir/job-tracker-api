-- Hardening: explicit employer-response + generic update event types.
-- Idempotent: safe to re-run. Run in Supabase BEFORE deploying v0.13.0.
BEGIN;
ALTER TABLE application_events
    DROP CONSTRAINT IF EXISTS application_events_event_type_check;
ALTER TABLE application_events
    ADD CONSTRAINT application_events_event_type_check
    CHECK (event_type IN ('created','stage_changed','follow_up_set',
                          'note_added','note_updated','application_updated',
                          'recruiter_replied','follow_up_sent',
                          'archived','unarchived',
                          'interview_invitation_received','offer_received',
                          'rejection_received'));
COMMIT;
