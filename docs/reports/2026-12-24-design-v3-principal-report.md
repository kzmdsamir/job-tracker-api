# Design v3 — Principal Product Designer redesign

Date: 2026-12-24 (Asia/Dhaka)
Scope: Job Tracker frontend only. Backend API calls, routes and database schema unchanged.

## North star applied

Linear monochrome surface hierarchy + Huntr/Teal pipeline clarity.
Calm high-trust SaaS workspace, no nested-box wireframe feel.

## Design system

- Fonts loaded explicitly: Inter 400/500/600/700 (headings -0.02em),
  JetBrains Mono for numbers/counts/dates/salaries with tabular-nums.
- Light tokens: canvas `#FAFAFA`, surface `#FFFFFF`, subtle `#F4F4F5`,
  border `#E4E4E7`, text `#09090B / #52525B / #71717A`.
- Dark tokens: canvas `#09090B`, surface `#111113`, subtle `#18181B`,
  border `#27272A`, text `#FAFAFA / #A1A1AA`. Toggle in sidebar + mobile
  header + login; persisted, respects `prefers-color-scheme` first visit,
  no-flash inline script.
- Single accent: Indigo `#4F46E5` light / `#6366F1` dark (replaces black/teal mix).
- Stage colors: Saved slate, Applied blue, Screening violet, Interview amber,
  Offer emerald, Rejected rose (+ Accepted emerald, kept as 7th column so
  backend data is never hidden).
- Radii 12px columns/panels, 10px cards, 8px controls, 9999px pills.
  Hairline borders + soft layered shadows on floating surfaces only.

## App shell

- Duplicate inline Jobs/Companies/Applications tab panel under the board removed.
  Each view is its own screen: Pipeline, Jobs, Companies, Applications, Analytics
  (hash-synced: `#pipeline`, `#jobs`, ...).
- Desktop: 220px collapsible sidebar (64px icon rail), brand, nav with active
  count, theme toggle, profile + sign-out.
- Mobile: frosted sticky header (title + theme + Add job), fixed bottom nav
  with active pill (Pipeline/Jobs/Companies/Applications).
- Empty states: centered, compact, with CTA.

## Pipeline header, KPI strip, toolbar

- Header: `Pipeline` + dynamic subtitle (e.g. `5 active applications · 1 due tomorrow`),
  Refresh / Export / Import icon-secondary buttons + primary `+ Add job`, one baseline.
  Import/Export are real: JSON export download; import recreates companies/jobs/applications via API.
- KPI strip: Total Active, Due Soon (amber when > 0), Interviews, Response Rate
  (Screening+ / Applied-or-later). Mobile 2x2 grid.
- Toolbar: live debounced search (200ms, no Search button), `/` shortcut badge,
  clear X; pill filters Status/Company/Work Mode/Deadline with active-count badge
  and Reset; Board/List segmented switcher. Mobile: search full row, Filters
  toggle opens filter row, then view toggle.

## Kanban + cards

- Columns Saved → Accepted, sticky-feel headers with stage dot, tabular count,
  quick `+` to add directly into that stage.
- Desktop drag-and-drop with drop-zone highlight, optimistic update,
  rollback + error toast on API failure. Status pill dropdown also moves.
- Mobile: 85vw scroll-snap columns (next column peeks), stage-jump pill strip.
- Empty columns: compact dashed `Drop here or + Add`.
- Card anatomy: 36px hashed pastel monogram, 2-line title, company,
  `...` menu (View details, Open job link, Edit, Duplicate, Delete),
  location + work-mode chips, tech chips extracted from title/tags (max 3 + `+N`),
  salary chip (mono), semantic deadline badge (Overdue rose / Due today-tomorrow
  amber / next-7 blue), applied date (mono), Next-action strip with inline edit,
  status pill dropdown (no raw select).

## #add-job drawer

- `#add-job` hash opens slide-over (540px desktop right, bottom sheet mobile),
  closes on Escape/backdrop and clears the hash. Focus trap, initial focus on
  Role title, focus restored on close.
- Quick Paste URL prefills source URL + company name/website from hostname.
- 2-column grid desktop / 1-column mobile: Role*, Company* (datalist of existing,
  new name creates company via API) + Website, Location + Work Mode segmented,
  Pipeline Stage pill selector, Applied/Deadline dates with Today/Tomorrow/+7 chips,
  Salary min/max + currency (BDT/USD/EUR), Tech tags chip creator,
  Next Action + Reminder, Posting URL, Description/Notes.
- Sticky footer: Cancel, Save & Add Another, Save Job with spinner.
- Inline validation (required, URL shape, salary order, date order), toast on save.
- Save creates/updates job + application (stage/applied/next) in one flow.

## State, safety, micro-interactions

- Single source of truth: Pipeline, List, Jobs, Applications all derive from the
  same loaded state; filtering is client-side over that state.
- Mark-applied bug fixed: Jobs view shows `Mark applied` only when no application
  or status is Saved; Applied-or-later shows `Move to <next stage>` instead.
- Delete: custom confirm dialog + undo toast (undo recreates via API, new id).
- Toasts for create/update/status/delete/import/export; skeleton board while loading.
- 150–200ms transitions, `prefers-reduced-motion` respected.
- Accessibility: aria labels/current/pressed/selected, focus rings, 44px mobile
  touch targets, contrast-checked token pairs.

## Components

`components/ui.tsx` (Icon, StatusPill, StatusPillSelect, EmptyState,
SkeletonCard/Board, Toasts, ConfirmDialog, Spinner),
`components/KpiStrip.tsx`, `components/PipelineToolbar.tsx`,
`components/KanbanColumn.tsx`, `components/JobCard.tsx`,
`components/AddJobDrawer.tsx`, `lib/utils.ts` (formatting, tech extraction, extras).

## Honest limits (client-only)

Backend schema has no fields for work mode, tags, currency, notes/description or
reminder. Those are stored client-side in `localStorage`
(`job_tracker_extras_v1`, keyed by job id) and included in JSON export.
They do not sync across devices/browsers until the schema grows.
Work mode falls back to inference from location text (Remote/Hybrid) when unset.
Undo-delete recreates records with new ids. Drag-and-drop is desktop HTML5;
mobile uses the status pill. Analytics is computed from loaded pipeline data.

## Verification

- TypeScript clean, Next.js production build passed (117 kB first load).
- Backend pytest: 20 passed (backend untouched).
- Screenshots visually checked: desktop, mobile, login, drawer desktop,
  drawer mobile, desktop dark. Local seeded backend (throwaway account;
  Cloud Gen + DNS Group real roles plus Therap/AIT/FEMS stage examples),
  cleaned by using a throwaway SQLite DB. PNGs local only in `docs/reports/`
  (snapshot push is UTF-8 only).
- Interaction test (Playwright, local): live search 5→1→5 cards; `#add-job`
  opens drawer, validation shows 2 errors, save adds card + toast + hash clears;
  status pill moves card to Screening; Jobs view Mark-applied only for Saved (1),
  Move-to for the rest (5); delete confirm → 0 rows → Undo → 1 row;
  Escape closes drawer + clears hash; zero page errors.
- Overflow: 0px horizontal overflow at 390px and 360px viewports.
- Fixes from screenshot rounds: mobile search full-width row, duplicate mobile
  Add-job removed, tech false-positives removed (JS inside Node.js),
  applied date shortened so the status pill never clips it.
