# Day 7 Review Report — 2026-12-24

## Fixed
- Companies per-user isolation: `companies.user_id` FK cascade, unique `(user_id,name,location)`, all company routes + job company_id validation + stats scoped to owner. Same company name allowed for different users. Migration: `migrations/2026-12-24_companies_per_user.sql` (assigns existing rows via referencing job owner, orphans to earliest user). **Must run in Supabase before Render redeploy v0.7.0, otherwise live API will error on companies/stats.**
- Basic auth rate limit: in-memory 20/min/IP on register/login/token, 429 + Retry-After, env `AUTH_RATE_LIMIT`/`AUTH_RATE_WINDOW_SECONDS`. Limit: single instance, resets on restart, not distributed.
- Version v0.7.0.

## Security review
PBKDF2 600k salted, JWT HS256 expiry, JWT_SECRET env in production (dev fallback warning only), per-user isolation, Pydantic validation, CORS restricted, no secrets in repo, DB health returns category only. Remaining: no password reset/email verify, no refresh/revocation, rate limit not distributed, companies migration pending live.

## Tests
Pytest 20 passed incl. company isolation + rate limit. Frontend build checked separately.

## Honest skill status
PostgreSQL/FastAPI/Next.js: project proof live. Docker: files written, build/run untested — no Docker skill claim.

## CV line (one line)
Built and deployed Job Tracker (Next.js + FastAPI + PostgreSQL on Supabase/Render/Vercel) with JWT auth, per-user CRUD, search/pagination and pipeline stats — https://job-tracker-api-two.vercel.app
