# Design Round 3 — screenshot fixes — 2026-12-25

Surgical UI fixes from live production screenshots. Custom CSS only
(`frontend/app/globals.css`), no Tailwind, no backend/schema change.
Design rules checked against the ui-ux-pro-max skill repository
(inspected read-only, not installed): visible focus, cursor affordance,
reduced-motion respect, no clipped content, responsive reflow.

## Fixes

1. **Status/actions dropdown portal** (`frontend/components/ui.tsx`,
   `JobCard.tsx`) — menus now render via `createPortal` to
   `document.body`, `position: fixed`, `z-index: 9999`, positioned from
   the trigger's `getBoundingClientRect()`, clamped 12px inside both
   viewport edges, flipping upward when near the bottom. Closes on
   outside click, scroll, resize, and Escape. Open card also gets
   `.is-menu-open` (z-index 60) as a stacking safeguard.
2. **Top gap at ~980px** (`globals.css`) — root cause: below 1024px
   the shell is one column with two children (mobile bar + main), but
   `grid-template-rows: minmax(0,1fr)` sized the first row, stretching
   the bar row and pushing content down. Mobile shell now uses
   `grid-template-rows: auto minmax(0,1fr)`; main starts flush under
   the sticky bar.
3. **Saved label** (`JobCard.tsx`) — cards in the Saved stage show
   `Saved <date>` instead of `Applied <date>`.
4. **Long columns** (`globals.css`) — columns are height-bounded
   (`max-height` by viewport) with an internally scrolling card body;
   the stage header stays visible while scanning long lists.
5. **Dark-mode actions icon** — resting color `#94A3B8`, hover
   `#F8FAFC`.
6. **Bottom clearance** — mobile main keeps
   `padding-bottom: calc(104px + env(safe-area-inset-bottom, 0px))`;
   verified the board clears the fixed bottom navigation.

## QA

Local seeded backend (26 records: 2 Saved, 24 Applied), Chromium.

- Widths 360 / 768 / 980 / 1024 / 1440 × light/dark = 10 combos:
  0px page overflow, 0 page errors.
- Heading top: 83px at 360/768/980 (bar bottom 65px, no gap),
  20px at 1024/1440 with sidebar.
- Column widths uniform: 302 / 340 / 340 / 310 / 320px.
- Saved cards read `Saved 24 Nov` in both themes.
- Dropdown open at 360 dark: menu 132–312px inside 360px viewport,
  Offer item topmost under the menu; outside click closes.
- Dropdown at 1440 light: inside viewport, Escape and scroll close.
- Flip-up verified: trigger near viewport bottom, menu opens above.
- Bottom clearance at 360: board bottom 696px, nav top 722px.
- Screenshots checked: pipeline 360/980/1440, dropdown open 360 dark
  and 1440, flip-up 1440 (kept locally, not committed).

## Validation

- `tsc --noEmit` clean, `npm run build` passed, backend pytest
  20 passed. No ESLint config in the project — lint not claimed.
