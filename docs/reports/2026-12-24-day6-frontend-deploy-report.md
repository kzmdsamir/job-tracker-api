# Day 6 Frontend Deploy Report — 2026-12-24

| Field | Value |
|---|---|
| Project | Job Tracker API |
| Frontend | https://job-tracker-api-two.vercel.app |
| Backend | https://job-tracker-api-n9h5.onrender.com |
| API docs | https://job-tracker-api-n9h5.onrender.com/docs |
| Backend version | v0.6.0 |
| Frontend stack | Next.js 15.5.9, React 19, TypeScript (`frontend/`) |
| Backend stack | FastAPI, PostgreSQL (Supabase), JWT |
| Source commit (Day 6 code) | `408f32740d957df9c3d0e053a0c55404cef7c01a` |
| Verified | 2026-12-24 evening, Asia/Dhaka |

## What was deployed

- Vercel: Next.js dashboard from repo root `frontend/`, env
  `NEXT_PUBLIC_API_URL=https://job-tracker-api-n9h5.onrender.com`.
  Login/register, stats + pipeline counts, companies CRUD, jobs CRUD,
  search/filter (text, status, company), mark applied, application
  pipeline status update and delete.
- Render: backend redeployed to v0.6.0 (Day 6 CORS for
  `https://*.vercel.app` + localhost, extra origins via `CORS_ORIGINS`).
  Existing `DATABASE_URL`, `PYTHON_VERSION`, `JWT_SECRET` preserved;
  no secret values in this report or the repo.

## Verification (live HTTP checks)

| # | Check | URL | Expected | Actual | Result |
|---|---|---|---|---|---|
| 1 | Frontend loads | `GET https://job-tracker-api-two.vercel.app/` | 200 | 200 | ✅ Pass |
| 2 | API health | `GET /health` | ok, v0.6.0 | `{"status":"ok","service":"job-tracker-api","version":"0.6.0"}` | ✅ Pass |
| 3 | DB health | `GET /health/db` | ok | `{"status":"ok","database":"ok"}` | ✅ Pass |

Earlier Day 6 verification (build env): frontend production build passed,
TypeScript check passed, backend pytest 18 passed incl. CORS test,
login screenshot checked (`day6-frontend-login.png`, local only).

## Honest limits

- Companies are global, not per-user — fix before public multi-user use.
- No rate limiting or password reset yet.
- Render free tier cold-starts after idle (first request can be slow).
- Docker build/run still untested (no Docker in build environment);
  test on Zenbook with `docker compose up --build`.
- No CV claim yet — gated on Day 7 review/polish.

## Next

Day 7: review, fix company ownership, polish README/screenshots,
then CV line only if still live and verified.
