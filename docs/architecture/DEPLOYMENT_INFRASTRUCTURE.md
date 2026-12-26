# Deployment & Infrastructure

> Grounded strictly in config files present in the repo, inspected
> 2026-12-26. **Environment variable names only** — no values, secrets, DSNs
> or PII. Anything about live hosting that the repo cannot prove is marked
> `CONFIGURED BUT UNVERIFIED` or `UNKNOWN / NEEDS VERIFICATION`.
> See also [SYSTEM_OVERVIEW.md](SYSTEM_OVERVIEW.md) and
> [diagrams/12-deployment-infrastructure.mmd](diagrams/12-deployment-infrastructure.mmd).

## Hosting topology (as evidenced)

| Piece | Evidence in repo | Status |
|---|---|---|
| Backend on Render | Default public base URL host `job-tracker-api-n9h5.onrender.com` hard-coded as fallback in `app/config.py:11`, `mcp_server/client.py:132`, `frontend/lib/api.ts:1`; `.env.example` comments name Render | `CONFIGURED BUT UNVERIFIED` (no `render.yaml` in repo) |
| Frontend on Vercel | Default frontend base URL host `job-tracker-api-two.vercel.app` in `app/config.py:12`; `.env.example` comments name Vercel | `CONFIGURED BUT UNVERIFIED` (no `vercel.json` in repo) |
| Database on Supabase PostgreSQL | `.env.example` instructs a Supabase pooler connection string; `app/database.py` normalises Postgres URLs and defaults `sslmode=require`; migrations are plain SQL files | `CONFIGURED BUT UNVERIFIED`; live schema/RLS `UNKNOWN / NEEDS VERIFICATION` |
| Local dev stack | `docker-compose.yml`: `postgres:16-alpine` + app built from `Dockerfile`, `schema.sql` mounted as first-init script | `VERIFIED IMPLEMENTED` (config); **not built/run in this audit** |
| Local MCP (stdio) | Runs on the user's machine under an AI host; talks HTTPS to the REST API (`mcp_server/`) | `VERIFIED IMPLEMENTED` |
| CI/CD | No `.github/workflows/` directory exists | `NOT IMPLEMENTED` in repo |

There is no infrastructure-as-code: Render/Vercel/Supabase settings (build
commands, env values, auto-deploy toggles, backups) live only in provider
dashboards and are `UNKNOWN / NEEDS VERIFICATION` from this repository.
Git history/`docs/reports/` claim manual production deploys and live smoke
checks for v0.11.0/v0.12.0 (commits `c5b7791`, `61cb1a9`); this audit did not
call production.

## Build & run commands (from manifests)

Backend (local):

```bash
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}   # Dockerfile CMD
```

Docker image (`Dockerfile`): `python:3.12-slim`, non-root user (uid 10001),
copies `app/`, `schema.sql`, `queries.sql`; `EXPOSE 8000`; healthcheck polls
`/health` with Python stdlib every 30s. Note the image does **not** copy
`frontend/`, `mcp_server/`, `migrations/` or `tests/` — it is backend-only,
and schema changes are applied outside the image (SQL files in
`migrations/`, run manually; no migration runner/Alembic in repo).

Frontend (`frontend/package.json` scripts): `npm run dev` (`next dev`),
`npm run build` (`next build`), `npm run start` (`next start`),
`npm run lint` (`next lint` — note: no ESLint config/dependency was found in
`frontend/`, so lint is `CONFIGURED BUT UNVERIFIED`), `npm test`
(`node tests/extrasSync.test.mjs`).

Local MCP: install `mcp_server/requirements.txt` (`mcp==2.4.1`,
`httpx==0.29.0`, `pydantic==2.14.4`), set the env vars below, launch
`mcp_server/server.py` from the AI host (stdio, `server.py:252`).

## Environment variable reference (names only)

Required/optional is judged from code defaults. Values are redacted by
design; safe placeholders only.

### Backend (`app/`)

| Name | Required? | Default / behaviour in code | Source |
|---|---|---|---|
| `DATABASE_URL` | Yes for real DB | `<redacted-postgres-dsn>`; normalised to `postgresql+psycopg://` + `sslmode=require` if unset in URL | `app/database.py:7-45`, `.env.example` |
| `JWT_SECRET` | Yes | `<redacted>`; signing secret for JWTs | `app/security.py:17`, `.env.example` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Optional | `10080` (7 days) | `app/security.py:26` |
| `CORS_ORIGINS` | Optional | comma-separated exact origins; merged with frontend + localhost defaults | `app/config.py:49-63` |
| `PUBLIC_BASE_URL` | Optional | defaults to the Render URL in `app/config.py:11` | `app/config.py:24-25` |
| `FRONTEND_BASE_URL` | Optional | defaults to the Vercel URL in `app/config.py:12` | `app/config.py:28-29` |
| `OAUTH_ISSUER_URL` | Optional | defaults to `PUBLIC_BASE_URL` | `app/config.py:32-33` |
| `MCP_RESOURCE_URL` | Optional | defaults to `<PUBLIC_BASE_URL>/mcp` | `app/config.py:36-41` |
| `MCP_ALLOWED_ORIGINS` | Optional | if set, replaces CORS-derived allowlist (exact origins, no wildcard) | `app/config.py:51-53` |
| `MCP_ALLOWED_HOSTS` | Optional | extra hosts appended to derived allowlist | `app/config.py:77-82` |
| `OAUTH_ACCESS_TOKEN_MINUTES` | Optional | `30`, clamped 5–60 | `app/config.py:85-90` |
| `OAUTH_REFRESH_TOKEN_DAYS` | Optional | `30`, clamped 1–90 | `app/config.py:93-98` |
| `PAT_RATE_LIMIT` / `PAT_RATE_WINDOW_SECONDS` | Optional | `120` / `60` (per token) | `app/deps.py:20-21` |
| `AUTH_RATE_LIMIT` / `AUTH_RATE_WINDOW_SECONDS` | Optional | `20` / `60` | `app/ratelimit.py:6` |
| `APP_NAME` / `APP_ENV` | Optional | listed in `.env.example`; `APP_ENV` also set by compose | `.env.example`, `docker-compose.yml` |
| `PORT` | Optional | `8000` (Dockerfile/compose) | `Dockerfile` |

Rate limiters are in-process (middleware/dependency state), so limits are
per-instance: `PARTIALLY IMPLEMENTED` for multi-instance deployments —
relevant if the backend ever scales beyond one Render instance.

### Frontend (`frontend/`)

| Name | Required? | Default / behaviour | Source |
|---|---|---|---|
| `NEXT_PUBLIC_API_URL` | Optional | defaults to the Render backend URL | `frontend/lib/api.ts:1`, `frontend/.env.example` |

`NEXT_PUBLIC_*` values are baked into the browser bundle at build time —
never put a secret in one.

### Local MCP client (`mcp_server/`)

| Name | Required? | Default / behaviour | Source |
|---|---|---|---|
| `JOB_TRACKER_API_URL` | Optional | defaults to the Render backend URL | `mcp_server/client.py:132` |
| `JOB_TRACKER_PAT` | Yes for authenticated calls | `<redacted-pat>`; scoped PAT, read from environment only | `mcp_server/client.py:133` |

### Docker Compose only (local)

`POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` (`<redacted>`),
`APP_PORT` — see `docker-compose.yml` and `.env.example`. Compose explicitly
states production (Render + Supabase) does not use it. The DB port is not
published by default.

## Health, logging, errors

- `GET /health` → `{status, service, version}` (`app/main.py:115-118`);
  used by the Docker healthcheck.
- `GET /health/db` → database status with errors mapped to safe categories;
  raw exception text/DSN is never returned (`app/main.py:120-124`,
  `app/database.py:48-53` `classify_db_error`).
- `GET /` → service index incl. `/mcp` and well-known OAuth paths
  (`app/main.py:126-138`).
- No structured logging, metrics, tracing or error-tracking integration
  (e.g. Sentry) was found in `requirements.txt` or `app/`:
  observability beyond platform logs is `NOT IMPLEMENTED` in repo;
  Render/Vercel log retention is `UNKNOWN / NEEDS VERIFICATION`.

## Database changes & backup/recovery

- Schema evolution is hand-written SQL in `migrations/` (6 files,
  2026-12-24 → 2026-12-26) plus `schema.sql` for fresh local init. No
  migration framework, version table or automated apply step exists in
  repo: applying to Supabase is a manual operator action
  (`CONFIGURED BUT UNVERIFIED`).
- Only `api_tokens` enables RLS in migrations
  (`migrations/2026-12-25_api_tokens.sql:18`), with no policies found;
  production RLS on other tables is `UNKNOWN / NEEDS VERIFICATION`.
- Backup/recovery: nothing in repo (no dump scripts, no PITR config).
  Supabase backup settings are `UNKNOWN / NEEDS VERIFICATION`. Local
  compose data persists in the `postgres_data` volume only.

## Release process (observed, not codified)

Version is bumped in two places by hand — `app/main.py:22` and
`frontend/package.json:3` (both `0.12.0` at inspection). Reports under
`docs/reports/` document each phase; git log shows phase commits followed
by separate "production verification" commits, implying manual deploy +
smoke test. With no CI, nothing in-repo prevents deploying untested code:
see [TESTING_AND_QUALITY.md](TESTING_AND_QUALITY.md).
