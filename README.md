# Job Tracker API

FastAPI + PostgreSQL job application tracker. Week 1 CV skill project for kz.

Goal: track jobs, applications, companies, notes, status pipeline, search, stats.
Stack planned: Python, FastAPI, PostgreSQL, SQLAlchemy, Pydantic, JWT, Docker, pytest.

## Status
- Day 1 done: project setup, app structure, `/health` endpoint, requirements, env example, gitignore, health test.
- Day 2 next: PostgreSQL schema in `schema.sql`, sample data, JOIN queries, DB health check.

## Run locally
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```
Open: http://127.0.0.1:8000/health
Docs: http://127.0.0.1:8000/docs

## Test
```bash
pytest -q
```

## API planned
- `GET /health`
- `POST /auth/register`, `POST /auth/login`
- `GET/POST /jobs`, `GET/PATCH/DELETE /jobs/{id}`
- `GET/POST /applications`, status pipeline
- `GET /stats`, search/filter/pagination, CSV export

CV line only after live deploy + GitHub push.


## Day 2 - Supabase / PostgreSQL schema

Status: schema + queries + DB health code ready. Live Supabase test pending a NEW separate Supabase project (do not reuse Kazi Motors DB).

1. Create new Supabase project `job-tracker-api`.
2. SQL Editor: run `schema.sql`, then `queries.sql`.
3. Project Settings > Database > copy pooler connection string.
4. Local `.env`: `DATABASE_URL=postgresql://...` (never commit).
5. Run API, open `/health/db` -> `{"database":"ok"}`.

Tables: users, companies, jobs, applications, notes. FKs, indexes, status/salary checks.

## Day 3 + Day 4 - CRUD + JWT auth (v0.4.0)

Auth: `POST /auth/register`, `POST /auth/login`, `POST /auth/token` (Swagger form), `GET /auth/me`.
Passwords hashed with PBKDF2-HMAC-SHA256 (600k iterations, per-user salt). JWT HS256 via PyJWT.
Set a real `JWT_SECRET` env var in production (Render); without it a dev-only fallback is used with a warning.

Protected CRUD (Bearer token, jobs/applications/notes scoped to the owner):
- Companies: `POST/GET /companies`, `GET/PATCH/DELETE /companies/{id}`
- Jobs: `POST/GET /jobs`, `GET/PATCH/DELETE /jobs/{id}`; search `?q=`, filter `?company_id=`, `?status=`, pagination `?skip=&limit=`
- Applications: `POST/GET /applications`, `GET/PATCH/DELETE /applications/{id}`; filter `?status=`, search `?q=`, pagination
- Notes: `POST/GET /applications/{id}/notes`, `PATCH/DELETE /notes/{id}`
- Stats: `GET /stats` (totals, by-status pipeline, deadlines in next 7 days)

List responses: `{items, total, skip, limit}`. Swagger: `/docs` (Authorize with email+password).
Tests: `pytest -q` (SQLite in-memory, full register->CRUD->stats flow + user isolation).
