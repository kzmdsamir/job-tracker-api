# Pipeline correction — unified Filter, icon toggle, card surface (issue #26)

Date: 2026-12-29. Branch: `ui-ux`. Frontend only; no backend/API/schema change,
no version bump, no release.

## Root causes

- Six facet pill buttons plus search exceeded the toolbar width, so the
  Board/List + Add job cluster wrapped to a second row.
- Dark theme card surface (`--surface` #111113) was darker than the column
  track (`--surface-2` #18181B), so cards read as sunken. The NEXT row added a
  second filled nested box inside the card.

## Changes

- `frontend/components/PipelineToolbar.tsx`: one `Filter` button (active-count
  badge) opens a desktop popover containing Industry, Location, Function,
  Work style, Company and More (status, deadline, tag, salary, currency,
  archived visibility where enabled), with Clear all and showing count.
  Mobile opens the same filters as the existing bottom sheet. Escape and
  outside click close; focus returns to the Filter button. Applied-filter
  chip row removed. Board/List is icon-only with aria-label/aria-pressed/title.
- `frontend/components/JobCard.tsx`: salary row drops the uppercase label;
  value keeps tabular numerals on its own row.
- `frontend/app/globals.css`: `--column-bg` / `--card-bg` / `--card-border`
  tokens (dark card #1D1D22 on column #101013; light white card on #F1F1F4
  column), hover border/shadow, NEXT becomes a lightweight row separated by a
  thin top border, toolbar controls unified at 36px (44px touch on mobile),
  reduced-motion respected.

## Verification

- `npx tsc --noEmit` pass; `npm test` pass; `npm run build` pass.
- Playwright with mocked API sample data: desktop 1440 dark and 1280 light —
  search, Filter, toggle and Add job all at y=208, height 36, one row;
  zero facet pills, zero chips, zero horizontal overflow. Tablet 768 also
  one row. Mobile 390: search full width, Filter + icon toggle 44px, bottom
  sheet opens, 5-item bottom nav intact, no overflow.
- Filter popover sections verified: Industry, Location, Function,
  Work style, Company, More. Escape closes and restores focus to Filter.
- Screenshots (untracked, local): `issue26-desktop-1440-dark.png`,
  `issue26-desktop-1280-light.png`, `issue26-tablet-768-dark.png`,
  `issue26-mobile-390-dark.png`, `issue26-filter-popover-dark.png`,
  `issue26-mobile-filter-sheet.png` in this folder.

## Limitations

- Screenshots use mocked sample data, not production data.
- Owner visual check on production still required after merge/deploy.
