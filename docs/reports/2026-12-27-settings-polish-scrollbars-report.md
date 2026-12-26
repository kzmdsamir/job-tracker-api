# Settings UX refinement, mobile polish & desktop scrollbar fix

Date: 2026-12-27 · Branch: `feat/settings-polish-scrollbars` · Issue: #13
Scope: frontend only. No backend, database, OAuth, PAT, or MCP-server changes.

## Shipped on branch

- Desktop Settings: compact header with the new subtitle, connection overview
  card (endpoint, Copy endpoint, Streamable HTTP / OAuth 2.1 + PKCE /
  honest `Status: Configured`), Connection Mode + Permissions side-by-side
  row at >=1024px, accessible client tabs (roving tabindex, Arrow/Home/End
  keys), and a balanced 2-column workspace per client — configuration card
  left, numbered setup guide + collapsible troubleshooting right. All five
  existing clients are preserved (OpenCode V1.x default / V2.x toggle,
  Cursor, Claude Desktop, Codex, Custom Agent); only the selected client
  shows at a time.
- Mobile Settings (<=767px): tighter card padding, heading and section
  spacing; client tabs become a 3-column wrapping grid so no label clips at
  the right edge; config viewer wraps (`pre-wrap` + `overflow-wrap:anywhere`)
  inside the card with no horizontal scrollbar, while Copy still copies the
  exact raw unwrapped config. The 4-item bottom navigation is unchanged.
- Mobile Account + Log out: existing section reusing the `user` prop and
  `logout()` handler from `page.tsx` (no second cleanup, no token/OAuth
  revocation on web logout), visible only <=767px, hidden on desktop where
  the sidebar Logout stays. Bottom clearance above the fixed bottom nav.
- PAT create/copy-once/list/revoke and connected OAuth client list/revoke
  flows are untouched. `API_URL`/`MCP_URL` still come from `frontend/lib/api.ts`.

## Scrollbar root cause and fix

The bright-white native Windows scrollbars came from two gaps: no
`color-scheme` was declared, so native browser UI (scrollbar track/thumb)
stayed in light mode on the dark theme; and the kanban/column
`::-webkit-scrollbar-thumb` rules had no `::-webkit-scrollbar-track` rule,
so the track rendered as the default white strip.

Fix in `frontend/app/globals.css`, scoped to theme roots, `.kanban`,
`.columnBody`, `.mcpCodeViewer`, `.settingsTabs`, `.tableWrap`, `.drawerBody`:

- `color-scheme: light` on `:root`, `color-scheme: dark` on
  `html[data-theme="dark"]`, plus `--scroll-thumb` / `--scroll-thumb-hover`
  tokens per theme.
- Chromium/Edge/Safari: transparent track, muted rounded thumb
  (`border-radius: 999px`), muted-indigo hover.
- Firefox: `scrollbar-width: thin` + `scrollbar-color: var(--scroll-thumb) transparent`.
- Scrolling stays fully functional; nothing is hidden with
  `scrollbar-width: none`.

## Root horizontal overflow

The previous `html,body{overflow-x:clip}` mask was removed. Containment is
now structural: `min-width:0` / `max-width:100%` on the app shell, main,
panels, table wrap, drawer body, kanban and settings workspace children, so
intentional horizontal scrolling stays inside `.kanban` only.

Verified with headless Chromium (CDP, mocked API responses, sample data)
against the production build: `document.documentElement.scrollWidth <=
clientWidth` on Pipeline, Jobs, Applications, Companies, Analytics and
Settings at 320, 360, 375, 390, 414, 430, 768, 1024, 1366, 1440 and
1920px, in both dark and light themes (scrollWidth equalled clientWidth in
every combination). Kanban confirmed scrolling internally
(scrollWidth > clientWidth, `overflow-x:auto`). Screenshots captured:
desktop Settings (dark), mobile Settings top/config/Account (dark), desktop
Pipeline (dark, subtle themed column scrollbar).

## Official client schema checks

Re-verified against official docs; existing generators already matched, so
no schema change was needed:

- OpenCode (opencode.ai/docs/mcp-servers): V2 servers live under
  `mcp.servers.<name>` with `type:"remote"`, `url`, snake_case
  `oauth.scope`, timeout object, no `enabled` field; V1 (1.18.32) keeps the
  server directly under `mcp.<name>` with `enabled` and numeric timeout.
  The two structures remain strictly separate in the UI toggle.
- Cursor (cursor.com/docs/context/mcp): remote servers are
  `mcpServers.<name>.url` in `~/.cursor/mcp.json` or `.cursor/mcp.json`;
  OAuth is discovered (DCR + PKCE, RFC 9728), and an `auth` block is only
  for pre-registered static clients, so scope is chosen on the consent
  screen.
- Claude Desktop: the config file is stdio-only; remote connection is via
  Customize -> Connectors custom connector, or the `npx mcp-remote` bridge
  shown in the generated config (Node.js required).

## Tests and build

- `npm test` — extrasSync + mcpConfig passed, including new static
  regression assertions: color-scheme present, no root overflow masking,
  transparent scrollbar tracks, settings workspace/mode-scope grids, mobile
  tab grid, code-viewer wrapping, keyboard tab handler, mobile logout wiring.
  All generated client configs still parse and carry the exact endpoint and
  selected scopes, with no real PAT in any remote snippet.
- `npx tsc --noEmit` — exit 0.
- `npm run build` — Next.js 15.5.9 production build passed.
- Live read-only parity check before editing: production frontend HTTP 200,
  backend health v0.13.0, matching `main`.

## Remaining manual checks

- Owner visual check on a real phone and desktop (light + dark) after merge
  and deploy: Settings tabs, copy buttons, Account + Log out above the
  bottom nav, kanban scrollbar appearance on Windows.
- Merge to `main` is a separate decision; this branch is not deployed.

## Merge verification

- Merged to `main` as `01d1500` (branch commit `b5c9e0f`).
- CI green on `main`: run `51996772591` — backend + MCP tests and
  frontend build passed (Node.js 20 deprecation warnings only).
- Production frontend HTTP 200, backend health v0.13.0 after merge.
- Issue #13 closed after CI verification; owner visual check remains
  a manual follow-up.
