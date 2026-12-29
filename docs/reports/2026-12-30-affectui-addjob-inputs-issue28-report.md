# Issue #28 follow-up — card restyle reverted, mobile list, Add Job inputs

Owner feedback on the affectUI preview: the new card UI looked worse than the
previous style, mobile Applications / Jobs / Companies should be list view
(not cards), and affectUI should be used where it genuinely fits — the
Add Job form inputs — without changing the colour identity.

## What changed

- **Reverted** both affectUI card commits (`af956f5`, `46ac2d2`). Pipeline
  cards, Companies cards, mobile cards, menus and `affect.tsx` are back to the
  approved style merged in PR #27 (`61fda6f`). Verified: reverted files are
  byte-identical to `61fda6f`.
- **Mobile list view** (`<=767px`, CSS only): Applications, Jobs and
  Companies render as one surface with hairline-divided rows — no floating
  cards, gaps or shadows. Pipeline board is untouched. Desktop unchanged.
- **Add Job drawer inputs**, following affectUI Text Field / Tag Input
  patterns (free MIT, checked at affectui.com/components/text-field and
  /tag-input) in existing indigo/surface tokens — no new colours, no Tailwind,
  no copied component code:
  - Section headings: Role / Pipeline / Compensation / Tracking.
  - Label + hint + error in place (company reuse hint, paste hint, tag hint);
    error keeps red edge and adds the faint danger fill.
  - Prefix icons on paste link, company website, location, posting URL;
    currency suffix inside salary fields; clear (×) on paste link and posting
    URL; "Optional" markers; description character count.
  - Tag input: paste a comma/newline list to add many chips at once,
    duplicates skipped; placeholder switches to "Add more…" after first tag.
  - Fields use the existing `--surface-2` fill, accent focus ring; 46px /
    16px text on mobile so iOS does not zoom; work-mode segmented control
    stretches full width on mobile.

## Not changed

- No backend, API, filter, stage, archive or bottom-nav logic.
- No release; version stays 0.13.2. PR #29 stays open for owner preview.
