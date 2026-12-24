-- Day 7 migration: companies per-user isolation. Run once in Supabase SQL Editor BEFORE deploying v0.7.0.
-- Existing company rows are assigned to the user who owns a job referencing them; orphan companies to earliest user.
BEGIN;
ALTER TABLE companies ADD COLUMN IF NOT EXISTS user_id BIGINT REFERENCES users(id) ON DELETE CASCADE;
UPDATE companies c SET user_id = j.user_id FROM jobs j WHERE j.company_id=c.id AND c.user_id IS NULL;
UPDATE companies SET user_id=(SELECT MIN(id) FROM users) WHERE user_id IS NULL;
ALTER TABLE companies ALTER COLUMN user_id SET NOT NULL;
ALTER TABLE companies DROP CONSTRAINT IF EXISTS companies_name_location_key;
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='companies_user_name_location_key') THEN
    ALTER TABLE companies ADD CONSTRAINT companies_user_name_location_key UNIQUE(user_id,name,location);
  END IF;
END $$;
CREATE INDEX IF NOT EXISTS idx_companies_user_id ON companies(user_id);
COMMIT;
