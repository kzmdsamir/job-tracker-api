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

## Follow-up: action group pinned far right

Owner review: Filter + Board/List + Add job sat mid-row next to the
460px-capped search, leaving dead space on the right. They now form one
`.toolbarActions` group with `margin-left:auto`, pinned to the toolbar's
far right (search left; "Showing x of y" sits between). Verified with the
same mocked Playwright run: at 1440px Add job's right edge is 1412px (the
content edge), 1280px → 1252px, tablet 768 one row, all y=208/h=36 on
desktop; mobile 390 keeps Filter left and the toggle right on their own
44px row. Popover, Escape focus-restore, and mobile sheet unchanged.
`npx tsc --noEmit`, `npm test`, `npm run build` pass.

## Follow-up: search stretches to Filter

Owner review: the search field itself must fill the row, not stop at
460px with dead space before Filter. The cap is removed
(`flex:1 1 auto; max-width:none`), so search spans from the left edge to
the Filter button at every desktop/tablet width, with Filter + Board/List
+ Add job still pinned far right. Mobile unchanged (search full row,
actions on their own row). `npx tsc --noEmit`, `npm test`, `npm run
build` pass.

## Follow-up: Invalid Date, title gap, tags row

Review of the mocked screenshot found three card defects:

- **Invalid Date footers:** `fmtDate`/`fmtDateShort` appended `T00:00:00` to
  the value, which breaks on full ISO timestamps (the mock seed shape).
  Production API fields are date-only (`Date` columns), so live data was
  unaffected, but the parser is now robust either way: `parseDateOnly`
  accepts date-only and full ISO values, rejects impossible dates
  (2026-02-31), and unparseable dates are omitted instead of rendering
  "Invalid Date". `relDays`/`deadlineInfo` guard the same way. Covered by
  new `frontend/tests/utils.test.mjs` in `npm test`.
- **Title gap:** desktop `.cardTitles h3` had `min-height:2.6em`, so a
  single-line title (Backend Developer) left a full empty line above the
  company name. Removed; measured title height 39px → 20px, gap to
  company 2px.
- **Ragged tags:** tags shared the location/work-mode flex row, so the
  first tag wrapped onto that line and the rest below. Tags now render in
  a dedicated `.cardTags` row under `.cardMeta` (still capped 2 + "+N").

Verified with the mocked Playwright run using full-ISO `applied_at`
values: footers read "Saved/Applied 26 Dec", no "Invalid Date" in the
page, tags sit below the meta row on every card. `npx tsc --noEmit`,
`npm test`, `npm run build` pass.

## Limitations

- Screenshots use mocked sample data, not production data.
- Owner visual check on production still required after merge/deploy.
