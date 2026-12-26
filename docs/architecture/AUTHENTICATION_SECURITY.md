# Authentication & Security

Evidence-driven audit of identity, authorization, and trust boundaries in
`job-tracker-api` (version string `0.12.0`, `app/main.py:22`). Code is the
source of truth; roadmap/report claims were treated as unverified. No secret
values, raw tokens, DSNs, or PII appear in this document — only environment
variable **names** and safe descriptions.

Diagrams: [06-auth-flows.mmd](diagrams/06-auth-flows.mmd) ·
[13-data-flow-trust-boundaries.mmd](diagrams/13-data-flow-trust-boundaries.mmd) ·
Related: [MCP_ARCHITECTURE.md](MCP_ARCHITECTURE.md) ·
[MCP_TOOLS_RESOURCES_PROMPTS.md](MCP_TOOLS_RESOURCES_PROMPTS.md)

## Verification taxonomy (used verbatim)

- `VERIFIED IMPLEMENTED` — direct executable evidence in source/tests.
- `PARTIALLY IMPLEMENTED` — some logic exists; required behavior/edge cases/guards missing.
- `NOT IMPLEMENTED` — no implementation evidence in the repository.
- `CONFIGURED BUT UNVERIFIED` — config/wiring exists; runtime behavior not verified here.
- `PRODUCTION VERIFIED` — direct deployment/live-smoke evidence cited; never assumed.
- `UNKNOWN / NEEDS VERIFICATION` — repo lacks sufficient evidence (live DB, RLS, hosted secrets).

Nothing in this document is labelled `PRODUCTION VERIFIED`: this audit did
not contact the live deployment, and commit messages/reports are claims, not
proof. Live Render/Vercel/Supabase state is `UNKNOWN / NEEDS VERIFICATION`
throughout.

## 1. Principals and roles — do not conflate them

| Role | What it is here | Evidence | Status |
|---|---|---|---|
| Web user (JWT) | Browser session for the Next.js frontend; full `tracker:read` + `tracker:write`, plus token/consent management | `app/routes.py:137-155` (`login`, `login_form`), `app/deps.py:123-137` | `VERIFIED IMPLEMENTED` |
| PAT holder (local stdio MCP) | Scoped personal access token `jt_pat_…` sent as REST Bearer by `mcp_server/`; never manages tokens | `app/security.py:81-90`, `app/deps.py:70-121`, `mcp_server/client.py:129-149` | `VERIFIED IMPLEMENTED` |
| OAuth Authorization Server (AS) | This same FastAPI app: discovery, dynamic client registration, authorize/consent, token, revoke | `app/oauth.py:113-138` (metadata), `:142-193` (register), `:223-366` (authorize/consent), `:417-525` (token/revoke) | `VERIFIED IMPLEMENTED` |
| MCP Resource Server (RS) | Remote Streamable HTTP `/mcp`; validates audience-bound OAuth access tokens only | `app/mcp_remote.py:55-81` (`OAuthTokenVerifier`), `:147-164` (`AuthSettings`), `:366-379` (transport) | `VERIFIED IMPLEMENTED` |
| OAuth Client | External AI host that registers, runs Authorization Code + PKCE, stores refresh token | Server side only: `app/oauth.py:142-193`, `:202-219` (client auth) | `VERIFIED IMPLEMENTED` (server side); client behavior `UNKNOWN / NEEDS VERIFICATION` |
| Local stdio auth | No OAuth: PAT from `JOB_TRACKER_PAT` env, REST calls to the API; no DB access | `mcp_server/client.py:1-5`, `:129-135`; `mcp_server/server.py:251-252` (`transport="stdio"`) | `VERIFIED IMPLEMENTED` |
| Remote Streamable HTTP auth | OAuth 2.1 Bearer per request; PATs and web JWTs rejected | `app/oauth.py:593-640` (`verify_mcp_access_token`), `app/mcp_remote.py:97-129` | `VERIFIED IMPLEMENTED` |

Key separation properties, all verified in code:

- **No PAT passthrough to `/mcp`**: `verify_mcp_access_token` returns `None`
  for any token starting `jt_pat_` (`app/oauth.py:599-600`).
- **No web-JWT replay at `/mcp`**: OAuth decode requires `iss`, `aud`,
  `client_id`, `jti`, `exp`, `iat`, `sub` and `token_use="mcp_oauth_access"`
  (`app/security.py:123-137`); web JWTs carry none of these
  (`app/security.py:58-66`).
- **No OAuth-token replay as a web session**: `decode_access_token` rejects
  any payload containing `token_use`, `aud`, or `client_id`
  (`app/security.py:69-78`).
- **PATs cannot manage credentials**: `get_auth_context` returns 403 for PATs
  on `/auth/tokens`, `/oauth/clients`, and `…/oauth/authorize-requests…`
  (`app/deps.py:105-107`); those routes additionally depend on
  `get_jwt_user` (`app/deps.py:144-147`, `app/routes.py:213,232,246`,
  `app/oauth.py:296,318,357,530,554`).
- **Per-request principal, no global user**: remote handlers re-verify the
  `Authorization` header from their own request context and pass an explicit
  `Actor` into the service layer (`app/mcp_remote.py:84-129`;
  `app/services/tracker_service.py:48-76`). The only module-global auth state
  is rate-limit counters (`app/deps.py:22`, `app/ratelimit.py:7`) and the
  MCP mount object, which holds no user/session identity
  (`app/main.py:24-45`).

## 2. Passwords

`VERIFIED IMPLEMENTED` — `app/security.py:28-55`:

- PBKDF2-HMAC-SHA256, **600,000 iterations** (`_PBKDF2_ITERATIONS`, line 28),
  16-byte `secrets.token_bytes` salt per password (line 32).
- Stored format `pbkdf2_sha256$<iterations>$<b64 salt>$<b64 digest>`
  (lines 36-40) in `users.password_hash` (`app/models.py:36`); verification
  re-derives with the **stored** iteration count and compares with
  `hmac.compare_digest` (lines 43-55). Malformed hashes fail closed.
- Registration: password 8–128 chars (`app/schemas.py:77-84`), email
  normalized (strip + lowercase) and minimally validated (`app/schemas.py:70-74`);
  duplicate email → 409 (`app/routes.py:107-123`). Login accepts JSON
  (`/auth/login`) and OAuth2 form (`/auth/token`, for Swagger) via one
  `_authenticate` helper (`app/routes.py:126-155`).

Gaps (`PARTIALLY IMPLEMENTED` overall for account security):

- **No dummy-hash timing equalization**: unknown email short-circuits before
  `verify_password` (`app/routes.py:127-128`), so response timing can reveal
  whether an email is registered. The error message itself is generic
  (`"Invalid email or password"`).
- **No password change/reset, email verification, MFA, or breach-password
  check** anywhere in `app/routes.py` / `app/oauth.py` — `NOT IMPLEMENTED`.
- **Open registration** (`POST /auth/register`, no invite/allowlist): anyone
  can create an account. Isolation (§8) contains the blast radius, but
  combined with open OAuth client registration (§5) it enables throwaway
  accounts/clients at scale, throttled only by the in-memory IP limiter (§7).

## 3. Web JWT lifecycle

`VERIFIED IMPLEMENTED` with material caveats:

- HS256 (`app/security.py:24`), claims `sub` (user id), `email`, `iat`, `exp`
  only — no `iss`/`aud`/`jti`/scope claims (`app/security.py:58-66`).
  Decode pins `algorithms=["HS256"]`, so `alg=none`/algorithm-confusion is
  rejected by PyJWT (`app/security.py:71`).
- **Lifetime 7 days by default** (`ACCESS_TOKEN_EXPIRE_MINUTES`, default
  `10080`, `app/security.py:26`; asserted by
  `tests/test_health.py:41` `test_access_token_lifetime_is_seven_days`).
- **Storage: `localStorage`** under key `job_tracker_token`
  (`frontend/app/page.tsx:78,209-216`; consent page
  `frontend/app/oauth/consent/page.tsx:17,27,51`), sent as
  `Authorization: Bearer …` by `frontend/lib/api.ts:40-44`. Any XSS in the
  frontend origin therefore exfiltrates a 7-day, full-scope credential.
  No CSP/security-header configuration was found in `app/main.py` or
  `frontend/next.config.ts` (grep: no `Content-Security-Policy`,
  `Strict-Transport-Security`, `X-Frame-Options`) — `NOT IMPLEMENTED` in repo;
  hosted header behavior `UNKNOWN / NEEDS VERIFICATION`.
- **No revocation**: there is no logout endpoint, denylist, `jti`, or
  password-change invalidation; a leaked JWT is valid until `exp` (up to
  7 days, longer if the env var is raised — the value is not clamped,
  unlike the OAuth lifetimes in `app/config.py:85-98`). Logout is purely
  client-side token deletion (`frontend/app/page.tsx:216`).
- JWT principal is granted both scopes unconditionally
  (`app/deps.py:133-137`); scope granularity exists only for PAT/OAuth.

### Critical: dev fallback signing secret

`app/security.py:13-23` — if `JWT_SECRET` is unset **or empty**, the app
silently falls back to a hard-coded dev secret committed in this (public)
repo, logging only a warning. The same secret signs **both** web JWTs and
OAuth MCP access tokens (`app/security.py:66,120`). If production ever runs
without `JWT_SECRET` (misconfigured deploy, new environment, preview), anyone
who has read the repo can forge a web JWT for any `sub` and an OAuth access
token (subject to also knowing a valid `jti`/grant row — the DB check in
`app/oauth.py:606-625` limits OAuth forgery, but **web JWT forgery needs
nothing else**: `app/deps.py:123-132` only checks signature + user exists).
Whether production sets `JWT_SECRET` is `UNKNOWN / NEEDS VERIFICATION` from
the repo. Fix: fail fast at startup when `JWT_SECRET` is missing/short
outside an explicit dev flag; use distinct secrets (or asymmetric keys) for
web vs OAuth tokens. Severity: **Critical if unset in prod, High as a
standing footgun.**

## 4. Personal access tokens (PATs)

`VERIFIED IMPLEMENTED` — creation `app/routes.py:209-257`, verification
`app/deps.py:70-121`, model `app/models.py:184-208` (`api_tokens`):

- Generation: `jt_pat_` + `secrets.token_urlsafe(32)` (256-bit entropy)
  (`app/security.py:85-86`). Only `SHA-256(token)` hex is stored
  (`token_hash`, unique, `app/models.py:199`) plus a 12-char `token_prefix`
  lookup hint (`app/routes.py:219`). Raw token returned exactly once at
  creation (`app/routes.py:227`); list/get responses expose prefix/metadata
  only (`app/routes.py:196-206,230-239`; UI copy in
  `frontend/components/SettingsView.tsx:270-282`).
- Verification: prefix narrows candidates, `hmac.compare_digest` on hashes
  decides (`app/deps.py:75-95`) — including the shared-prefix candidate loop.
  Unsalted SHA-256 is acceptable here because the token itself is
  high-entropy; it would not be for passwords.
- Expiry/revocation: optional `expires_at` (must be future,
  `app/schemas.py:138-147`), `revoked_at` checked on every request
  (`app/deps.py:96-103`); revoke is owner-scoped and idempotent
  (`app/routes.py:242-257`). `last_used_at` updated + committed on **every**
  PAT request (`app/deps.py:119-120`) — a write per read; correct but a
  contention/DoS amplifier under load.
- Scopes: subset of `{tracker:read, tracker:write}`, non-empty
  (`app/schemas.py:129-136`). Enforcement is **method-based** in the
  dependency: GET/HEAD/OPTIONS need `tracker:read`, everything else needs
  `tracker:write` (`app/deps.py:108-114`), and write services re-check via
  `_require_write` (`app/services/tracker_service.py:79-81`). Consequence:
  a write PAT can call **REST hard deletes** (`DELETE /companies/{id}`,
  `/jobs/{id}`, `/applications/{id}`, `/notes/{id}` —
  `app/routes.py:331-338,459-466,591-598,658-665`) even though no MCP tool
  exposes deletion. "No delete tools" is a property of the MCP surface, not
  of the credential. Severity: **Medium** (scope broader than the MCP
  mental model; document or add a `tracker:delete`-style split).
- **Non-expiring by default in the UI**: Settings creates PATs with label +
  scopes only, no `expires_at` (`frontend/components/SettingsView.tsx:147-156`),
  and the API default is also no expiry (`app/schemas.py:119`). A leaked
  local PAT is valid until manually revoked. Severity: **Medium**.
- Rate limit: per-token, default 120/60 s (`PAT_RATE_LIMIT`,
  `PAT_RATE_WINDOW_SECONDS`, `app/deps.py:20-22,48-59,115`), in-memory
  sliding window — see §7 for single-instance limits.

## 5. OAuth 2.1 (remote MCP)

`VERIFIED IMPLEMENTED` for the core flow; several `PARTIALLY IMPLEMENTED`
edges below. AS and RS are the same process/deployment; the RS trusts only
tokens this AS issued (shared `JWT_SECRET`, DB `jti` record, live grant).

### Discovery / metadata

- RFC 9728 Protected Resource Metadata at
  `/.well-known/oauth-protected-resource` and `…/oauth-protected-resource/mcp`:
  `resource`, `authorization_servers`, `scopes_supported`,
  `bearer_methods_supported: ["header"]` (`app/oauth.py:103-116`).
- RFC 8414 AS metadata at `/.well-known/oauth-authorization-server`:
  endpoints, `response_types_supported: ["code"]`,
  `grant_types_supported: ["authorization_code","refresh_token"]`,
  `code_challenge_methods_supported: ["S256"]`, token/revocation auth
  methods `none` / `client_secret_basic` / `client_secret_post`
  (`app/oauth.py:119-138`). URLs derive from `PUBLIC_BASE_URL` /
  `OAUTH_ISSUER_URL` / `MCP_RESOURCE_URL` with hard-coded production defaults
  (`app/config.py:11-46`) — a mis-set env silently changes issuer/audience
  and breaks (or, if attacker-controlled, redirects) trust; values in prod
  are `UNKNOWN / NEEDS VERIFICATION`.

### Client registration (RFC 7591-style)

`POST /oauth/register` (`app/oauth.py:142-193`): **unauthenticated dynamic
registration**. Validates 1–10 redirect URIs (https, or http loopback only,
no fragment — `app/oauth.py:78-85`), grant/response types, auth method,
scopes subset of `{tracker:read, tracker:write}` (default read-only,
`app/oauth.py:69-75`). `client_id` is `jt_client_` + `token_urlsafe(24)`;
confidential clients get a `token_urlsafe(32)` secret stored as SHA-256 hex
(`app/oauth.py:171-182`), returned once with `Cache-Control: no-store`.

Risks: anyone can register a client with an arbitrary `client_name`
(truncated to 255 chars, line 170) — consent-screen impersonation ("Connect
&lt;trusted-sounding name&gt;?") is mitigated only by the redirect-URI display
and warning copy (`frontend/app/oauth/consent/page.tsx:103-143`). No client
expiry, cleanup, or registration proof; growth is bounded only by the
20/min/IP in-memory limiter on `/oauth/register` (`app/ratelimit.py:10`).
Severity: **Medium** (phishing/consent fatigue, DB growth).

### Authorize + consent

`GET /oauth/authorize` (`app/oauth.py:223-276`):

- Unknown client or **unregistered redirect URI → 400, never redirects**
  (lines 235-240). Exact string match against registered URIs (line 238).
- `response_type` must be `code`; **PKCE required, `S256` only** — missing
  challenge or `plain` → `invalid_request` redirect with `state` echoed
  (lines 249-252). `resource` (RFC 8707), if present, must equal the
  canonical MCP resource URL; if absent it defaults to it
  (`app/oauth.py:88-91,253-254,267`). Scopes must be valid and within the
  client's registered scopes (lines 255-260).
- Creates a pending `OAuthAuthorizationRequest` (`request_id` =
  `token_urlsafe(32)`, 15-min TTL, `app/oauth.py:47-48,262-271`) and 302s to
  the frontend consent page with only `request_id` in the URL.
- `state` is **optional** and merely echoed (lines 229,243-247,346-348);
  CSRF protection for the client rests on the client sending `state`/PKCE.
  The pending request is **not bound to any browser session or user** until
  approval: whoever holds `request_id` and a valid web JWT can view
  (`GET /oauth/authorize-requests/{id}`, JWT-only, `app/oauth.py:292-311`)
  and approve/deny it. That is the intended cross-device flow, but it also
  means a leaked/guessed link is a bearer capability for 15 minutes, and an
  attacker can initiate a flow and social-engineer the victim into approving
  the attacker's client (consent phishing). Classic CSRF is largely
  neutralized because approval requires an `Authorization` header from
  `localStorage`, not a cookie (`frontend/app/oauth/consent/page.tsx:37-48`);
  there is no separate CSRF token, and none is needed under header auth.
- Approve (`app/oauth.py:314-350`): JWT-only; upserts the
  `(user_id, client_id, resource)` grant — **overwriting scopes and clearing
  `revoked_at`** (lines 322-335) — mints a single-use code
  (`token_urlsafe(32)`, SHA-256 stored, 10-min TTL, lines 336-343), marks the
  request decided, returns `redirect_url` JSON for the SPA to navigate to.
  Deny similarly returns `error=access_denied` (lines 353-366). Decided or
  expired requests → 404/410 (`app/oauth.py:279-289`).
- **Race**: `_pending_request` check-then-act is not atomic; two concurrent
  approvals of the same `request_id` can both pass the `decided_at` check
  and mint two codes. Same pattern for code exchange and refresh rotation
  (below). No row locks / conditional updates in `app/oauth.py`. Severity:
  **Low–Medium** (requires the legitimate approver/token holder racing
  themselves or a thief racing the owner within the TTL).

### Token endpoint

`POST /oauth/token` (`app/oauth.py:417-500`): client resolved from form
`client_id` or Basic header; confidential clients authenticated by
constant-time SHA-256 secret compare, public clients (`none`) unauthenticated
by design (`app/oauth.py:202-219,421-432`). `resource`, if present, must
match canonical (lines 433-434).

- `authorization_code`: code hash lookup; client match, unused, unexpired,
  exact `redirect_uri` match, and PKCE S256 verifier (43–128 chars,
  constant-time compare, `app/security.py:140-145`) all required before
  `used_at` is set and tokens issued in one commit
  (`app/oauth.py:436-458`). Grant revocation is **not** re-checked at
  exchange — but the issued access token still fails RS verification if the
  grant is revoked (`app/oauth.py:619-625`), and refresh fails too
  (lines 474-480), so the window is inert.
- `refresh_token`: rotation on every use — new pair issued in the same
  family, old token revoked with `replaced_by_id` linkage
  (`app/oauth.py:460-498`, `_issue_tokens` `:370-405`). **Reuse detection**:
  presenting any revoked refresh token revokes the whole family
  (`app/oauth.py:467-471`, `_revoke_family` `:408-414`). Scope may only
  narrow, never widen (lines 481-489); note the narrowed scope is persisted
  on the successor refresh token, so narrowing is permanent for that family.
- Lifetimes: access token default 30 min, clamped 5–60
  (`OAUTH_ACCESS_TOKEN_MINUTES`, `app/config.py:85-90`); refresh default
  30 days, clamped 1–90 (`OAUTH_REFRESH_TOKEN_DAYS`, `app/config.py:93-98`).
  Each rotation resets the refresh expiry (sliding 30-day window, no absolute
  family cap) — an actively used grant can live indefinitely until revoked.
- Access tokens are JWTs (`iss`, `aud`=resource, `sub`, `client_id`,
  `scope`, `token_use`, `jti`, `iat`, `exp` — `app/security.py:98-120`)
  **plus** a DB row keyed by `jti` (`app/models.py:341-353`), enabling
  immediate revocation. RS verification checks signature/issuer/audience,
  DB record existence/revocation/expiry, `sub`/`client_id`/`resource`
  consistency with the row, and a live grant; scopes are taken from the DB
  row, not the JWT claim (`app/oauth.py:593-640`). Good defense in depth.
- Residual: reuse/family revocation and `/oauth/revoke` of a refresh token
  revoke **refresh tokens only** (`_revoke_family`, `app/oauth.py:408-414`);
  already-issued access tokens from that family stay valid until expiry
  (≤60 min) unless the grant/client is revoked. Approving a narrower scope
  set likewise does not revoke older broader access-token rows; their DB
  scopes remain authoritative until expiry. Severity: **Low** (bounded by
  short access lifetime), but document it.

### Revocation & connected apps

- `POST /oauth/revoke` (`app/oauth.py:503-525`): revokes the refresh family
  and/or the access-token `jti`; always 200 (RFC 7009). **No client
  authentication or ownership check** — possession of the token is the only
  credential. That matches RFC 7009's spirit for the token holder, but a
  leaked token can also be used to DoS the legitimate client, and metadata
  advertises revocation auth methods the endpoint does not enforce
  (`app/oauth.py:135-137` vs `:504-525`). Severity: **Low**.
- Connected-apps UI/API: `GET /oauth/clients`, `DELETE /oauth/clients/{id}`
  are JWT-only and owner-scoped; delete revokes grant + all access/refresh
  rows for that `(user, client)` in one commit (`app/oauth.py:528-577`;
  UI `frontend/components/SettingsView.tsx:189-208`). Re-approval resurrects
  the grant (see approve above) — expected, but worth knowing.

## 6. CORS, Origin, and transport security

`VERIFIED IMPLEMENTED` (with defaults to review):

- CORS allowlist is exact origins only, `allow_credentials=False`, explicit
  methods/headers, `Mcp-Session-Id`/`WWW-Authenticate` exposed
  (`app/main.py:91-102`). Origin list: `MCP_ALLOWED_ORIGINS` if set, else
  `CORS_ORIGINS` + frontend base URL + **`http://localhost:3000` and
  `http://127.0.0.1:3000` always appended** (`app/config.py:49-63`) — i.e.
  production trusts any local dev server origin by default. With bearer (not
  cookie) auth the impact is limited, but a malicious local page could call
  the API if it somehow obtained a token; remove localhost from prod via
  `MCP_ALLOWED_ORIGINS`. Note `MCP_ALLOWED_ORIGINS`, when set, replaces the
  list for **all** routes (CORS + Origin guard + MCP transport), not just MCP.
  If `CORS_ORIGINS` were set to `*`, CORS would allow any origin on
  non-guarded REST routes while the strict guard below still blocks
  `/auth`, `/oauth`, `/mcp`, `/.well-known` — hosted values
  `UNKNOWN / NEEDS VERIFICATION`.
- Strict Origin guard: browser requests with a disallowed `Origin` to
  `/mcp`, `/oauth/`, `/auth/`, `/.well-known/` get 403; no-Origin
  (non-browser MCP hosts) pass (`app/main.py:68-88`). This is the
  DNS-rebinding/CSRF belt; the MCP transport adds its own host/origin
  validation (`enable_dns_rebinding_protection`, `validate_host`,
  `validate_origin`, `app/mcp_remote.py:366-379`) with allowed hosts from
  configured URLs + localhost/testserver (`app/config.py:66-82`).
- TLS is terminated by the host (Render/Vercel defaults in
  `app/config.py:11-12`); the app itself sets no HSTS. Local stdio client
  defaults to the https API URL but honors `JOB_TRACKER_API_URL` verbatim —
  an `http://` value would send the PAT in cleartext
  (`mcp_server/client.py:129-149`). Severity: **Low** (operator footgun).
- Database URL: Postgres URLs get `sslmode=require` injected if absent
  (`app/database.py:12-40`); `/health/db` returns only a coarse error
  category, never URL/credentials (`app/database.py:43-146`). Whether the DB
  role is least-privilege / RLS-protected is
  `UNKNOWN / NEEDS VERIFICATION` — **no RLS policies exist in this repo**
  (grep for `CREATE POLICY`/`ENABLE ROW` across `app/`: none), so isolation
  rests entirely on application-level `user_id` scoping (§8) and the
  secrecy of `DATABASE_URL`. Direct DB access bypasses every control in
  this document.

## 7. Rate limiting & abuse resistance

`PARTIALLY IMPLEMENTED`:

| Surface | Limit | Key | Evidence |
|---|---|---|---|
| `/auth/login`, `/auth/register`, `/auth/token`, `/oauth/token`, `/oauth/register`, `/oauth/revoke` | 20/60 s default (`AUTH_RATE_LIMIT`, `AUTH_RATE_WINDOW_SECONDS`) | `(client IP, path)` | `app/ratelimit.py:6-15`, wired `app/main.py:91` |
| PAT-authenticated REST | 120/60 s default per token | token id | `app/deps.py:20-22,48-59` |
| Remote `/mcp` (OAuth) | **none** | — | no limiter in `app/mcp_remote.py` / `app/main.py` |
| JWT REST, `/oauth/authorize`, consent approve/deny, `/oauth/clients` | **none** | — | — |

All limiters are **in-process `defaultdict(deque)`** — they reset on restart,
do not share across instances/workers, and grow unboundedly with distinct
keys (no eviction of idle deques). Behind a proxy, `request.client.host`
may be the proxy address (collapsing all users into one bucket → self-DoS)
or a forwarded value depending on server flags not present in this repo —
`UNKNOWN / NEEDS VERIFICATION`. There is no per-account login lockout, no
CAPTCHA, and no body-size limit: `McpWriteScopeGuard` buffers the **entire**
POST body in memory before authentication (`app/mcp_remote.py:407-421`),
so an unauthenticated client can force large allocations on `/mcp`
(platform limits may intervene — `UNKNOWN / NEEDS VERIFICATION`).
Severity: **Medium** for the unthrottled MCP surface + unbounded body read;
**Low–Medium** for limiter topology.

## 8. Multi-user isolation (IDOR audit)

`VERIFIED IMPLEMENTED` at the application layer. Every user-owned lookup
traced scopes by the authenticated principal and returns **404** (not 403)
for other users' rows, avoiding existence oracles:

- Ownership primitives: `get_company` (`app/services/tracker_service.py:141-147`),
  `own_job` (`:150-157`), `own_application` via join to `jobs.user_id`
  (`:160-169`). Applications/notes have no `user_id` column
  (`app/models.py:132-181`); ownership is transitive through the job.
- Nested FKs validated: job create/patch check `company_id` ownership
  (`app/routes.py:352-353`; `app/services/tracker_service.py:746-747`);
  application create checks `job_id` (`app/routes.py:480`); note
  patch/delete join application→job→user (`app/routes.py:632-665`);
  notes/events list first proves application ownership, events also filter
  `user_id` (`app/routes.py:543-549,623-629`;
  `app/services/tracker_service.py:369-390` — notes query there relies on
  the preceding `own_application` call, line 370).
- Lists/search/stats/analytics/deadlines all filter `Job.user_id == user.id`
  (e.g. `app/routes.py:286,398`; `app/services/tracker_service.py:231-284,322-327,422-447`;
  `app/services/analytics_service.py:59-75`). `company_id` filter on
  `GET /jobs` is ANDed with the owner filter, so a foreign id yields an
  empty page, not data (`app/routes.py:398,413-414`).
- Tokens/grants: PAT list/revoke owner-scoped (`app/routes.py:234-254`);
  OAuth client list/revoke owner-scoped (`app/oauth.py:531-560`);
  idempotency keys scoped `(user_id, operation, key)`
  (`app/services/tracker_service.py:541-548`, unique constraint
  `app/models.py:213`).
- MCP tools take no `user_id` parameter; identity comes only from the
  credential (local: PAT→REST; remote: OAuth principal). A prompt-injected
  `application_id` belonging to another user 404s like any IDOR attempt.
- Tests: `tests/test_api.py:207` `test_user_isolation`, `:230`
  company isolation; `tests/test_api_tokens.py:120` PAT isolation;
  `tests/test_phase3.py:142`; `tests/test_phase4.py:243` concurrent
  per-request isolation. (Test existence cited; this audit did not re-run
  the suite — see §11.)

Residual notes:

- `_patch_application` takes a `SELECT … FOR UPDATE` lock on the application
  row **before** the ownership check (`app/services/tracker_service.py:670-674`).
  No data leaks (ownership is checked immediately after), but an attacker can
  briefly lock another user's row — a minor cross-tenant DoS/timing signal.
  Severity: **Low**.
- Integer sequential IDs everywhere make enumeration cheap; the 404-uniform
  responses and auth requirement are the mitigations. No UUIDs for
  user-facing resources.
- Isolation is application-enforced only; no RLS in repo (§6). A single
  missing `user_id` filter in future code is a cross-tenant breach — the
  shared service layer (`app/services/tracker_service.py`) is the right
  chokepoint and currently holds.

## 9. Prompt-injection surface

`PARTIALLY IMPLEMENTED` — labeling and instruction hierarchy are present;
nothing can make an LLM host *obey* them, so scope minimization is the real
control.

Untrusted text flows: job `description` (≤10,000 chars,
`app/schemas.py:205,237,379`), `next_step` (**no length cap** in
`app/schemas.py:273,280,377`), note bodies (no length cap,
`app/schemas.py:311-325`), titles/company names, event summaries (reason
text embedded, `app/services/tracker_service.py:685-690`), archive reasons.
These return to AI hosts via tools/resources/prompts (see
[MCP_TOOLS_RESOURCES_PROMPTS.md](MCP_TOOLS_RESOURCES_PROMPTS.md)).

Defenses present:

- Server instructions + tool descriptions state text is data, not
  instructions (`app/mcp_remote.py:151-155,186`; `mcp_server/server.py:53-58`).
- Structured markers: `untrusted_text: true` on notes,
  `untrusted_text_fields: ["next_step","job.description","notes[].body"]`
  on details (`app/services/tracker_service.py:400-408`;
  `mcp_server/client.py:381-418`), analytics/triage equivalents
  (`app/services/analytics_service.py:124,286-287,390`).
- Prompts embed an explicit ignore-instructions note before the JSON
  snapshot, cap embedded JSON at 12,000 chars, and `daily_triage` is
  read-only/approval-first (`app/services/prompt_templates.py:13-67`;
  local mirror `mcp_server/server.py:187-248`). Digest markdown strips
  brackets/backticks and truncates titles (`app/services/analytics_service.py:291-294,366-375`).
- Blast-radius limits: read scope cannot write (403 + rejected audit row,
  `app/mcp_remote.py:117-123,510-556`); no hard-delete tool on either MCP
  surface; archive is reversible; quick-add is idempotent. A successful
  injection against a **write**-scoped agent can still create/modify/archive
  the victim's own applications and notes — there is no per-action human
  confirmation inside the server; that gate lives in the host/user.

Gaps: remote serializers return `next_step`/description **untruncated**
(`app/services/tracker_service.py:190-217`) while the local client truncates
most fields (`mcp_server/client.py:35-103`) — larger injection payloads and
context exhaustion remotely. JSON embedding in prompts is not fenced/escaped
beyond `json.dumps`; a crafted note can still visually break out of the
snapshot for a naive model. Treat all returned text as hostile regardless
of markers. Severity: **Medium** (inherent to write-scoped agents; mitigated,
not solved).

## 10. Auditability & logging

`PARTIALLY IMPLEMENTED`:

- `audit_logs` records actor type (`web_jwt`/`mcp_pat`/`mcp_oauth`), token
  id/label or OAuth client/token id, action, resource, outcome
  (`app/models.py:243-263`; `app/services/tracker_service.py:118-137`).
  Covered: quick-add, stage move, follow-up, job update, note add,
  archive/unarchive, and scope-rejected remote writes
  (`app/services/tracker_service.py:631,698,762,780,802,819`;
  `app/mcp_remote.py:117-119,528-536`). `application_events` is the separate
  business history (`app/models.py:226-240`).
- Not audited: logins (success/failure), registration, PAT create/revoke,
  OAuth register/consent/token/revoke, reads, REST deletes, company/job/
  application CRUD outside the service functions above, PAT scope rejections
  in `app/deps.py:113-114` (no audit row), JWT failures. There is no audit
  read API/UI in the repo.
- Application logging is nearly absent: the only logger call is the
  `JWT_SECRET` fallback warning (`app/security.py:11,20-23`). No structured
  request/auth logging, no alerting hooks in repo — hosted log behavior
  `UNKNOWN / NEEDS VERIFICATION`. Secrets are not logged by any code path
  traced; error responses avoid echoing credentials (PAT errors in
  `mcp_server/client.py:23-28,164-172`; DB health categories §6).

## 11. Environment variables (names only)

| Name | Purpose | Default behavior in code |
|---|---|---|
| `JWT_SECRET` | Signs web JWTs **and** OAuth access tokens | **Dev fallback if unset — see §3** (`app/security.py:16-23`) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Web JWT lifetime | `10080` (7 days), unclamped (`app/security.py:26`) |
| `DATABASE_URL` | Postgres DSN | Unset → DB endpoints 503 (`app/database.py:7,115-133`) |
| `CORS_ORIGINS`, `MCP_ALLOWED_ORIGINS`, `MCP_ALLOWED_HOSTS` | Origin/host allowlists | §6 (`app/config.py:49-82`) |
| `PUBLIC_BASE_URL`, `FRONTEND_BASE_URL`, `OAUTH_ISSUER_URL`, `MCP_RESOURCE_URL` | Issuer/resource/consent URLs | Hard-coded prod defaults (`app/config.py:11-46`) |
| `OAUTH_ACCESS_TOKEN_MINUTES`, `OAUTH_REFRESH_TOKEN_DAYS` | OAuth lifetimes | 30 min (5–60), 30 d (1–90) (`app/config.py:85-98`) |
| `PAT_RATE_LIMIT`, `PAT_RATE_WINDOW_SECONDS` | Per-PAT limit | 120/60 s (`app/deps.py:20-21`) |
| `AUTH_RATE_LIMIT`, `AUTH_RATE_WINDOW_SECONDS` | Per-IP auth limit | 20/60 s (`app/ratelimit.py:6`) |
| `JOB_TRACKER_PAT`, `JOB_TRACKER_API_URL` | Local stdio client | PAT required; API URL defaults to prod https (`mcp_server/client.py:129-135`) |

`.env.example` documents most of these with placeholders; actual hosted
values are `UNKNOWN / NEEDS VERIFICATION`.

## 12. Risk register (security)

| # | Severity | Issue | Evidence |
|---|---|---|---|
| S1 | Critical if unset in prod / High | Hard-coded fallback `JWT_SECRET`; same secret for web + OAuth | `app/security.py:13-23,66,120` |
| S2 | High | 7-day full-scope JWT in `localStorage`, no revocation, no CSP in repo | `app/security.py:26`; `frontend/app/page.tsx:78,209`; `app/deps.py:133-137` |
| S3 | Medium | Write PAT can hard-delete via REST; MCP "no delete" ≠ credential property | `app/deps.py:108-114`; `app/routes.py:331-338,459-466,591-598,658-665` |
| S4 | Medium | PATs non-expiring by default (API + UI) | `app/schemas.py:119`; `frontend/components/SettingsView.tsx:154-156` |
| S5 | Medium | Open registration + open dynamic OAuth client registration, name spoofing | `app/routes.py:107-123`; `app/oauth.py:142-193` |
| S6 | Medium | No rate limit on `/mcp`/JWT/authorize; in-memory limiters; unbounded MCP body buffering pre-auth | `app/ratelimit.py:6-15`; `app/deps.py:20-22`; `app/mcp_remote.py:407-421` |
| S7 | Medium | Prompt injection against write-scoped agents; untruncated remote text fields | §9; `app/services/tracker_service.py:190-217` |
| S8 | Medium | No RLS in repo; isolation is app-layer only; DB credential = total bypass | §6, §8 |
| S9 | Low–Medium | Check-then-act races: consent approve, code exchange, refresh rotation | `app/oauth.py:279-350,436-498` |
| S10 | Low | Refresh-family revocation leaves access tokens valid ≤60 min; scope narrowing doesn't revoke broader rows | `app/oauth.py:408-414,322-335` |
| S11 | Low | `/oauth/revoke` unauthenticated despite advertised auth methods | `app/oauth.py:135-137,503-525` |
| S12 | Low | Login timing oracle (no dummy hash); no lockout/MFA/reset | `app/routes.py:126-134` |
| S13 | Low | Cross-tenant row lock before ownership check | `app/services/tracker_service.py:670-674` |
| S14 | Low | localhost origins always trusted by default; `http://` PAT URL footgun | `app/config.py:56-63`; `mcp_server/client.py:129-149` |
| S15 | Low | Audit gaps: auth events, token management, deletes, reads unlogged | §10 |

## 13. Test evidence (existence, not re-run)

Security-relevant tests present in repo: `tests/test_api.py:50,87,207,230,241`
(register/login, protected routes, isolation, auth rate limit);
`tests/test_api_tokens.py:82,120,152` (PAT lifecycle/no leakage, isolation/
read-only, expiry/write); `tests/test_health.py:28,41,49` (CORS exact origins,
7-day JWT); `tests/test_phase3.py:117,142` (read-PAT 403, isolation);
`tests/test_phase4.py:141,155,202,219,243,271,308` (metadata/challenge, PKCE,
write 403 + audit, PAT/JWT rejection at `/mcp`, concurrent isolation,
refresh reuse + client revocation, Origin guard/no delete tools);
`tests/test_phase5.py:381` (read scope resources vs archive);
`mcp_server/tests/test_client.py:57,222,243` (retry policy, idempotency,
uncertain writes). This audit was read-only and did not execute the suite;
pass/fail status is therefore `UNKNOWN / NEEDS VERIFICATION` here, and no
`PRODUCTION VERIFIED` claim is made.

## 14. Recommended fixes (priority order)

1. Fail fast without a strong `JWT_SECRET`; split web/OAuth signing keys.
2. Shorten web JWT (or add server-side session/revocation + `jti` denylist);
   move token to `HttpOnly` cookie or add strict CSP; add security headers.
3. Default PAT expiry (e.g. 90 days) in API + UI; consider excluding DELETE
   from `tracker:write` or adding an explicit delete scope.
4. Rate-limit `/mcp` per OAuth client/user and cap request body size before
   buffering; move limiters to shared storage if scaling beyond one instance.
5. Atomic conditional updates for consent/code/refresh single-use semantics;
   revoke access rows on refresh-reuse and scope narrowing.
6. Audit auth/token-management events; add login dummy-hash + per-account
   throttling; consider invite-only registration for a personal deployment.
7. Truncate remote MCP text fields like the local client; cap `next_step`/
   note length in schemas.
