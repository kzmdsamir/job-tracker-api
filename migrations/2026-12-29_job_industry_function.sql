-- V4 (issue #20): structured Industry / Function classification for jobs.
-- Nullable + additive only: existing rows stay NULL ("Not specified" in UI).
-- No backfill, no inferred values. Idempotent: safe to re-run.
BEGIN;

ALTER TABLE jobs ADD COLUMN IF NOT EXISTS industry VARCHAR(120);
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS job_function VARCHAR(120);
CREATE INDEX IF NOT EXISTS idx_jobs_industry ON jobs (industry);
CREATE INDEX IF NOT EXISTS idx_jobs_job_function ON jobs (job_function);

COMMIT;

-- Rollback (manual, drops only these two classification columns):
-- BEGIN;
-- DROP INDEX IF EXISTS idx_jobs_job_function;
-- DROP INDEX IF EXISTS idx_jobs_industry;
-- ALTER TABLE jobs DROP COLUMN IF EXISTS job_function;
-- ALTER TABLE jobs DROP COLUMN IF EXISTS industry;
-- COMMIT;
