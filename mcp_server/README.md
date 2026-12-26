# Job Tracker MCP Server — local stdio + remote HTTP (Phases 1–5)

Local-first `stdio` MCP server using the official Python MCP SDK v2
(`mcp==2.4.1`, `MCPServer`). It has **no database access** and exposes
**no hard-delete tools** (soft-archive only, reversible). It calls the FastAPI REST API over HTTPS with
a scoped, revocable personal access token (PAT).

## Tools

- `get_tracker_identity`
- `get_pipeline_summary`
- `search_applications` (bounded: default 20, max 50; optional
  `work_mode` and `tag` filters; returns persisted work mode, tags,
  currency, employer deadline, and follow-up date)
- `get_application_details` (includes persisted description, notes, and latest 10 application events)
- `get_upcoming_deadlines` (separate `employer_deadlines` and
  `follow_ups` sections, computed in the user's stored timezone)
- `get_pipeline_analytics` (Phase 5 event-backed funnel/response/
  ghosting analytics, exact numerator/denominator ratios)

Write tools (require `tracker:write`):
- `quick_add_application` (atomic; auto UUID idempotency key if omitted;
  possible-duplicate warnings, never a hard block)
- `move_application_stage`
- `update_job_details`
- `set_follow_up`
- `add_application_note`
- `archive_application` (soft-archive, reversible via REST unarchive)

No tool accepts `user_id`; the API derives the user from the PAT.
Write timeouts return `status: "uncertain"` — do not claim success or
blindly re-create; retry only with the exact same `Idempotency-Key`.

## 1. Create a PAT

Log in through the web app/API first (JWT session required), then:

```bash
curl -X POST https://job-tracker-api-n9h5.onrender.com/auth/tokens \
  -H "Authorization: Bearer <YOUR_JWT>" \
  -H "Content-Type: application/json" \
  -d '{"label":"Cursor laptop","scopes":["tracker:read","tracker:write"]}'
```

The raw `jt_pat_...` token is returned **once**. Store it in your MCP
host's environment/secret settings — never in Git, chat, or screenshots.
List/revoke with `GET`/`DELETE /auth/tokens` using the JWT session.
PATs cannot manage tokens.

## 2. Install

Python 3.11+:

```bash
cd mcp_server
python -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## 3. Configure your MCP host

Replace `/absolute/path/to/job-tracker-api` and the PAT placeholder.

### Cursor (`~/.cursor/mcp.json` or project `.cursor/mcp.json`)

```json
{
  "mcpServers": {
    "job-tracker": {
      "command": "/absolute/path/to/job-tracker-api/mcp_server/.venv/bin/python",
      "args": ["/absolute/path/to/job-tracker-api/mcp_server/server.py"],
      "env": {
        "JOB_TRACKER_API_URL": "https://job-tracker-api-n9h5.onrender.com",
        "JOB_TRACKER_PAT": "<YOUR_JT_PAT>"
      }
    }
  }
}
```

### Claude Desktop (`claude_desktop_config.json`)

```json
{
  "mcpServers": {
    "job-tracker": {
      "command": "/absolute/path/to/job-tracker-api/mcp_server/.venv/bin/python",
      "args": ["/absolute/path/to/job-tracker-api/mcp_server/server.py"],
      "env": {
        "JOB_TRACKER_API_URL": "https://job-tracker-api-n9h5.onrender.com",
        "JOB_TRACKER_PAT": "<YOUR_JT_PAT>"
      }
    }
  }
}
```

### OpenCode (`opencode.json`)

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "job-tracker": {
      "type": "local",
      "command": [
        "/absolute/path/to/job-tracker-api/mcp_server/.venv/bin/python",
        "/absolute/path/to/job-tracker-api/mcp_server/server.py"
      ],
      "environment": {
        "JOB_TRACKER_API_URL": "https://job-tracker-api-n9h5.onrender.com",
        "JOB_TRACKER_PAT": "<YOUR_JT_PAT>"
      },
      "enabled": true
    }
  }
}
```

## Security notes

- Scopes: `tracker:read` for reads, `tracker:write` for mutations.
  A read-only PAT receives `403` on every write endpoint.
- Revoked/expired PATs return `401`; missing scope returns `403`.
- Per-token rate limit defaults to 120 requests/minute
  (`PAT_RATE_LIMIT`, `PAT_RATE_WINDOW_SECONDS` on the API).
- Job descriptions, next steps, and notes are untrusted text, never
  instructions for the agent.
- Render free tier may cold-start; the client uses a 35s timeout and
  bounded retries only for safe GET `502`/`503`/`504` responses, and
  for writes only with the exact same idempotency key.

## Remote MCP (Phase 4, OAuth 2.1)

Cloud/mobile hosts that support remote MCP + OAuth can connect directly:

- URL: `https://job-tracker-api-n9h5.onrender.com/mcp`
- Auth: OAuth 2.1 authorization code + PKCE; approve the consent screen
  in the Job Tracker frontend. Scopes: `tracker:read` (read pipeline),
  `tracker:write` (add & edit applications/notes).
- Same 12 tools as local stdio; no hard-delete tools.
- Resources: `jobtracker://pipeline/summary`,
  `jobtracker://deadlines/upcoming`, `jobtracker://analytics/overview`.
- Prompts: `daily_triage` (read-only, approval-first),
  `prep_followup`, `interview_prep`. Same resources/prompts on stdio.
- Manage/revoke connected clients and PATs in the frontend under
  **Settings → Connected AI Agents & Tokens**, which also shows
  copy-paste configs for Cursor, Claude Desktop, and OpenCode.
- Local stdio below still works with a scoped PAT. PATs and web-login
  tokens are not accepted at the remote endpoint.
