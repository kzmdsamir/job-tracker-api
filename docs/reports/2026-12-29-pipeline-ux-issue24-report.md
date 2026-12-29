# Pipeline UX: card hierarchy, toolbar grouping, progressive loading (issue #24)

Date: 2026-12-29 · Branch: `ui-ux` · Frontend only, custom CSS (no Tailwind)

## What changed

- **JobCard salary row** (`frontend/components/JobCard.tsx`, `globals.css`):
  salary moved out of the top-right card side into a dedicated full-width
  `SALARY ৳25,000–30,000` row under the title/company, so a long title and
  the salary can never collide or squeeze each other. The ⋮ menu is now the
  only top-right element. Tags stay capped at 2 + `+N` (with an aria-label
  naming the hidden tags), NEXT stays clamped to 2 lines, and the footer
  stays anchored with `margin-top:auto`.
- **Grouped toolbar** (`PipelineToolbar.tsx`, `page.tsx`): Board/List
  (now with visible labels on desktop), Filters (desktop facet row / mobile
  filter sheet, unchanged) and Add job read as one cluster at the toolbar's
  right edge. The Pipeline page-head "Add job" was removed, so Pipeline has
  exactly one visible Add job on desktop (toolbar) and one on mobile
  (top bar; the toolbar Add is hidden ≤767px). Jobs view is unchanged.
- **Progressive loading** (`page.tsx`, `ui.tsx`, `globals.css`): the
  skeleton board only appears if the first load is still running after
  150ms (anti-flash; before that a quiet placeholder with an sr-only
  "Loading pipeline" status). A refresh with cards on screen keeps the
  cards (board gets `aria-busy` + a slight dim) instead of swapping in
  skeletons. Load failures now show an inline error with a Retry button —
  a full empty-state retry when nothing loaded, a banner above the cards
  when a refresh fails — instead of a disappearing toast. Skeleton cards
  mirror the new card hierarchy. `prefers-reduced-motion` disables the
  skeleton shimmer, card hover lift, filter-sheet animation and smooth
  stage-jump scrolling (on top of the existing global reduced-motion rule).

## Verification

- `npx tsc --noEmit` — pass
- `npm test` (extrasSync + mcpConfig) — pass
- `npm run build` — pass (also rebuilt with a local mock API for screenshots)
- Headless Chromium screenshots against a local mock API (demo data only):
  `issue24-pipeline-desktop.png` (1440×950) and
  `issue24-pipeline-mobile.png` (390×844) in this folder (untracked, like
  the other report PNGs). DOM checks in the same run: exactly 1 visible
  "Add job" button on desktop and mobile, 3 salary rows rendered, tag chips
  capped (`Python, FastAPI, +1`, `Node.js, React, +3`), no horizontal
  overflow at either width.

## Notes

- Empty-state CTAs ("Add your first job" / list "Add job") remain as
  contextual actions when the pipeline is empty; the single-Add rule above
  covers the always-visible chrome.
- Not merged and not deployed — PR only, per instructions. Production
  verification happens after merge approval.
