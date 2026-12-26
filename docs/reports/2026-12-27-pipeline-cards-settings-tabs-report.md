# Desktop Pipeline Cards + Tabbed Settings Workspace — 2026-12-27

Branch: `feat/pipeline-cards-settings-tabs` · Issue: #14 · Frontend only, not merged to main.

## Task A — Desktop pipeline cards (>=768px)
- Card anatomy locked: avatar + 2-line-clamped title (reserved 2-line height so company rows align) + single-line company ellipsis + overflow menu pinned top-right.
- Metadata: uniform 22px chips, location chip capped at 118px with ellipsis + tooltip, desktop shows first 2 tech tags + `+N` pill (full tag list in tooltip; stored tags never discarded). Mobile keeps 3 tags + its own `+N`.
- NEXT strip: label + text clamped to 2 lines on desktop, full text in tooltip and in the existing inline editor; stored text untouched.
- Footer locked to card bottom (`margin-top:auto`): Saved/Applied date left, stage pill right, hairline above.
- Geometry: `min-height:198px`, 14px padding, 9px gaps. Sample-data card heights at 1440px: 198–260px (was 198–280px before the tag/NEXT caps in the same session).
- Drag-and-drop, stage dropdown, overflow menu, column/board scrolling unchanged (no handler changes).
- Mobile pipeline (<=767px): all card refinements scoped inside `@media (min-width:768px)`; mobile screenshot regression-checked, 4-item bottom nav intact.

## Task B — Tabbed Settings workspace
- Internal tab bar under the Settings heading (subtitle: "Manage your job tracker and connected AI agents.", Refresh kept right): **Developer MCP** (default), **Personal Access Tokens**, **Connected Apps**, **Account**. No placeholder tabs.
- Only the active tab's panel renders (`role=tablist/tab/tabpanel`, roving tabindex, Arrow/Home/End). Component state is preserved across switches (verified: typed PAT label survives tab round-trip).
- Developer MCP: connection overview, Remote/Local mode, Read-only/Read+Write scopes, 5 client tabs (OpenCode V1 default/V2, Cursor, Claude Desktop, Codex, Custom), config copy, setup + troubleshooting — unchanged behaviour, moved under the tab.
- Personal Access Tokens: create form, one-time raw token + copy, token list with prefix/scopes/dates, revoke with confirm dialog.
- Connected Apps: OAuth client list (name, client ID, redirect URIs, scopes, dates), revoke/disconnect.
- Account: avatar/initials, name, email, browser-only logout note, Log out reusing the existing `logout()` handler (no token revocation). Visible on desktop and mobile; sidebar logout unchanged.
- Mobile: tab strip scrolls horizontally with the active tab scrolled into view; no page-level overflow; bottom clearance above the 4-item nav preserved.

## Scrollbar & overflow
- `color-scheme` light/dark and themed thin scrollbars (kanban, columns, code viewers, settings nav) retained from the previous polish; no `overflow-x:hidden` on html/body.
- Headless Chromium (mocked API, sample data): `documentElement.scrollWidth <= clientWidth` on Pipeline/Jobs/Companies/Applications/Analytics/Settings × 13 widths (320–1920px) × dark/light = **156 checks, 0 failures**.

## Verification
- `npx tsc --noEmit` — pass. `npm test` — extrasSync + mcpConfig pass (incl. new tab/card regression assertions). `npm run build` — Next.js 15.5.9 pass.
- Browser checks (mocked API): 6 sample cards render; Settings tab switching renders exactly 1 panel; PAT label state preserved; mobile bottom nav = 4 items.
- Screenshots captured locally (desktop pipeline dark/light, mobile pipeline, Settings tabs desktop, Settings developer/account mobile). Sample data only.
- CI: see issue #14 for the branch run result.

## Limitations
- Screenshots/overflow used mocked sample data, not production records.
- Merge to main and production visual check are owner decisions; this branch is not deployed.
