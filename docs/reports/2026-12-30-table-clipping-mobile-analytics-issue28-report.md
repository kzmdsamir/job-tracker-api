# Table clipping, mobile toolbar/rows, Analytics polish (issue #28, PR #29)

## Root causes
- Desktop tables used percentage columns with `overflow:hidden` cells, so
  salary (`৳20,000-30,00(`), deadline badges (`Overdue 30c`) and the status
  pill were sliced at laptop widths.
- Mobile Jobs had Search, then Filter, then a separate showing/sort row.
- Mobile Applications repeated "Applied 26 Dec 2026" plus deadline/salary/
  location clutter under the stage pill.

## Changes
- Fixed px columns that must never clip: salary 148px, deadline 140px,
  applied date 124px, status 152px, actions 118/248px; role and next-step
  columns flex. Tables keep a min-width (Jobs 1180px, Applications/Pipeline
  list 1080px) inside the existing horizontal-scroll wrap, so 1024–1280px
  scrolls instead of crushing. Salary/deadline/date cells are nowrap +
  tabular-nums; next step clamps to 2 lines with full-text `title` tooltip.
- Mobile Jobs is 2 rows: full-width search, then Filter left / Sort right
  (sort grouped into the toolbar via a `trailing` slot; neutral border,
  indigo only on focus). "31 of 32 roles" moved into the page subtitle.
  Include archived stays inside the Filter sheet.
- Mobile Applications rows: monogram + title + stage pill, one quiet
  `Company · 26 Dec` line (date never truncates), one-line NEXT only.
- Analytics: 7d/30d/90d/All segmented selector, skeleton loading matching
  KPI/panel heights, empty state for an empty period, equal-height KPI
  cards with tabular numbers, hairline panels (no shadow/tray), single
  indigo funnel/velocity bars with muted stage dots. Real metrics only.

## Verification
- `npx tsc --noEmit`, `npm test`, `npm run build` pass.
- Screenshots (CSS harness, labelled sample data, real globals.css):
  issue28-tables-1440-dark.png, issue28-tables-1280-light.png,
  issue28-mobile-jobs-apps-390-dark.png, issue28-mobile-jobs-apps-390-light.png,
  issue28-analytics-1440-dark.png — visually checked: zero clipping of
  salary/deadline/status, Filter/Sort one row, compact app rows.
- Not merged, no release; kz checks the PR #29 Vercel preview first.
