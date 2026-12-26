# Testing & Quality

> Inventory from test files and manifests, plus checks actually executed
> during this audit on 2026-12-26. Coverage was **not** measured (no
> coverage tool configured or run) — it is reported as unmeasured, not
> estimated. See [SYSTEM_OVERVIEW.md](SYSTEM_OVERVIEW.md) for the
> verification taxonomy.

## Checks executed in this audit (exact commands & results)

All checks were non-destructive: backend/MCP tests run against in-memory or
`/tmp` SQLite (fixtures override `get_db`, e.g. `tests/test_api.py:11-35`),
never production. No packages were installed; the existing `.venv` and
`frontend/node_modules` were used as found.

| Command (cwd = repo root unless noted) | Result |
|---|---|
| `.venv/bin/python -m pytest -q` | **48 passed** in 29.85s, exit 0 |
| `.venv/bin/python -m pytest -q mcp_server/tests` | **10 passed** in 5.60s, exit 0 |
| `npm test` (in `frontend/`) | **passed** — `extrasSync tests passed`; one Node `MODULE_TYPELESS_PACKAGE_JSON` warning about `frontend/lib/extrasSync.ts` (no `"type": "module"` in `frontend/package.json`) |
| `./node_modules/.bin/tsc --noEmit` (in `frontend/`) | **passed**, exit 0, no diagnostics (strict mode per `frontend/tsconfig.json`) |

Not run, and why:

- `npm run build` / `next lint` — build writes `.next/` artifacts and lint
  has no ESLint config/dependency in `frontend/` (`CONFIGURED BUT
  UNVERIFIED`); out of scope for a read-only audit.
- Docker build / `docker compose up` — would create images/volumes; the
  `Dockerfile`/`docker-compose.yml` were inspected only.
- Any production smoke test — this audit made no network calls to
  Render/Vercel/Supabase; live behaviour is `UNKNOWN / NEEDS VERIFICATION`.
- Coverage (`pytest-cov` etc.) — not in `requirements.txt`; not installed.

## Test suite inventory

`pytest.ini`: `pythonpath = .`, `testpaths = tests` — so a bare `pytest`
runs `tests/` only; `mcp_server/tests/` must be named explicitly (as above)
or it is silently skipped. That is a real footgun: 10 of 58 Python tests are
outside the default path.

| File | Tests | Covers (by inspection) |
|---|---|---|
| `tests/test_api.py` (246 lines) | 6 | Register/login/me/duplicate, protected-route auth, full CRUD + search + pagination + stats, user isolation, company isolation/same-name (`test_api.py:50,87,96,207,230`) |
| `tests/test_api_tokens.py` (173) | 3 | PAT create/list/revoke, scope enforcement |
| `tests/test_database_url.py` (56) | — | `normalize_url` scheme/SSL rewriting (`app/database.py`) |
| `tests/test_db_diagnostic.py` (39) | 3 | `classify_db_error` safe categories, no secret leakage in `/health/db` |
| `tests/test_health.py` (58) | 6 | `/health`, `/health/db`, root index, missing-DB behaviour |
| `tests/test_phase2.py` (221) | 5 | Timezone, persisted extras fields, filters |
| `tests/test_phase3.py` (175) | 4 | Quick-add idempotency, events/audit, write-scope rejection |
| `tests/test_phase4.py` (330) | 8 | Remote MCP `/mcp`, OAuth PKCE flow, audience/scope checks (file-backed SQLite in `/tmp`) |
| `tests/test_phase5.py` (403) | 6 | Analytics, daily triage, archive/unarchive, resources/prompts (file-backed SQLite in `/tmp`) |
| `mcp_server/tests/test_client.py` (325) | 10 | Local MCP `httpx` client: request shaping, error/timeout handling (mocked transport) |
| `frontend/tests/extrasSync.test.mjs` (38) | 1 script | Legacy `localStorage` extras sync merge logic (`frontend/lib/extrasSync.ts`) |

Total executed: **58 Python tests + 1 frontend test script + TypeScript
typecheck — all passing** at commit `61cb1a9` working tree (plus pre-existing
untracked screenshot PNGs under `docs/reports/`, untouched by this audit).

Style notes: tests use FastAPI `TestClient` with dependency-overridden
SQLite sessions — genuine API-level integration tests, not unit mocks of the
service layer. Phase 4/5 tests use file-backed SQLite under `/tmp` (needed
for the remote-MCP session lifecycle), the rest in-memory `StaticPool`.

## What is tested vs untested

Well covered (`VERIFIED IMPLEMENTED` by passing tests):

- Auth happy paths + isolation between users (IDOR-style checks in
  `tests/test_api.py`), PAT scopes, OAuth authorization-code + PKCE flow,
  remote-MCP tool calls and scope rejection, quick-add idempotency replay,
  analytics/triage/archive behaviour, DB-URL normalisation and safe error
  classification, health endpoints.

Gaps / untested paths found by inspection:

1. **No CI.** No `.github/workflows/`; tests run only when a human runs
   them. Nothing gates a deploy on the 58 tests above.
2. **`mcp_server/tests/` outside default `testpaths`** (see above) — easy to
   skip unknowingly.
3. **Frontend is nearly untested:** one Node script for `extrasSync`; no
   component/render tests, no e2e (Playwright/Cypress absent from
   `frontend/package.json`). Typecheck passes, but UI behaviour (pipeline
   board, Analytics view, Settings/consent UI, theme) has no automated
   coverage.
4. **PostgreSQL-specific behaviour untested:** suite runs on SQLite, so
   JSONB `tags`, check constraints and RLS from `migrations/` are never
   exercised; model-vs-migration drift would not be caught.
5. **Concurrency:** idempotency under simultaneous duplicate requests,
   refresh-token reuse races, and rate-limiter behaviour across instances
   have no tests (limiters are in-process; see
   [DEPLOYMENT_INFRASTRUCTURE.md](DEPLOYMENT_INFRASTRUCTURE.md)).
6. **No load/performance, accessibility, or security-scan tooling** in
   manifests (no `pip-audit`, `bandit`, `eslint`, `prettier`, `ruff` config
   found).
7. **Docker image untested** in this audit and, per repo contents, has no
   automated build check.

## Quality tooling present

- TypeScript `strict: true`, `noEmit` (`frontend/tsconfig.json`) — passing.
- Pydantic v2 schemas at the API boundary (`app/schemas.py`, 440 lines).
- Exact dependency pins in `requirements.txt` / `mcp_server/requirements.txt`
  and `frontend/package-lock.json` present.
- No formatter/linter config for Python or frontend was found in the repo
  root or `frontend/` (`NOT IMPLEMENTED`); code style is by convention.

## Recommended next steps (testing only)

1. Add CI running `pytest` (including `mcp_server/tests`), `npm test`, and
   `tsc --noEmit` on every push; fix `pytest.ini` `testpaths` or document
   the explicit path.
2. Add a Postgres-backed test job (compose service) to exercise migrations,
   JSONB and constraints.
3. Add minimal frontend component/e2e smoke tests for login → pipeline →
   analytics.
4. Measure coverage once (`pytest-cov`) and record the baseline here;
   until then coverage remains **unmeasured**.
