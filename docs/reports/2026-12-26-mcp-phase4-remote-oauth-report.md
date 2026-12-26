# MCP Phase 4 — Remote Streamable HTTP + OAuth 2.1 (v0.11.0)

Date: 2026-12-26 · Issue: #9 · Commit: `193fce0`

## What shipped in code

- **Shared service layer** (`app/services/tracker_service.py`): pipeline
  summary, search, details, deadlines, quick-add, stage move, job update,
  follow-up, and notes as single transactional functions. REST routes and
  remote MCP tools are thin wrappers; local stdio keeps calling REST, so
  all three surfaces share ownership/scope/audit rules. No internal HTTP
  self-calls from remote MCP.
- **Remote MCP** (`app/mcp_remote.py`, mounted at `/mcp`): Streamable
  HTTP, stateless, JSON responses, same 10 tools as stdio, no
  delete/archive tools. Pinned MCP SDK v2 `MCPServer` (`mcp==2.4.1`);
  FastAPI/Pydantic/Uvicorn upgraded to versions compatible with the SDK's
  Starlette (`fastapi==0.168.5`, `pydantic==2.14.4`, `uvicorn==0.58.0`).
- **Per-request identity**: SDK bearer middleware validates the token
  audience/resource; every tool handler re-verifies its own request's
  Authorization header against the DB (revocation + grant) before running
  service work in a worker thread with its own session. No global user,
  no MCP session identity.
- **OAuth 2.1** (`app/oauth.py`): authorization code + PKCE S256 required,
  dynamic client registration, frontend consent screen showing client,
  redirect URI, and exact scopes (`tracker:read` = "Read your job
  pipeline", `tracker:write` = "Add & edit applications/notes"),
  RFC 9728 protected-resource metadata
  (`/.well-known/oauth-protected-resource/mcp`), authorization-server
  metadata, 30-minute audience-bound access tokens recorded by `jti`,
  rotating refresh tokens with family reuse detection, RFC 7009
  revocation, and connected-client revocation that immediately kills
  access + refresh tokens. Only hashes of codes/refresh tokens/client
  secrets are stored.
- **Token separation**: PATs and web-login JWTs return 401 at `/mcp`;
  OAuth access tokens return 401 on REST. Audience-mismatch tokens are
  rejected. `tracker:read` calling a write tool gets HTTP 403 plus an
  `audit_logs` row with `actor_type="mcp_oauth"`, `outcome="rejected"`,
  client id, and token id.
- **Origin/CORS**: exact configured origins only (frontend + localhost by
  default, `MCP_ALLOWED_ORIGINS` to extend); disallowed browser Origins
  on MCP/auth routes get 403; no wildcard. Unauthenticated `/mcp`
  returns 401 with `WWW-Authenticate` pointing at the protected-resource
  metadata.
- **Frontend**: Settings → Connected AI Agents & Tokens (PAT
  create/list/revoke with raw token shown once, OAuth clients
  list/revoke, Cursor/Claude Desktop/OpenCode snippets for remote OAuth
  and local stdio) and `/oauth/consent` route. Production build passed;
  consent route verified live (HTTP 200 with consent UI).

## Tests

- Backend: **42 passed** (34 existing regression + 8 new Phase 4).
  Phase 4 covers metadata/401 challenge, PKCE missing/wrong/reuse,
  remote write + OAuth audit attribution, read-scope 403 + rejected
  audit, PAT/web-JWT/audience rejection both directions, concurrent
  two-user isolation, refresh rotation + reuse family revocation +
  client revocation, Origin guard, and exactly 10 tools with no delete.
- Local stdio MCP client: **8 passed** (unchanged).
- Frontend: `npm run build` and `npm test` passed.

## Production status — verified 2026-12-26

- Migration `2026-12-26_phase4_oauth_remote_mcp.sql` run in Supabase;
  backend deployed on Render: `/health` v0.11.0, `/health/db` ok.
- Frontend live on Vercel; `/oauth/consent` HTTP 200.
- Protected-resource + authorization-server metadata live with
  `tracker:read` / `tracker:write` scopes and S256.
- **Live OAuth smoke (throwaway account, counts only):** unauthenticated
  `/mcp` 401 with `WWW-Authenticate` resource metadata; disallowed
  Origin 403; dynamic client registration 201; authorize 302 to
  consent; consent info 200; approve 200; wrong PKCE verifier 400;
  token 200 (`tracker:read`); MCP initialize 200; `tools/list` exactly
  10 tools, no delete; identity + pipeline summary 200; read-scope
  write attempt 403; web JWT at `/mcp` 401; OAuth token on REST 401;
  refresh rotation 200 and MCP still works; client revoke 204;
  subsequent MCP call 401.
- Issue #9 checklist ticked and closed after this smoke passed.
