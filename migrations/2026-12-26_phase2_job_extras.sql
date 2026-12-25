-- Phase 2: persist JobExtras as typed columns, follow-up dates, user timezone.
-- Idempotent: safe to re-run. Reversible via the rollback block at the bottom
-- (kept commented; run manually only after exporting the new columns).
BEGIN;

ALTER TABLE users
    ADD COLUMN IF NOT EXISTS timezone VARCHAR(64) NOT NULL DEFAULT 'Asia/Dhaka';
UPDATE users SET timezone = 'Asia/Dhaka'
WHERE timezone IS NULL OR btrim(timezone) = '';

ALTER TABLE jobs
    ADD COLUMN IF NOT EXISTS work_mode VARCHAR(16),
    ADD COLUMN IF NOT EXISTS tags JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS currency VARCHAR(3),
    ADD COLUMN IF NOT EXISTS description TEXT;

UPDATE jobs SET tags = '[]'::jsonb WHERE tags IS NULL;
ALTER TABLE jobs ALTER COLUMN tags SET DEFAULT '[]'::jsonb;
ALTER TABLE jobs ALTER COLUMN tags SET NOT NULL;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'jobs_work_mode_check'
    ) THEN
        ALTER TABLE jobs ADD CONSTRAINT jobs_work_mode_check
            CHECK (work_mode IS NULL OR work_mode IN ('remote', 'hybrid', 'onsite'));
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'jobs_currency_check'
    ) THEN
        ALTER TABLE jobs ADD CONSTRAINT jobs_currency_check
            CHECK (currency IS NULL OR length(currency) = 3);
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'jobs_tags_array_check'
    ) THEN
        ALTER TABLE jobs ADD CONSTRAINT jobs_tags_array_check
            CHECK (jsonb_typeof(tags) = 'array');
    END IF;
END $$;

ALTER TABLE applications
    ADD COLUMN IF NOT EXISTS follow_up_due_at DATE;

CREATE INDEX IF NOT EXISTS idx_jobs_work_mode ON jobs (work_mode);
CREATE INDEX IF NOT EXISTS idx_jobs_tags_gin ON jobs USING GIN (tags);
CREATE INDEX IF NOT EXISTS idx_applications_follow_up_due_at
    ON applications (follow_up_due_at);

COMMIT;

-- Rollback (manual, destructive to Phase 2 fields only):
-- BEGIN;
-- DROP INDEX IF EXISTS idx_applications_follow_up_due_at;
-- DROP INDEX IF EXISTS idx_jobs_tags_gin;
-- DROP INDEX IF EXISTS idx_jobs_work_mode;
-- ALTER TABLE applications DROP COLUMN IF EXISTS follow_up_due_at;
-- ALTER TABLE jobs DROP CONSTRAINT IF EXISTS jobs_tags_array_check;
-- ALTER TABLE jobs DROP CONSTRAINT IF EXISTS jobs_currency_check;
-- ALTER TABLE jobs DROP CONSTRAINT IF EXISTS jobs_work_mode_check;
-- ALTER TABLE jobs DROP COLUMN IF EXISTS description;
-- ALTER TABLE jobs DROP COLUMN IF EXISTS currency;
-- ALTER TABLE jobs DROP COLUMN IF EXISTS tags;
-- ALTER TABLE jobs DROP COLUMN IF EXISTS work_mode;
-- ALTER TABLE users DROP COLUMN IF EXISTS timezone;
-- COMMIT;
