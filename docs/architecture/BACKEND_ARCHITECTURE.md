# Backend Architecture

Evidence-driven audit of the FastAPI backend at version `0.12.0`
(`app/main.py:22`). Source code, migrations, and tests are the evidence;
README/roadmap/commit claims were treated as claims to verify, not proof.
No live production system was contacted for this document, and no record
contents are reproduced — counts only.

Related: [API_REFERENCE.md](API_REFERENCE.md) ·
[DATABASE_ARCHITECTURE.md](DATABASE_ARCHITECTURE.md) ·
[DATABASE_ERD.md](DATABASE_ERD.md) ·
[diagrams/03-backend-architecture.mmd](diagrams/03-backend-architecture.mmd) ·
[diagrams/14-module-dependency-graph.mmd](diagrams/14-module-dependency-graph.mmd)

## Verification taxonomy (verbatim)

- `VERIFIED IMPLEMENTED` — Direct executable evidence in source code, migrations, and/or tests.
- `PARTIALLY IMPLEMENTED` — Some logic exists, but required behavior/edge cases/guards are missing.
- `NOT IMPLEMENTED` — No implementation evidence found in the repository.
- `CONFIGURED BUT UNVERIFIED` — Config/wiring exists, but runtime behavior is not verified.
- `PRODUCTION VERIFIED` — Direct deployment/live smoke evidence present (cite exact source; never assume).
- `UNKNOWN / NEEDS VERIFICATION` — Repository lacks sufficient evidence (e.g., live DB state, RLS, secrets on Render/Vercel/Supabase).

Nothing in this document is labelled `PRODUCTION VERIFIED`: this audit ran
local tests only (see §10), so live deployment state is
`UNKNOWN / NEEDS VERIFICATION` regardless of commit-message claims.

## 1. Snapshot

| Fact | Evidence |
|---|---|
| Framework / runtime | FastAPI `0.168.5`, Uvicorn `0.58.0`, Pydantic `2.14.4`, SQLAlchemy `2.0.36`, psycopg `3.2.3`, PyJWT `2.10.1`, MCP SDK `2.4.1` (`requirements.txt:1-11`); Python 3.12 slim image (`Dockerfile:2`) |
| REST surface | 49 route paths (48 handler functions; one handler serves two well-known paths) plus the `/mcp` ASGI mount (`app/main.py:104-140`) — full catalog in [API_REFERENCE.md](API_REFERENCE.md) |
| Remote MCP surface | 12 tools (6 read, 6 write), 3 resources, 3 prompts (`app/mcp_remote.py:32-52`, handlers `app/mcp_remote.py:166-361`) |
| Local MCP surface | stdio server, same 12 tool names, calling REST over `httpx` with an env PAT (`mcp_server/server.py:19-21`, `mcp_server/client.py:130-135`) |
| Database | PostgreSQL via SQLAlchemy sync sessions; 15 tables in models (`app/models.py:31-370`); SQLite variants exist for tests (`app/models.py:18-20`) |
| Auth | Three credential types: web JWT, scoped PAT (`jt_pat_…`), OAuth 2.1 access token for `/mcp` only |
| Tests executed for this audit | 48 backend tests passed; 10 local-MCP client tests passed (§10) |

## 2. Module map

| Module | Responsibility | Key evidence |
|---|---|---|
| `app/main.py` (140 lines) | App assembly, lifespan, origin guard, middleware, router registration, health/root, `/mcp` mount | `app/main.py:45-65`, `app/main.py:91-112`, `app/main.py:140` |
| `app/routes.py` (707 lines) | REST routers: auth, companies, jobs, applications, notes, stats, analytics | Router prefixes `app/routes.py:57-63` |
| `app/oauth.py` (640 lines) | OAuth 2.1 authorization server + MCP access-token verifier | Metadata `app/oauth.py:103-138`, token endpoint `app/oauth.py:418-500`, verifier `app/oauth.py:593-640` |
| `app/mcp_remote.py` (557 lines) | Remote Streamable HTTP MCP: tools/resources/prompts, write-scope guard, resource serving | `app/mcp_remote.py:147-363`, guard `app/mcp_remote.py:391-557` |
| `app/deps.py` (147 lines) | Bearer auth dependency: PAT lookup/scope/rate-limit, JWT decode, `AuthContext` | `app/deps.py:70-147` |
| `app/security.py` (145 lines) | Password hashing, JWT issue/decode, PAT generation/hash, OAuth JWT, PKCE | `app/security.py:28-145` |
| `app/config.py` (98 lines) | Env-derived URLs, origin/host allowlists, OAuth TTL clamps | `app/config.py:24-98` |
| `app/database.py` (157 lines) | Engine/session factory, DSN normalization, safe DB health classification | `app/database.py:12-40`, `app/database.py:112-157` |
| `app/ratelimit.py` (16 lines) | In-memory per-IP auth-endpoint rate limit middleware | `app/ratelimit.py:6-15` |
| `app/models.py` (370 lines) | 15 SQLAlchemy models | `app/models.py:31-370` |
| `app/schemas.py` (440 lines) | Pydantic request/response models and validators | `app/schemas.py:10-440` |
| `app/services/tracker_service.py` (821 lines) | Shared business logic for REST + remote MCP; local MCP reaches it via REST | `app/services/tracker_service.py:1-8` |
| `app/services/analytics_service.py` (391 lines) | Event-backed analytics + daily triage, computed in Python | `app/services/analytics_service.py:59-75`, `app/services/analytics_service.py:130-391` |
| `app/services/prompt_templates.py` (67 lines) | MCP prompt text with untrusted-text framing | `app/services/prompt_templates.py:13-67` |
| `mcp_server/` | Local stdio MCP (`MCPServer` from `mcp.server`, `mcp_server/server.py:19`) + `httpx` REST client; never touches the DB directly | `mcp_server/client.py:106-135` |

Status: module decomposition — `VERIFIED IMPLEMENTED`.

### Dependency shape

`main` → (`config`, `database`, `mcp_remote`, `oauth`, `ratelimit`,
`routes`); `routes`/`mcp_remote` → services → (`models`, `schemas`);
`oauth` → (`config`, `database`, `deps`, `models`, `security`);
`deps` → (`database`, `models`, `security`); `analytics_service` →
`tracker_service`. No import cycles were found among `app/` modules.
Hubs are `app/models.py` and `app/services/tracker_service.py`. Full graph:
[diagrams/14-module-dependency-graph.mmd](diagrams/14-module-dependency-graph.mmd).

Dead code after the service-layer extraction: unused imports
(`hashlib`, `SequenceMatcher`, `timedelta`, `ZoneInfoNotFoundError`,
`APPLICATION_STATUSES`, `AuditLog`, `IdempotencyKey`) at
`app/routes.py:1-17`, and unused wrappers `_record_event` /
`_record_audit` / `_normalize` at `app/routes.py:87-103`. Harmless, but it
misleads readers about where logic lives. Severity: Low.

## 3. Request lifecycle

### 3.1 Middleware order

Starlette executes middleware in reverse registration order, so the
effective inbound order is:

1. `CORSMiddleware` — exact-origin allowlist from `config.allowed_origins()`,
   `allow_credentials=False`, methods GET/POST/PATCH/DELETE/OPTIONS
   (`app/main.py:92-102`). No wildcard origin exists in code; the allowlist
   is env `MCP_ALLOWED_ORIGINS`, else `CORS_ORIGINS` plus the configured
   frontend origin and two loopback dev origins (`app/config.py:49-63`).
2. `AuthRateLimitMiddleware` — in-memory sliding window per
   (client IP, path) on `/auth/login`, `/auth/register`, `/auth/token`,
   `/oauth/token`, `/oauth/register`, `/oauth/revoke`; default 20/60s via
   `AUTH_RATE_LIMIT` / `AUTH_RATE_WINDOW_SECONDS` (`app/ratelimit.py:6-15`).
3. `strict_origin_guard` — rejects a present-but-unlisted `Origin` with 403
   on `/mcp`, `/oauth/…`, `/auth/…`, `/.well-known/…`; requests without an
   `Origin` header (non-browser MCP hosts) pass (`app/main.py:68-88`).
4. Router / `/mcp` mount. The MCP ASGI app is mounted last at `/` so REST
   routes win; only `/mcp` is served by it (`app/main.py:139-140`).

Status: origin/CORS handling — `VERIFIED IMPLEMENTED` in code;
deployed allowlist values — `UNKNOWN / NEEDS VERIFICATION`.

### 3.2 Sync/async model

- Almost all REST handlers are plain `def`, so FastAPI runs them in a
  threadpool; each request gets one sync SQLAlchemy session from
  `get_db()` (`app/database.py:123-133`).
- `POST /oauth/register`, `POST /oauth/token`, and `POST /oauth/revoke`
  are `async def` but perform synchronous SQLAlchemy work inline
  (`app/oauth.py:143`, `app/oauth.py:418`, `app/oauth.py:504`). Under load
  this blocks the event loop — including `/mcp` traffic sharing the
  process. Severity: Medium. Fix: make them `def` (threadpool) after
  reading the body, or offload with `anyio.to_thread.run_sync` as the MCP
  layer already does (`app/mcp_remote.py:132-135`).
- Remote MCP tool work runs via `anyio.to_thread.run_sync` with a fresh DB
  session per call (`app/mcp_remote.py:97-135`); the SDK token verifier
  does the same (`app/mcp_remote.py:58-81`). Each write-tool call therefore
  verifies the token up to three times (scope guard, SDK verifier, handler
  re-verification — `app/mcp_remote.py:510-540`, `app/mcp_remote.py:55-81`,
  `app/mcp_remote.py:103-110`), each with several DB queries. Correct, but
  wasteful; there is also no rate limit on `/mcp` itself.
  Status: `PARTIALLY IMPLEMENTED` (isolation yes, efficiency/limits no).

### 3.3 Lifespan and the MCP mount

`_RemoteMcpMount` rebuilds a fresh `MCPServer` + session manager per
lifespan because the SDK session manager runs once per instance
(`app/main.py:24-52`). Transport is stateless Streamable HTTP with JSON
responses, DNS-rebinding protection, host/origin validation
(`app/mcp_remote.py:366-379`). No global mutable user/session identity
exists: the principal is re-derived from each request's bearer token
(`app/mcp_remote.py:97-124`), and services take the principal explicitly
(`app/services/tracker_service.py:48-76`).
Status: per-request principal resolution — `VERIFIED IMPLEMENTED`.

## 4. Service layer: shared, but only partially

The Phase 4 claim of one shared service layer holds for the MCP-shaped
operations. These REST handlers are thin wrappers over
`tracker_service`: quick-add (`app/routes.py:366-376`), job patch
(`app/routes.py:449-456`), application patch/archive/unarchive
(`app/routes.py:554-588`), note create (`app/routes.py:605-612`),
application list (`app/routes.py:501-523`), stats (`app/routes.py:670-673`),
analytics (`app/routes.py:687-707`). Remote MCP calls the same functions
directly with no HTTP self-call (`app/mcp_remote.py:166-316`); local stdio
MCP reaches them through REST (`mcp_server/client.py:181-224`).

But generic CRUD still lives in the router with direct ORM writes and
**no event/audit recording**:

| Mutation | Where | Event? | Audit? |
|---|---|---|---|
| Register / login / token create+revoke / profile patch | `app/routes.py:108-257` | No | No |
| Company create/patch/delete | `app/routes.py:262-338` | No | No |
| Job create/delete | `app/routes.py:347-361`, `app/routes.py:460-466` | No | No |
| Application create/delete | `app/routes.py:475-497`, `app/routes.py:592-598` | **No `created` event** | No |
| Note patch/delete | `app/routes.py:645-665` | No | No |
| Quick-add (company+job+application+note) | `app/services/tracker_service.py:515-662` | `created` | Yes |
| Stage move / follow-up / application patch | `app/services/tracker_service.py:665-700` | `stage_changed` or `follow_up_set` | Yes |
| Job details update | `app/services/tracker_service.py:738-763` | No | Yes |
| Note add | `app/services/tracker_service.py:767-782` | `note_added` | Yes |
| Archive / unarchive | `app/services/tracker_service.py:786-821` | `archived` / `unarchived` | Yes |
| Scope-rejected MCP write | `app/mcp_remote.py:117-119`, `app/mcp_remote.py:528-536` | No | `rejected` |

Consequences:

- Applications created via plain `POST /applications` (the web UI path)
  have **no `created` event**, so event-backed analytics (median response
  time, reached-stage history) silently undercount web-created records
  (`app/services/analytics_service.py:78-94`,
  `app/services/analytics_service.py:208-220`).
- Hard deletes via REST leave no audit trail at all.
- `application_events` and `audit_logs` are genuinely separate tables
  with separate writers (`app/models.py:226-263`,
  `app/services/tracker_service.py:109-137`) — that part is
  `VERIFIED IMPLEMENTED`; coverage is `PARTIALLY IMPLEMENTED`.

## 5. Authentication and authorization (backend view)

| Credential | Issued by | Accepted at | Lifetime / revocation |
|---|---|---|---|
| Web JWT (HS256) | `POST /auth/register`, `/auth/login`, `/auth/token` (`app/routes.py:108-155`) | REST only; OAuth-claim JWTs are rejected here (`app/security.py:69-78`) | Default 7 days (`ACCESS_TOKEN_EXPIRE_MINUTES`, `app/security.py:26`); **no revocation mechanism** |
| PAT `jt_pat_…` | `POST /auth/tokens`, JWT-only (`app/routes.py:210-227`) | REST only; explicitly rejected at `/mcp` (`app/oauth.py:599-600`) | Optional expiry; revocable (`revoked_at`); SHA-256 hash only stored (`app/security.py:85-90`, `app/models.py:184-206`) |
| OAuth access token (HS256 JWT, audience-bound) | `POST /oauth/token` (`app/oauth.py:370-405`) | `/mcp` only | 5–60 min, default 30 (`app/config.py:85-90`); `jti` recorded in DB so revocation is immediate (`app/oauth.py:593-640`) |
| OAuth refresh token | Same | `POST /oauth/token` | 1–90 days, default 30 (`app/config.py:93-98`); rotates every use, reuse revokes the family (`app/oauth.py:460-498`) |

Key mechanics:

- Passwords: PBKDF2-HMAC-SHA256, 600,000 iterations, 16-byte random salt,
  constant-time compare (`app/security.py:28-55`).
  Status: `VERIFIED IMPLEMENTED`.
- PAT generation: `secrets.token_urlsafe(32)` behind the `jt_pat_` prefix;
  lookup by 12-char prefix, constant-time hash compare, expiry/revocation
  checked, `last_used_at` updated with a commit on **every** PAT request
  (`app/deps.py:75-121`). That commit also commits any other pending state
  in the session — currently benign because auth runs before handler
  writes, but fragile.
- PAT scope enforcement is method-based in the dependency: GET/HEAD/OPTIONS
  need `tracker:read`, everything else needs `tracker:write`
  (`app/deps.py:108-114`). PATs can never manage tokens or OAuth clients,
  even with write scope (`app/deps.py:105-107`, plus JWT-only dependency
  `app/deps.py:144-147`).
- **Risk (High): a write-scoped PAT can hard-delete via generic REST**
  (`DELETE /companies/{id}`, `/jobs/{id}`, `/applications/{id}`,
  `/notes/{id}` all use `get_current_user`, which accepts PATs —
  `app/routes.py:332-338`, `app/routes.py:460-466`,
  `app/routes.py:592-598`, `app/routes.py:659-665`). "No deletion in MCP"
  is true of the MCP tool list, but the same PAT the local MCP holds can
  delete everything with one REST call, unaudited. Fix: restrict DELETE
  (and ideally all generic CRUD writes) to JWT, or add a separate scope.
- Scope semantics differ by surface: a write-only PAT cannot GET on REST
  (`app/deps.py:108-114`), but a write-only OAuth token **can** call read
  tools/resources on `/mcp` (read-or-write check,
  `app/mcp_remote.py:120-123`, `app/mcp_remote.py:466-468`).
  Status: `PARTIALLY IMPLEMENTED` (inconsistent).
- **Risk (High if env missing): JWT signing falls back to a hardcoded
  dev secret** when `JWT_SECRET` is unset, with only a log warning
  (`app/security.py:13-23`). The same secret signs web JWTs and OAuth
  access tokens (`app/security.py:66`, `app/security.py:120`). If
  production ever boots without the env var, anyone who has read this
  public repo can forge any user session and any MCP token. The deployed
  value is `UNKNOWN / NEEDS VERIFICATION`. Fix: fail fast at startup when
  `APP_ENV` is production-like and `JWT_SECRET` is unset/short.
- JWTs carry `sub`/`email`/`iat`/`exp` only — no `jti`, no issuer/audience
  (`app/security.py:58-66`); logout/password change cannot revoke them.
  Status: revocation — `NOT IMPLEMENTED`.
- OAuth authorization server and resource server are the same process:
  dynamic client registration (unauthenticated, rate-limited only),
  authorize → frontend consent → approve/deny, code exchange with PKCE
  S256 required (`plain`/missing rejected, `app/oauth.py:249-252`),
  exact redirect-URI match (`app/oauth.py:238-240`), resource/audience
  validation (`app/oauth.py:88-91`, `app/security.py:123-137`), RFC 9728
  protected-resource metadata (`app/oauth.py:103-116`). No PAT passthrough
  substitutes for OAuth at `/mcp`.
  Status: `VERIFIED IMPLEMENTED` in code.
- OAuth gaps (`PARTIALLY IMPLEMENTED` overall):
  - Code redemption and refresh rotation are check-then-write with no row
    lock or atomic compare-and-swap (`app/oauth.py:441-458`,
    `app/oauth.py:462-498`); concurrent redemption of one code/refresh
    token can double-issue. Same pattern for consent approval
    (`app/oauth.py:320-350`) and grant creation (unique-constraint race →
    unhandled 500).
  - Registered `grant_types` are stored but never enforced at the token
    endpoint (`app/oauth.py:157-159` vs `app/oauth.py:436-500`).
  - Refresh-family revocation does not revoke already-issued access
    tokens (no family link on `oauth_access_tokens`,
    `app/models.py:341-353`); they live out their ≤60-minute TTL.
  - `POST /oauth/revoke` performs no client authentication
    (`app/oauth.py:504-525`); possession of a token is enough to revoke
    it — acceptable for public clients, weaker than RFC 7009 expects for
    confidential clients.
  - `state` is optional at authorize time (`app/oauth.py:229`); CSRF
    protection depends on the client sending it.
  - No cleanup of expired codes/requests/tokens or stale dynamically
    registered clients anywhere in the repo.
- Rate limiting is in-memory per process for both auth endpoints
  (`app/ratelimit.py:7`) and per-PAT (`app/deps.py:20-22`,
  `app/deps.py:48-59`): correct on a single instance, silently multiplied
  by instance count, reset on restart. The auth limiter keys on
  `request.client.host`, which behind a proxy is the proxy unless the
  server is run with forwarded-header trust — no such setting exists in
  `Dockerfile:30`. Status: `PARTIALLY IMPLEMENTED`.

### Ownership / IDOR

Every user-owned lookup scopes by the authenticated user: companies
(`app/services/tracker_service.py:141-147`), jobs (`:150-157`),
applications via join to `jobs.user_id` (`:160-169`), notes via
application→job join (`app/routes.py:632-641`), tokens
(`app/routes.py:248-252`), OAuth grants (`app/oauth.py:556-560`), events
(`app/routes.py:544-547`). Nested FKs are validated: job create/patch
checks `company_id` ownership (`app/routes.py:352-353`,
`app/services/tracker_service.py:745-746`), application create checks
`job_id` ownership (`app/routes.py:480`). Cross-user access returns 404,
not 403. No unscoped query was found in `app/`. One nit:
`_patch_application` takes `SELECT … FOR UPDATE` by application id
**before** the ownership check (`app/services/tracker_service.py:669-673`),
so a user can briefly lock another user's row; no data leaks.
Status: tenant isolation in application code — `VERIFIED IMPLEMENTED`;
database-level RLS — see [DATABASE_ARCHITECTURE.md](DATABASE_ARCHITECTURE.md).

## 6. Transactions, idempotency, concurrency

- Quick-add is one transaction: optional idempotency replay check →
  duplicate scan (latest 200 jobs, warning-only) → company reuse/create →
  job → application → optional note → `created` event → audit row →
  idempotency record → single commit; any exception rolls back
  (`app/services/tracker_service.py:515-662`). Canonical payload hash is
  SHA-256 over sorted-key JSON of the validated model (`:528-529`), so
  equivalent payloads hash equally. Same key + different payload → 409
  (`:532-538`). The unique constraint `(user_id, operation, key)`
  (`app/models.py:211-213`) plus the `IntegrityError` re-read path
  (`:648-658`) make concurrent duplicates converge on one result.
  Status: `VERIFIED IMPLEMENTED`.
- Idempotency keys are **required** for agent actors (`mcp_pat`,
  `mcp_oauth`) and optional for web JWT (`:526-527`). However the remote
  MCP tool auto-generates a fresh UUID when the caller omits the key
  (`app/mcp_remote.py:218`), so a client retry after a timeout without
  supplying its own key creates a duplicate — the returned key only helps
  if the first response arrived. Local stdio client behaviour is better:
  one write attempt, uncertain-outcome message, retry only with the same
  key (`mcp_server/client.py:181-224`).
  Status: `PARTIALLY IMPLEMENTED`.
- Idempotency records never expire and store the full response body
  (`app/models.py:211-223`); no retention job exists.
- Stage/follow-up patch locks the application row on PostgreSQL
  (`app/services/tracker_service.py:669-672`); archive/unarchive and note
  add do not lock, so concurrent archive+patch can interleave event order.
- Company reuse in quick-add loads **all** of the user's companies and
  matches in Python (`:582-594`); duplicate scan loads 200 jobs with
  joined company+application (`:549-552`). Fine at personal scale, linear
  growth thereafter.

## 7. Analytics backend

`GET /analytics/overview` and `GET /analytics/daily-triage` are thin
wrappers (`app/routes.py:687-707`) over `analytics_service`, which loads
**all** of the user's applications and events into memory and computes in
Python (`app/services/analytics_service.py:59-75`). Metrics: current-stage
funnel, reached-stage conversions with exact numerator/denominator and
`insufficient_data` on zero denominators (`:33-40`, `:163-186`), response
rate (reached past-applied or a `recruiter_replied` event, `:90-94`),
stale = still `applied` with no qualifying activity for `stale_days`
(`:97-127`), 8-week velocity by `applied_at` (`:192-206`), median days to
first `stage_changed` past applied (`:208-220`), work-mode/tag breakdowns
over the applied cohort (`:222-251`). Archived rows are excluded from
active metrics and counted separately (`:140-147`). Cohort date is
`applied_at`, else creation date in the user's timezone (`:50-56`);
window is 30/90/all (`app/routes.py:677-683`).

Honesty caveats (`PARTIALLY IMPLEMENTED` as "event-backed"):

- The funnel counts **current** stage, not reached stage (`:149-151`,
  `:264-268`); conversions use reached stages (`:78-87`). The two can
  legitimately disagree, which the payload does not explain.
- Reached-stage history depends on events; web-created applications have
  no `created` event (§4) and direct status writes outside the service
  layer leave no trace, so history is only as complete as the write path.
- `rejected` counts as "responded" (`:29`, `:90-94`) but is absent from
  `STAGE_ORDER` (`:25-28`), so a rejected application without
  `applied_at` is excluded from the applied cohort entirely.
- Daily triage reuses `get_upcoming_deadlines` twice plus a full
  application/event load (`:303-321`) and caps each section at 50 rows;
  digest counts are therefore counts of the capped lists, not totals
  (`:354-362`) — the underlying totals exist in the deadlines payload but
  are not used in the digest lines.
- Untrusted text (titles, notes, descriptions, `next_step`) is labelled
  via `untrusted_text_fields` and prompt framing
  (`app/services/tracker_service.py:391-408`,
  `app/services/prompt_templates.py:13-16`); the daily-triage digest
  additionally strips brackets/backticks (`:291-294`). This is labelling,
  not sanitization — correct for MCP, but consumers must honour it.

## 8. Error handling and validation

- Domain errors: `ServiceError(status, detail)` → `HTTPException` in REST
  (`app/routes.py:95-99`), → `ValueError("status: detail")` in remote MCP
  (`app/mcp_remote.py:125-127`). There is no global exception handler;
  unhandled exceptions surface as FastAPI's default 500.
- Validation is Pydantic-first (`app/schemas.py`): enums for stage/work
  mode (`:10-23`), IANA timezone check (`:26-32`), tag normalization
  (lowercase, dedupe, ≤20, ≤64 chars, `:35-49`), 3-letter currency
  (`:52-60`), salary ordering + default currency when salary present
  (`:211-223`, `:401-407`), PAT scope allowlist (`:129-136`). Invalid
  input → 422 by framework default.
- Known unhandled-integrity paths (500 instead of 409): register race on
  unique email (`app/routes.py:109-118` — check-then-insert), OAuth grant
  creation race (`app/oauth.py:327-332`), company rename is handled
  (`app/routes.py:322-326`), application create is handled
  (`app/routes.py:492-496`), quick-add is handled (§6).
- `GET /health` is static ok; `GET /health/db` returns 200 with
  `degraded` plus a safe error **category** (never DSN/message) when the
  DB is unreachable (`app/main.py:115-123`, `app/database.py:43-109`).
  If `DATABASE_URL` is unset the app still boots and DB routes return 503
  (`app/database.py:112-133`) — deliberate, but it means a misconfigured
  deploy looks "up" to a naive health check on `/health`.
- No structured logging, request IDs, or metrics exist in `app/` beyond
  the JWT-fallback warning (`app/security.py:20-23`).
  Status: observability — `NOT IMPLEMENTED`.

## 9. Configuration (names only)

| Variable | Used by | Notes |
|---|---|---|
| `DATABASE_URL` | `app/database.py:7` | Postgres DSN; normalized to psycopg3 + `sslmode=require` unless already set (`app/database.py:12-40`) |
| `JWT_SECRET` | `app/security.py:17` | Signs web + OAuth JWTs; dev fallback if unset (§5) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `app/security.py:26` | Default 10080 (7 days) |
| `CORS_ORIGINS`, `MCP_ALLOWED_ORIGINS` | `app/config.py:49-63` | Exact origins; MCP var wins if set |
| `PUBLIC_BASE_URL`, `FRONTEND_BASE_URL`, `OAUTH_ISSUER_URL`, `MCP_RESOURCE_URL` | `app/config.py:24-46` | Hardcoded production defaults if unset (`app/config.py:11-12`) — a staging deploy that forgets these will mint tokens for the production audience |
| `MCP_ALLOWED_HOSTS` | `app/config.py:66-82` | Extra Host-header allowlist entries |
| `OAUTH_ACCESS_TOKEN_MINUTES`, `OAUTH_REFRESH_TOKEN_DAYS` | `app/config.py:85-98` | Clamped 5–60 min / 1–90 days |
| `PAT_RATE_LIMIT`, `PAT_RATE_WINDOW_SECONDS` | `app/deps.py:20-21` | Read once at import; default 120/60s |
| `AUTH_RATE_LIMIT`, `AUTH_RATE_WINDOW_SECONDS` | `app/ratelimit.py:6` | Read once at import; default 20/60s |
| `PORT` | `Dockerfile:30` | Uvicorn bind port |

Status: configuration wiring — `CONFIGURED BUT UNVERIFIED` for any live
environment; values were not inspected.

## 10. Tests and verification performed

Commands run for this audit (local, SQLite, no production access):

```text
DATABASE_URL= JWT_SECRET= PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -p no:cacheprovider -q
→ 48 passed
cd mcp_server && PYTHONDONTWRITEBYTECODE=1 ../.venv/bin/python -m pytest -p no:cacheprovider -q tests/test_client.py
→ 10 passed
```

Coverage shape: API CRUD/auth (`tests/test_api.py`, 6 tests), PATs
(`tests/test_api_tokens.py`, 3), Phase 2 fields (`tests/test_phase2.py`, 5),
Phase 3 writes/idempotency (`tests/test_phase3.py`, 4), Phase 4 OAuth/MCP
(`tests/test_phase4.py`, 8), Phase 5 analytics/archive
(`tests/test_phase5.py`, 6), health/DSN/diagnostic (13 across three files),
local MCP client (10). Limitations:

- Tests build schema with `Base.metadata.create_all` on SQLite
  (e.g. `tests/test_api.py:30`), **not** by running `migrations/*.sql` or
  `schema.sql` — model↔migration drift is untested (see
  [DATABASE_ARCHITECTURE.md](DATABASE_ARCHITECTURE.md)).
- `pytest.ini` sets `testpaths = tests`, so `mcp_server/tests/` is not run
  by the default suite.
- No CI workflow, `render.yaml`, or `vercel.json` exists in the repo
  (verified by file inventory); deployment wiring is
  `CONFIGURED BUT UNVERIFIED` from the repo alone. `docker-compose.yml`
  exists for local dev but bootstraps from the stale `schema.sql` only.
- No concurrency tests for OAuth redemption, quick-add races, or
  rate-limit behaviour across instances.

## 11. Phase verification (backend scope)

| Phase | Claim | Status | Evidence / gap |
|---|---|---|---|
| 1 | Hashed revocable PATs, JWT-only token management, dual bearer auth, scope + per-token rate limit | `VERIFIED IMPLEMENTED` | `app/models.py:184-206`, `app/routes.py:210-257`, `app/deps.py:70-147`; rate limit in-memory only |
| 1 | Local stdio MCP, 5 read tools, PAT from env, no direct DB | `VERIFIED IMPLEMENTED` | `mcp_server/server.py:30-92`, `mcp_server/client.py:130-135`; SDK `mcp==2.4.1`, `MCPServer` import (`mcp_server/requirements.txt`, `mcp_server/server.py:19`) |
| 2 | `users.timezone` IANA-validated; job `work_mode/tags/currency/description`; application `follow_up_due_at/next_step`; deadline vs follow-up separation | `VERIFIED IMPLEMENTED` | `app/models.py:38-40`, `app/models.py:100-109`, `app/models.py:149-151`, `app/schemas.py:26-60`; separation in `app/services/tracker_service.py:411-511` |
| 2 | Timezone-aware `applied_date` defaulting | `VERIFIED IMPLEMENTED` | `app/services/tracker_service.py:84-95`, `:609-613`; `app/routes.py:481-483` |
| 3 | `idempotency_keys` + `application_events` + `audit_logs` as separate tables; atomic quick-add; 409 on key reuse with different payload; duplicate warnings non-blocking | `VERIFIED IMPLEMENTED` | §6; `app/models.py:211-263` |
| 3 | `tracker:write` enforced on mutating endpoints, read token gets 403 | `VERIFIED IMPLEMENTED` for REST+MCP scope checks (`app/deps.py:108-114`, `app/mcp_remote.py:117-123`); but write PAT can also DELETE (§5) |
| 3 | 5 write MCP tools, no permanent deletion in MCP | `VERIFIED IMPLEMENTED` (tool list); REST DELETE caveat in §5 |
| 4 | Shared service layer, no internal HTTP self-calls for remote MCP | `PARTIALLY IMPLEMENTED` | §4 — generic CRUD bypasses the service layer and audit |
| 4 | Remote Streamable HTTP `/mcp`, strict Origin, OAuth 2.1 + PKCE S256, RFC 9728 metadata, audience validation, no PAT passthrough, per-request principal | `VERIFIED IMPLEMENTED` in code | §3, §5; concurrency/auth-method gaps listed in §5 |
| 4 | Local stdio MCP remains functional | `VERIFIED IMPLEMENTED` | 10 client tests pass; same 12 tool names as remote |
| 5 | Analytics service + `GET /analytics/overview` + `get_pipeline_analytics` | `VERIFIED IMPLEMENTED` with honesty caveats | §7 |
| 5 | Soft archive + REST archive/unarchive + MCP `archive_application`, archived excluded by default | `VERIFIED IMPLEMENTED` | `app/models.py:152-155`, `app/routes.py:565-588`, `app/services/tracker_service.py:786-821`, `include_archived` filters in search/list |
| 5 | 3 MCP resources + 3 prompts; `daily_triage` read-only/approval-first | `VERIFIED IMPLEMENTED` | `app/mcp_remote.py:324-361`, `app/services/prompt_templates.py:19-40`; resources served by guard, handlers fail closed (`app/mcp_remote.py:318-340`) |
| 5 | `GET /analytics/daily-triage` | `VERIFIED IMPLEMENTED` | `app/routes.py:701-707`, `app/services/analytics_service.py:297-391`; digest-count caveat §7 |

## 12. Top backend risks (ranked)

1. **High — Write PAT = full REST write+delete, unaudited.** §5.
2. **High (conditional) — Hardcoded JWT fallback secret** if `JWT_SECRET`
   is ever unset in production; one secret signs both web and OAuth
   tokens. §5. Deployed state `UNKNOWN / NEEDS VERIFICATION`.
3. **Medium — OAuth redemption races** (code, refresh, consent, grant)
   can double-issue tokens under concurrency. §5.
4. **Medium — Audit/event coverage holes** on the web CRUD path make
   analytics history incomplete and deletes untraceable. §4.
5. **Medium — `async def` OAuth handlers block the event loop** with sync
   DB work; `/mcp` has no rate limit and the scope guard buffers the
   entire request body unbounded (`app/mcp_remote.py:411-421`). §3.2.
6. **Medium — In-memory rate limits** (auth + PAT) reset on restart and
   multiply per instance; auth limiter may key on the proxy IP. §5.
7. **Low — Analytics/quick-add load-all patterns** and triple token
   verification per MCP write; fine at personal scale, linear after. §6–§7.
8. **Low — No structured logging/metrics/request IDs**; health endpoint
   reports ok without a database. §8.
