# Desktop pro upgrade — 2026-12-25

Desktop-first layout upgrade for the Job Tracker frontend (custom CSS in
`frontend/app/globals.css`, no Tailwind, backend APIs unchanged). Design rules
checked against the ui-ux-pro-max skill repository (inspected read-only, not
installed): visible focus, cursor affordance, reduced-motion support, no
clipped content, responsive reflow.

## Changes

1. **Sidebar breakpoint 1024px → 768px.** The collapsible 220px/64px left
   sidebar now shows at `>=768px` (tablets, laptops, Chrome "Desktop site"
   ~980px). The fixed bottom navigation and its safe-area bottom padding are
   strictly mobile (`<768px`); desktop main padding-bottom is 24px.
2. **Jobs & Applications desktop data tables (`>=768px`).** Flat rows with
   1px dividers, sticky header, hover highlight, `Showing X of Y` footer with
   filter reset. Jobs: Company & Role, Location / Mode, Salary (mono),
   Deadline badge, Stage pill, Next Action. Applications: Role & Company,
   Applied Date (mono), Deadline badge, Next Step (truncated, tooltip),
   Status pill, Actions. Stacked cards remain on mobile only. Tables scroll
   internally below ~1100px instead of clipping columns.
3. **Delete moved into a ⋮ overflow menu** (portal, z-index 9999, viewport
   clamped, Escape/outside-click close) across Jobs, Applications, Companies
   and Pipeline list. Primary actions stay visible: Edit + ⋮. Source link
   also lives in the Jobs menu.
4. **Companies polish.** Empty location line omitted entirely; grid is
   1 / 2 / 3 columns (mobile / tablet / desktop >=1100px) with hover
   elevation; initials, active · total, stage pills, + Add job, Edit + ⋮ kept.
5. **Tighter desktop Kanban.** Columns fixed at 272px, stage-jump pills
   hidden on desktop (mobile swipe only), each column scrolls independently
   (`max-height: calc(100dvh - 230px)`) with a sticky header.
6. **KPI strip** tightened on desktop into one 4-card row; mobile keeps the
   2×2 grid.

## QA

Local seeded backend (12 records) + production frontend build, Chromium:

- 360 / 430 / 768 / 980 / 1280 / 1440 / 1920px × light/dark ×
  Pipeline/Jobs/Companies/Applications = **56 combos, 0px page overflow,
  0 page errors**.
- Sidebar visible and bottom nav hidden at 768px and above; bottom nav only
  at 360/430px. Stage-jump pills mobile only. Kanban column width 272px on
  desktop. KPI 4 columns desktop, 2 on mobile. Companies 3 columns at
  1280px+. Desktop tables visible >=768px, mobile cards only <768px.
- No visible raw Delete buttons in any view; ⋮ menu opens via portal
  (z-index 9999, inside viewport) and closes on Escape.
- Screenshots checked: pipeline 980 dark (sidebar shell), jobs 1440 dark
  (table), applications 980 dark (table), companies 1440 dark (3-col grid),
  pipeline 360 dark (mobile intact).

## Validation

- `tsc --noEmit` clean, `npm run build` passed, backend pytest **20 passed**.
- No ESLint config in the project — lint not claimed.
