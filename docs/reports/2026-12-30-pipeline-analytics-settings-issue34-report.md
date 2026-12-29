# Pipeline clipping, Analytics reconciliation, Settings permissions (issue #34, PR #29)

## Root causes

- Pipeline: `.columnBody` was a vertical scroll container with only
  `padding-right: 2px`. The card hover lift (`translateY(-1px)`), accent
  border, shadow, and global 2px focus outline with 2px offset therefore
  had no room at the top/left/right edges and were sliced by overflow.
- Analytics mixed three definitions without labelling them:
  - funnel bars used `by_stage`, the **current** stage snapshot;
  - conversion ratios used stages **ever reached** from current status,
    `applied_at`, and `application_events.from_stage/to_stage`;
  - overall response counted progression to Screening or later,
    **rejection**, or an explicit employer-response event.
  In the reported 30d screenshot, 9 applications had reached Applied,
  8 were currently Applied, none had reached Screening, and 1 counted as
  a response/outcome without progression. That is why Applied showed 8,
  Applied to Screening was `0/9`, and overall response was `1/9`.
  Archived rows were already excluded from the cohort; the KPI also used
  the all-time archived count beside a windowed cohort, which made the
  archived number look window-specific when it was not.
- Settings permission cards repeated long allowed/not-allowed paragraphs
  even though the scope names already carried the technical detail.

## Changes

- Pipeline column scroll body now has `padding: 5px 5px 9px` and
  `scroll-padding-top/bottom: 8px`, leaving room for hover lift, border,
  shadow, and focus ring on first/last cards.
- Analytics backend:
  - accepts `window_days=7|30|90|all` in REST, service, remote MCP, and
    local MCP documentation;
  - adds `current_stage_counts`, `reached_stage_counts`,
    `reached_funnel`, `archived_in_window_count`, and
    `response_breakdown` while keeping existing fields for compatibility;
  - response categories are mutually exclusive and sum exactly to the
    overall response numerator: progressed to Screening or later,
    rejected without Screening, employer reply without a stage change.
- Analytics frontend:
  - conversion bars use reached-stage counts (Applied is 9 in the
    reported case), with a current-snapshot caption;
  - response hint says “responded or reached an outcome”, not “moved
    past applied”;
  - “In funnel now” reconciles as cohort = in funnel + Saved + Rejected,
    and archived excluded uses the selected window;
  - the response equation is printed under the conversion pills;
  - Pipeline KPI response uses the same responded/outcome definition.
- Settings permissions: Eye icon for Read-only, Edit icon for
  Read + Write, compact monospace scope chips, one-line descriptions,
  muted “No hard delete” tag, equal-height radio cards, visible focus.

## Formula

For 7d/30d/90d, cohort date is `applied_at`, otherwise creation date in
the user timezone; the inclusive window starts at
`today - (window_days - 1)`. All has no lower bound. Archived rows are
excluded from cohort metrics and counted separately for the same window.
Applied denominator = cohort rows that reached Applied. Applied to
Screening numerator = denominator rows that reached Screening. Overall
response numerator = progressed + rejected without Screening + explicit
employer reply without a stage change.

Regression fixture: 8 current Applied + 1 Rejected + 1 archived recent,
plus older Applied rows at 20/80/120 days. Verified:
7d `0/9` screening and `1/9` response; 30d `0/10` and `1/10`;
90d `0/11` and `1/11`; All `0/12` and `1/12`.

## Verification

- Backend: `63 passed`; MCP: `10 passed`.
- Frontend: `npx tsc --noEmit`, `npm test`, and `npm run build` pass.
- Real frontend with labelled sample API data, 1440px dark/light:
  Pipeline first-card hover geometry top gap 4px after lift, left/right
  gaps 5px; Analytics text and bars reconcile; Settings cards equal
  height (114.97px each in the harness).
- Screenshots (untracked, per repo convention):
  `issue34-pipeline-1440-dark.png`, `issue34-pipeline-1440-light.png`,
  `issue34-analytics-1440-dark.png`, `issue34-analytics-1440-light.png`,
  `issue34-settings-1440-dark.png`, `issue34-settings-1440-light.png`.

## Delivery state

PR #29 only: not merged, no release, version unchanged. The Vercel
preview frontend contains a reached-funnel fallback for the older
production backend, but the new 7d window and exact response breakdown
need the backend change deployed after merge before they work against
production data.
