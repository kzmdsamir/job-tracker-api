# UI/UX corrective pass — desktop cards, archive pill, Analytics header, mobile Companies nav

Issue: #17 · Branch: `ui-ux` (from main incl. v0.13.1) · Frontend only, no backend/DB/auth/MCP changes. Not merged/deployed.

## Root cause (measured)
Desktop `.column` was 272px; after column padding (20px), card padding (28px) and scrollbar, card content ≈218px — vs mobile column min(84vw,340px). Titles/company/chips/NEXT crushed and wrapped.
After: desktop column 312px, card 284px, content 252px (headless Chromium, 1440px, dark+light). Kanban scrolls internally.

## Changes
- A Desktop Pipeline (>=768px only): 312px columns; location = pin + muted inline text, work mode = compact inline label (no bordered chips); max 2 tags + `+N` tooltip (stored tags kept); NEXT 2-line clamp + tooltip/edit, empty state consistent height; footer `margin-top:auto`, Saved/Applied date + stage pill. Mobile card rules untouched.
- B Jobs (and Applications, same control): detached `Show archived` checkbox replaced by inline `Archived ○/●` pill button, `aria-pressed`, beside Sort; archive behavior identical.
- C Analytics: `30 days | 90 days | All time` moved into the page header row (right on desktop, full-width row under heading on mobile); single heading; formulas unchanged.
- D Mobile bottom nav: 5 items Pipeline | Jobs | Companies | Apps (aria-label Applications; full label >=401px) | Settings, equal grid, safe-area kept; Analytics stays in mobile header icon.

## Verification
- `npm test` passed (incl. new static regressions), `npx tsc --noEmit` exit 0, `npm run build` passed.
- Headless Chromium, mocked API/sample data: desktop Pipeline/Jobs/Analytics 1440px dark+light; mobile 320/360/390/430px nav labels + Companies opens; archived toggle aria-pressed false->true.
- Overflow: `scrollWidth <= clientWidth` in 14 checks, 0 failures.
- Screenshots captured locally (desktop pipeline/jobs/analytics dark+light, mobile pipeline 320/390, companies 390).

## Limitations
Mocked sample data, not production records. Merge + production visual check are owner steps.
