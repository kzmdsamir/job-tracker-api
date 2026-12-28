# V4 UX/UI refinement report (issue #20)

Branch: `ui-ux`, merged to `main` in `7af7fc8` after owner approval (29 Dec 2026). Custom CSS only
(`frontend/app/globals.css`), no Tailwind, no new dependencies. MCP, OAuth 2.1,
PATs, analytics formulas, soft-archive and the 5-item mobile bottom nav
(Pipeline | Jobs | Companies | Apps | Settings) plus header Analytics icon are
preserved.

## Schema verification: industry / job_function

The fields did not exist. They were added as safe, nullable, additive columns
(`jobs.industry`, `jobs.job_function`, max 120 chars) with a reversible
migration (`migrations/2026-12-29_job_industry_function.sql`), API
create/update/import/duplicate round-trip, and Add/Edit drawer inputs with
datalist suggestions from existing values. Existing rows stay `NULL`; the
filters show an honest "Not specified" option. Nothing is inferred from
company names, titles or tags.

## What changed

- **A. Pipeline + cards:** Board/List is now a compact icon segmented control
  (columns/list icons, `aria-label`, `aria-pressed`, tooltips, 44px targets).
  JobCard hierarchy: initials + title (2-line clamp) + company (ellipsis),
  salary as a dedicated top-right tabular figure (never a tag pill, no empty
  slot), overflow menu pinned top-right; plain pin+location text, one work-style
  label deduplicated against tags, at most 2 tags + `+N` (full list in tooltip);
  NEXT strip clamped to 2 lines with overdue accent and quiet "Add next step"
  empty state; footer locked with `margin-top: auto` (date left, stage pill
  right). Desktop columns stay 312px with themed scrollbars and sticky headers.
- **B. Jobs faceted filtering:** desktop toolbar with searchable multi-select
  Industry / Location / Function / Company, Work style, and a More popover
  (Status, Deadline, Tag/skill, Salary presence, Currency, Visibility:
  Include archived jobs) with active-count badges. Applied-filter chips row:
  each chip removes only its own filter; Clear all resets facets + archived
  visibility and keeps search text and sort. Mobile (<=767px) replaces the
  inline filter wall with a bottom sheet: accordion sections, sticky
  Clear all | Show N jobs footer with safe-area padding, instant client-side
  sync. No standalone Archived control anywhere outside the filter interface.
  Sort row is structurally separated (toolbar -> chips -> Showing X of Y +
  Sort -> cards). Mobile job rows show title, company, salary, location,
  work style, stage, deadline and capped tags.
- **C. Applications:** subtitle tightened to "N total · N active · N due in 7d".
  Rows: title + company + stage pill, then Applied date + deadline badge +
  salary + location (no run-on string), 2-line NEXT preview, Edit + overflow.
- **D. Settings:** Developer MCP shows essentials first — compact endpoint bar
  with Copy and Streamable HTTP / OAuth 2.1 badges, mode and scope toggles,
  client tabs and config. Long prose moved into collapsed `<details>`:
  "How MCP & OAuth work", "Security & permission details", "Troubleshooting".
  PATs, Connected Apps and Account/logout tabs unchanged in behaviour.
- **E. Analytics + nav:** range selector stays grouped in the Analytics header
  (44px targets on mobile); zero formula changes. Mobile nav keeps all 5 tabs,
  equal width, >=54px height, safe-area clearance.

## Verification

- `npx tsc --noEmit`: pass.
- Frontend tests (`npm test`): extrasSync + mcpConfig pass.
- `npm run build`: pass (route `/` 27.4 kB, First Load 134 kB).
- Backend tests: 62 passed. Note: the 4 new classification tests initially
  consumed the shared auth rate-limit budget and made 2 phase-4 tests fail
  with 429 in full-suite order (they passed isolated; main passed 58/58).
  Fixed by resetting rate limits in both fixtures, matching the existing
  pattern in other test files; full suite then 62/62.
- Overflow: Playwright, local seeded demo data (generic companies only),
  14 widths (320, 360, 375, 390, 414, 430, 768, 820, 1024, 1280, 1366, 1440,
  1600, 1920) x dark/light x Pipeline/Jobs/Applications/Settings = 112 checks,
  0 with `scrollWidth > clientWidth`.

## Screenshots (local seeded demo; endpoint URL is the local API)

- [v4-pipeline-390-dark.png](v4-pipeline-390-dark.png)
- [v4-pipeline-1440-light.png](v4-pipeline-1440-light.png)
- [v4-jobs-1440-dark.png](v4-jobs-1440-dark.png) (Industry facet open)
- [v4-jobs-sheet-390-light.png](v4-jobs-sheet-390-light.png) (mobile filter sheet)
- [v4-applications-390-dark.png](v4-applications-390-dark.png)
- [v4-settings-390-dark.png](v4-settings-390-dark.png)
- [v4-analytics-1440-dark.png](v4-analytics-1440-dark.png)

## Limitations

- Filtering is client-side over already-loaded jobs (same as before); facet
  option lists come from loaded data, so Industry/Function options appear only
  after values are entered on jobs. No server-side facet counts.
- Salary facet is presence/absence plus currency, not a numeric range.
- Screenshots use a small local seed (6 jobs), not production data.
- Production verification (29 Dec 2026, after merge): CI green on main
  (run 52394224893); frontend https://job-tracker-api-two.vercel.app returns
  200 and its bundle contains the V4 filter UI; backend `/health` ok
  (v0.13.2), `/health/db` ok, OpenAPI exposes `industry`/`job_function`;
  migration columns confirmed live by a throwaway-account round-trip
  (create job with industry/function, read back, delete job + company).
  Release Please PR #21 (0.14.0) is open and owner-gated.
- Bottom sheet applies filters instantly (no draft/apply split) — deliberate,
  since filtering is local and fast; "Show N jobs" closes the sheet.
