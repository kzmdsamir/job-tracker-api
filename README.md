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
