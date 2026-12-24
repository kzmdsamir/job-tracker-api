# Job Tracker — Round 2 Surgical UI/UX QA Report

Date: 2026-12-24 · Live app: https://job-tracker-api-two.vercel.app
Scope: surgical refinement only. Indigo system, light/dark, KPI strip, stage pills,
tech chips, API calls, routes and DB schema preserved. No production data touched;
QA ran against a local seeded backend (throwaway account, 6 applications across
Saved/Applied/Screening/Interview/Offer/Rejected).

## 1. Root Causes Found

1. **Top whitespace / shell stretch** — `.appShell` was a CSS grid with
   `min-height:100vh` and no explicit rows or `align-content`. Grid's default
   `align-content: stretch` distributes spare height across auto rows, so on
   short pages the header/main rows stretched and content drifted down.
   Fixed with `grid-template-rows:minmax(0,1fr)`, `align-content:start`,
   `align-items:start`, `min-height:100dvh`, and `.main{align-self:start}`.
2. **Kanban columns stretching** — `.kanban` used
   `grid-auto-columns:minmax(264px,1fr)`, so columns (especially empty Saved)
   expanded to fill wide viewports. Replaced with a flex row and fixed
   `300px` (`320px` ≥1280px) `flex:0 0` columns.
3. **Duplicate brand** — mobile bar rendered `JT <view name>` above the page
   `<h1>`. Mobile bar now always reads `JT Job Tracker`.
4. **List table crushing** — auto table layout with `min-width:760px` starved
   the Next Step column. Fixed with `table-layout:fixed` + colgroup widths
   (Role & Company 26%, Status 13%, Applied 12%, Deadline 12%, Next 25%,
   Actions 12%) and a separate stacked-card list below `md`.
5. **Wrong initials** — initials were first-two-letters of the whole name
   (`Cloud Gen → CL`). New shared `companyInitials()` helper: two words →
   first letters (`CG`, `MP`); one word → first two letters (`GO`, `ST`, `OP`).
6. **Jobs Board/List toggle** — Jobs reused `PipelineToolbar` including its
   toggle. Toolbar now takes `showToggle`; Jobs hides it and gains a sort select.
7. **Deadline punctuation** — deadline was inline text after a `·` separator.
   Now a semantic `DeadlineBadge` pill in a wrapping flex meta row.
8. **Stage pills not synchronized** — pills scrolled but had no active state.
   Now click sets active, board scroll updates active pill, initial active
   matches first visible column.
9. **Bottom-nav overlap risk** — fixed `104px` bottom padding ignored device
   safe areas. Now `calc(7rem + env(safe-area-inset-bottom))` content padding
   and nav/toasts offset by the same inset.
10. **Import button looked like a second “+”** — Import used the plus icon.
    Now uses an upload icon; Refresh/Export/Import/+ Add job remain functional.

## 2. Changes Implemented

- **Shell/nav:** shell stretch fix above; desktop sticky frosted page header
  (≥1024px), 220px sidebar unchanged; mobile frosted header + fixed bottom
  nav with safe-area clearance; consistent `JT Job Tracker` brand.
- **Pipeline:** header actions on one baseline; KPI strip `p-3` mobile /
  `p-4` desktop; live search unchanged, `/` hint hidden below `md`;
  kanban fixed widths, mobile `84vw` (max 340px) scroll-snap-center columns
  with next-column peek; stage-jump pills with active sync both ways;
  compact dashed empty columns retained.
- **List view:** desktop table with balanced fixed columns and Delete action;
  mobile stacked cards (identity+status, applied/deadline badges, Next
  callout, Edit/Delete actions). Table hidden <768px, cards hidden ≥768px.
- **Jobs:** Board/List toggle removed; search/filters kept; sort added
  (Newest, Deadline, Role A–Z, Company A–Z); deadline badge; correct initials;
  context actions unchanged (Mark applied only for Saved/no application).
- **Companies:** responsive grid 1 / 2 (md) / 3 (xl) columns; live search by
  name/location with empty state; cards show avatar initials, location, website
  icon link, real active count (excludes Rejected/Accepted) and per-stage
  summary pills; “+ Add job” opens drawer pre-filled with company name,
  website and location; Edit/Delete unchanged (confirm dialog).
- **Applications:** search + status filter bar with reset; `Applied 23 Dec 2026`
  formatting; deadline badge on each record; Next callout; mobile rows stack
  with actions on their own row.
- **Micro-polish:** dark tech chip exactly `#C7D2FE` on
  `rgba(99,102,241,.16)` with `rgba(129,140,248,.28)` border (verified via
  computed style); duplicate Remote chip removed; focus-visible, aria labels,
  44px mobile targets and reduced-motion preserved.

## 3. Responsive QA Results

Automated Chromium QA against local seeded build: widths
360 / 390 / 430 / 768 / 1024 / 1280 / 1440 / 1920 × light + dark ×
Pipeline / Jobs / Companies / Applications (64 combinations).

- Page-level horizontal overflow: **0px in all 64 combinations**
  (kanban internal horizontal scroll intentional).
- Page `<h1>` top offset: 83px mobile (below sticky bar), 20px desktop —
  no blank area above content on any route/theme/width.
- Kanban column widths uniform: 302px @360, 328px @390, 340px @430/768,
  300px @1024, 320px @1280/1440/1920.
- Sidebar visible ≥1024px only; bottom nav visible <1024px only.
- Page errors: 0 across the matrix.
- Screenshots visually checked: pipeline desktop/mobile/dark, list
  desktop/mobile, companies desktop, jobs mobile, applications mobile
  (`round2-*.png`, local only — snapshot push is UTF-8 only).

## 4. Functional Verification

- Stage pill “Interview” click → board scrolled (scrollLeft 996), pill active.
- Mobile List: 6 stacked cards rendered, desktop table `display:none`.
- Desktop List Next Step cell width 290.5px @1440 (no one-word lines).
- Jobs: toggle count 0, sort present, 6 deadline badges.
- Companies: initials `MP, OP, ST, GO, CG`; search “stripe” → 1 card;
  Add job from Cloud Gen pre-filled drawer (name/website/location), hash
  `#add-job`, Escape closed drawer and cleared hash.
- Applications: status filter `applied` → 1 row.
- Auth/CRUD/API: unchanged code paths; local seeded login + data load used
  for all QA; backend pytest covers API behaviour.

## 5. Build & Validation

- `npx tsc --noEmit` — clean.
- `npm run build` (Next.js 15.5.9) — passed.
- Backend `pytest -q` — **20 passed**.
- Lint: project has no ESLint config (`next lint` is deprecated/unconfigured);
  type-check + production build used as validation. Not claimed as lint-passed.

## 6. Remaining Issues

- Work mode / tags / currency / notes / reminder remain client-only
  (localStorage) — backend schema has no fields (unchanged from v3).
- Drag-and-drop remains desktop-only; mobile uses status pill (by design).
- Undo recreates records with new IDs (unchanged).
- Live Vercel deploy happens from GitHub main after push; verify on kz phone.
