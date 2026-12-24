# MCP Phase 1 — local read-only server + scoped PATs — 2026-12-25

## Summary

Local-first, read-only `stdio` MCP integration backed by dedicated,
revocable personal access tokens on the FastAPI backend (v0.8.0).
No Streamable HTTP, OAuth, write tools, or delete tools in this phase.
Existing jobs/applications/companies/notes schemas are unchanged.

## Backend

- `api_tokens` table/model + migration
  `migrations/2026-12-25_api_tokens.sql` (run in Supabase before using
  PAT endpoints; existing JWT routes do not query this table).
- Only SHA-256 token hashes stored; raw token returned once at creation.
- `POST`/`GET`/`DELETE /auth/tokens` require a JWT login session;
  PATs cannot manage tokens.
- Bearer auth accepts JWT or `jt_pat_...`; PAT scopes enforced per
  method (`tracker:read` for GET, `tracker:write` for mutations),
  revoked/expired tokens rejected, `last_used_at` updated,
  per-token rate limit (default 120/min).
- `/auth/me` reports `auth_type` and scopes for identity checks.
- `/stats` adds overdue deadline and active/closed counts.
- Applications search accepts a `company` filter; jobs accept deadline
  range filters and deadline sorting for bounded deadline queries.

## MCP server (`mcp_server/`)

- Official Python MCP SDK v2 pinned: `mcp==2.4.1`
  (`from mcp.server import MCPServer`, stdio transport).
- Zero database access; HTTPS REST calls with `JOB_TRACKER_PAT` from
  the environment, 35s timeout, bounded retries only for safe GET
  502/503/504 responses, never for 401/403.
- Five read-only tools: `get_tracker_identity`,
  `get_pipeline_summary`, `search_applications` (max 50),
  `get_application_details`, `get_upcoming_deadlines`.
- No tool accepts `user_id`. Notes/next steps are marked untrusted text.
- `follow_up_due_at` is explicitly reported as not persisted yet.
- README includes Cursor, Claude Desktop, and OpenCode config snippets.

## Verification

- Backend pytest: 23 passed (PAT create/list/revoke, no secret leakage,
  user isolation, expired PAT 401, read-only PAT mutation 403).
- MCP client tests: 3 passed (pagination bounds, retry policy, timeout).
- Stdio smoke test: `tools/list` returned exactly the 5 read-only tools.

## Remaining deployment step

Run `migrations/2026-12-25_api_tokens.sql` in the Supabase SQL Editor,
then verify Render health reports v0.8.0 and create a read-only PAT
through a JWT session for local MCP use. Never paste the PAT into
Git, chat, or screenshots.
