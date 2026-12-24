# Live API Test Report — 2026-12-24

## 1. Summary

| Item | Value |
|---|---|
| Service | Job Tracker API |
| Live URL | https://job-tracker-api-n9h5.onrender.com |
| Docs | https://job-tracker-api-n9h5.onrender.com/docs |
| Version tested | 0.5.0 |
| Git commit deployed | `1627473723a52e219581949aa6a2d4391900efea` (Day 5 Docker) |
| Test date | 2026-12-24, ~21:50 Asia/Dhaka |
| Tester | Muse (automated live HTTP test, throwaway account) |
| Result | **39 / 39 checks passed** |
| Total test time | 30.8 s of request time |
| Response time | avg 790 ms, min 489 ms, max 2009 ms |

**Verdict: PASS.** Auth, CRUD, search/filter, application pipeline, notes,
stats, authorization and validation all work on the live Render + Supabase
deployment. Test data was deleted after the run (see §7).

## 2. Test environment

- Host: Render free web service (Singapore), Python 3.12.7.
- Database: Supabase PostgreSQL, session pooler
  `aws-1-ap-southeast-1.pooler.supabase.com:5432`, SSL required.
- Client: HTTPS requests from Muse VM (curl), JSON bodies,
  `Authorization: Bearer <JWT>` for protected routes.
- Account: throwaway `live-test-df14de8f@example.com` with a randomly
  generated password. Password and JWT are **not** recorded in this report.
- Note: Render free tier sleeps when idle; first request after idle can
  take ~50 s. During this run the service was warm.

## 3. Scope

Covered: health, DB health, Swagger docs, register, duplicate register,
login, wrong password, current user, company CRUD + search, job CRUD +
search + company filter + status filter, application create/list/get/
patch/delete + duplicate guard, notes create/list/patch/delete, stats
before/after cleanup, unauthorized access, validation errors, 404.

Not covered: load/performance testing, CSV export (not built yet),
frontend (not built yet), Docker run (no Docker in test VM; compose file
validated by YAML parse only), password reset / email verification
(not implemented).

## 4. Results — endpoint by endpoint

| # | Check | Method | Path | Expected | Actual | Time (ms) | Result |
|---|---|---|---|---|---|---|---|
| 1 | Health | `GET` | `/health` | 200 | 200 | 650 | ✅ Pass |
| 2 | DB health | `GET` | `/health/db` | 200 | 200 | 1466 | ✅ Pass |
| 3 | Docs | `GET` | `/docs` | 200 | 200 | 1144 | ✅ Pass |
| 4 | Unauthorized jobs | `GET` | `/jobs` | 401 | 401 | 656 | ✅ Pass |
| 5 | Validation register short pw | `POST` | `/auth/register` | 422 | 422 | 703 | ✅ Pass |
| 6 | Register | `POST` | `/auth/register` | 201 | 201 | 1752 | ✅ Pass |
| 7 | Duplicate register | `POST` | `/auth/register` | 409 | 409 | 693 | ✅ Pass |
| 8 | Login | `POST` | `/auth/login` | 200 | 200 | 2009 | ✅ Pass |
| 9 | Wrong password | `POST` | `/auth/login` | 401 | 401 | 1747 | ✅ Pass |
| 10 | Me | `GET` | `/auth/me` | 200 | 200 | 600 | ✅ Pass |
| 11 | Create company | `POST` | `/companies` | 201 | 201 | 608 | ✅ Pass |
| 12 | List companies search | `GET` | `/companies?q=LiveTest%20Co%20df14de8f` | 200 | 200 | 634 | ✅ Pass |
| 13 | Get company | `GET` | `/companies/1` | 200 | 200 | 711 | ✅ Pass |
| 14 | Patch company | `PATCH` | `/companies/1` | 200 | 200 | 670 | ✅ Pass |
| 15 | Validation job salary | `POST` | `/jobs` | 422 | 422 | 597 | ✅ Pass |
| 16 | Create job | `POST` | `/jobs` | 201 | 201 | 1062 | ✅ Pass |
| 17 | Create job 2 | `POST` | `/jobs` | 201 | 201 | 636 | ✅ Pass |
| 18 | List jobs | `GET` | `/jobs?limit=10` | 200 | 200 | 718 | ✅ Pass |
| 19 | Search jobs | `GET` | `/jobs?q=Backend%20Developer%20df14de8f` | 200 | 200 | 602 | ✅ Pass |
| 20 | Filter jobs company | `GET` | `/jobs?company_id=1` | 200 | 200 | 698 | ✅ Pass |
| 21 | Get job | `GET` | `/jobs/1` | 200 | 200 | 652 | ✅ Pass |
| 22 | Patch job | `PATCH` | `/jobs/1` | 200 | 200 | 618 | ✅ Pass |
| 23 | Create application | `POST` | `/applications` | 201 | 201 | 575 | ✅ Pass |
| 24 | Duplicate application | `POST` | `/applications` | 409 | 409 | 744 | ✅ Pass |
| 25 | List applications | `GET` | `/applications?status=applied` | 200 | 200 | 613 | ✅ Pass |
| 26 | Filter jobs status | `GET` | `/jobs?status=applied` | 200 | 200 | 905 | ✅ Pass |
| 27 | Get application | `GET` | `/applications/1` | 200 | 200 | 719 | ✅ Pass |
| 28 | Patch application interview | `PATCH` | `/applications/1` | 200 | 200 | 675 | ✅ Pass |
| 29 | Create note | `POST` | `/applications/1/notes` | 201 | 201 | 728 | ✅ Pass |
| 30 | List notes | `GET` | `/applications/1/notes` | 200 | 200 | 644 | ✅ Pass |
| 31 | Patch note | `PATCH` | `/notes/1` | 200 | 200 | 592 | ✅ Pass |
| 32 | Stats | `GET` | `/stats` | 200 | 200 | 664 | ✅ Pass |
| 33 | Not found job | `GET` | `/jobs/999999999` | 404 | 404 | 683 | ✅ Pass |
| 34 | Delete note | `DELETE` | `/notes/1` | 204 | 204 | 673 | ✅ Pass |
| 35 | Delete application | `DELETE` | `/applications/1` | 204 | 204 | 652 | ✅ Pass |
| 36 | Delete job | `DELETE` | `/jobs/1` | 204 | 204 | 489 | ✅ Pass |
| 37 | Delete job2 | `DELETE` | `/jobs/2` | 204 | 204 | 501 | ✅ Pass |
| 38 | Delete company | `DELETE` | `/companies/1` | 204 | 204 | 663 | ✅ Pass |
| 39 | Stats after cleanup | `GET` | `/stats` | 200 | 200 | 652 | ✅ Pass |

## 5. Evidence (selected responses)

Health:

```json
{"status": "ok", "service": "job-tracker-api", "version": "0.5.0"}
```

Database health:

```json
{"status": "ok", "database": "ok"}
```

Unauthorized access to protected route:

```json
GET /jobs  ->  401  {"detail": "Not authenticated"}
```

Validation (salary_max < salary_min):

```json
POST /jobs  ->  422  "salary_max must be >= salary_min"
```

Search returned exactly the matching job with its company embedded
(`total: 1`). Application list embedded job + company. Stats before
cleanup:

```json
{"total_jobs": 2, "total_companies": 1, "total_applications": 1,
 "by_status": {"saved": 0, "applied": 0, "screening": 0, "interview": 1,
               "offer": 0, "rejected": 0, "accepted": 0},
 "upcoming_deadlines_7d": 1}
```

Stats after cleanup: all totals `0`, confirming deletes removed the
test company, jobs, application and note.

## 6. Behaviour verified

- **Auth:** register returns 201 + JWT; duplicate email 409; login 200;
  wrong password 401; `/auth/me` returns the token owner; no token 401.
- **Passwords:** PBKDF2-HMAC-SHA256 hashed (600k iterations, per-user
  salt); plaintext never stored or returned.
- **User isolation:** jobs/applications/notes are scoped to the owner
  (also covered by local pytest suite, 17 tests).
- **CRUD:** create 201, read/list 200, patch 200, delete 204 for
  companies, jobs, applications, notes.
- **Search/filter/pagination:** `?q=`, `?company_id=`, `?status=`,
  `?skip=&limit=`; list shape `{items, total, skip, limit}`.
- **Pipeline:** application status moved `applied -> interview`;
  duplicate application for same job rejected 409.
- **Validation:** short password 422, invalid salary range 422,
  unknown job id 404.

## 7. Cleanup

Deleted in order: note, application, both jobs, company — each 204.
Final `/stats` all zero. The throwaway user row remains because there
is no user-delete endpoint; it holds no jobs and its random password
was discarded. An earlier aborted run also left one empty throwaway
user. Neither affects real data.

## 8. Known limits / risks

1. **Companies are global, not per-user.** Any logged-in user can see,
   edit or delete any company; `total_companies` in stats is global.
   Fix before multi-user/public use: add `user_id` to companies.
2. **No rate limiting** on login/register yet.
3. **No password reset / email verification.**
4. **Render free tier cold start** (~50 s after idle) and Supabase free
   tier limits apply.
5. **Docker image not run-tested** in the build VM (no Docker there);
   test `docker compose up --build` on a machine with Docker.
6. JWT expiry/refresh policy is basic (single access token).

## 9. Conclusion

Day 1–5 deliverable is live and functionally verified end to end:
FastAPI + PostgreSQL (Supabase) + JWT auth + CRUD + search/filter +
stats + Docker files, deployed on Render, source on GitHub
(https://github.com/kzmdsamir/job-tracker-api).

Next: Day 6 frontend dashboard, Day 7 review + CV line, then CI.
