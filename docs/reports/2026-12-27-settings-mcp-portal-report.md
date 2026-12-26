# Settings Developer MCP Portal + Mobile Logout — Report

Date: 2026-12-27 (Asia/Dhaka)
Issue: [#12](https://github.com/kzmdsamir/job-tracker-api/issues/12)
Branch: `feat/settings-mcp-portal` → merged to `main`
Commits: `32c8b1d` (portal), `0a73f94` (merge), `1b05b6b` + `df8dfd1` (timezone-flaky test assertion fixes)
Scope: frontend only. No backend, database, OAuth, PAT, or MCP-server changes. Counts only; no private data.

## What shipped

- Settings upgraded to a developer "Connect AI Agents" portal:
  - "How It Works" explainer: Web App vs Remote MCP (`/mcp`, OAuth 2.1) vs Local MCP (`stdio`, PAT); logout (browser only) vs revoke (disconnects an AI tool); free-tier cold-start note (~30–45s).
  - Connection overview: live MCP endpoint from `frontend/lib/api.ts` with Copy button; badges Streamable HTTP / OAuth 2.1 + PKCE / Status: Configured (honest status, no fake "Connected"); remote OAuth needs no PAT copy/paste.
  - Mode selector: Remote (OAuth, default) / Local (PAT).
  - Scope selector: Read-only `tracker:read` (default, least privilege) vs Read + Write `tracker:read tracker:write`, with allowed/disallowed lists; consent screen is final authority; snippets and auth commands regenerate on scope change.
  - 5 accessible client tabs (one panel at a time): OpenCode (V1 default + V2 toggle), Cursor, Claude Desktop, Codex, Custom Agent — each with verified official config format, file paths, numbered steps, auth instructions, verification prompt, troubleshooting.
  - Pure snippet generator `frontend/lib/mcpConfig.ts`; code viewer header (client · format · scope) with Copy + copied feedback; exact raw config copied.
  - Local mode preserved: PAT create (raw shown once + copy), list/revoke, OAuth clients list/revoke.
- Mobile Account section at bottom of Settings: avatar initials, name, email, browser-only logout note, Log out button (44px) reusing existing `logout()`; visible ≤767px, hidden ≥768px (no duplicate desktop logout), safe-area clearance above the 4-item bottom nav.
- `frontend/app/page.tsx` diff is 1 line: passes `user={user}` and `onLogout={logout}`; `logout()` untouched. All new CSS scoped under `.settings*` in `globals.css`. Custom CSS only, no Tailwind, no new dependencies.

## Verified official client schemas

- OpenCode V1: server under `mcp["job-tracker"]`, `type:"remote"`, `enabled`, `timeout:45000`, `oauth.scope`; `opencode mcp auth/list/logout/debug`.
- OpenCode V2: server under `mcp.servers["job-tracker"]`, no `enabled`, `timeout:{startup,catalog}`, snake_case OAuth fields, `/mcps` sign-in.
- Cursor: `mcpServers` + `url` in `~/.cursor/mcp.json` / `.cursor/mcp.json`; OAuth discovered from 401 (no invented auth block; scope chosen on consent screen).
- Claude Desktop: config file is stdio-only; remote via custom connector or `npx -y mcp-remote` bridge (Node required).
- Codex: TOML `[mcp_servers.job-tracker]`, `url`, timeouts, `scopes=[...]`; `codex mcp add --url`, `login`, `list`, `logout`, `/mcp`.
- Custom Agent: RFC 9728 metadata at `/.well-known/oauth-protected-resource/mcp` (verified backend route).

## Files changed

6 files, 252 insertions, 92 deletions (`32c8b1d`):
`frontend/components/SettingsView.tsx`, `frontend/lib/mcpConfig.ts` (new),
`frontend/tests/mcpConfig.test.mjs` (new), `frontend/app/globals.css`,
`frontend/app/page.tsx` (1 line), `frontend/package.json` (test script).
Plus `tests/test_hardening.py` assertion fixes (`1b05b6b`, `df8dfd1`).

## Tests and verification

- `npm test` — passed (extrasSync + mcpConfig: all clients × both scopes, JSON parses, V1 vs V2 placement, Codex TOML with no JSON, exact MCP URL + RFC 9728 URL, zero real PATs in remote snippets, mobile-logout wiring).
- `npx tsc --noEmit` — exit 0.
- `npm run build` — Next.js build passed.
- Live read-only: backend `/health` 200 (v0.13.0); unauthenticated `POST /mcp` → 401 OAuth challenge. No data mutated.
- CI on `main`: merge run and first fix run failed on timezone-flaky hardening-test assertions (stale-days, then median); both fixed; run `51991492566` on `df8dfd1` succeeded (backend + MCP + frontend).
- Production frontend: HTTP 200 after merge.

## Known limitations / owner checks

- Browser visual verification was NOT performed (no Playwright/Chromium in build environment); no screenshots. CSS is scoped/responsive by construction, unverified visually.
- Owner phone check: 5 tabs, copy buttons, Account + Log out above bottom nav, light + dark.
- Owner laptop check: OpenCode V1 config paste, `opencode mcp auth job-tracker`, approve read-only, verify `get_pipeline_summary`.
- Desktop: confirm no duplicate Logout in Settings; sidebar logout unchanged.
