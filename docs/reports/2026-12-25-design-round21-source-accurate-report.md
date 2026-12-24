# Design Round 2.1 — Source-Accurate Surgical Fixes

Date: 2026-12-25 (Asia/Dhaka)
Scope: verify Round 2 against the source-accurate master prompt, fix only real gaps.
Constraints kept: custom CSS in `frontend/app/globals.css` (no Tailwind), existing 220px
collapsible sidebar kept, FastAPI schema/migrations untouched, JSON Import kept,
`JobExtras` localStorage intact, all REST calls intact.

Design reference inspected (not installed): nextlevelbuilder/ui-ux-pro-max-skill
(MIT, README + pre-delivery checklist read 2026-12-25). Applied rules: SVG icons not
emoji, `cursor-pointer` on clickable elements (+ `not-allowed`/dimmed disabled),
visible focus states, `prefers-reduced-motion`, text/chips reflow without clipping,
responsive checks at mobile/tablet/desktop widths, 4.5:1 contrast target.

## Already done in Round 2 (verified in source, not redone)

- Company initials word-based (`Cloud Gen -> CG`, `Stripe -> ST`, `Google -> GO`).
- Sticky frosted headers, static `JT Job Tracker` brand, no duplicate page brand.
- Import button already upload icon (aria/title now exactly `Import JSON`).
- Kanban fixed-width columns, mobile scroll-snap with peek, stage-jump pills with
  scroll-position sync (scroll handler; IntersectionObserver not needed).
- Pipeline List: desktop table + separate mobile stacked cards.
- Bottom-nav clearance with safe-area inset; KPI padding tightened on mobile.
- Dark tech chip exact spec colors (`#C7D2FE` / indigo tints).
- Jobs deadline semantic badge in flex meta row; Companies search, stage pills,
  add-job prefill; Applications search/status filter, deadline badge, `Applied 23 Dec 2026` casing.

## Real bugs fixed in 2.1

1. **`todayISO()` UTC shift** (`frontend/lib/utils.ts`): was
   `d.toISOString().slice(0, 10)` — in UTC+6 (Bangladesh) early-morning dates rolled
   back a day. Now local-calendar formatter (`getFullYear/getMonth/getDate`).
2. **KPI dueSoon counted overdue** (`frontend/components/KpiStrip.tsx`): now
   `days >= 0 && days <= 7`; overdue counted separately and surfaced as a rose
   `N overdue` hint + danger card tone (light/dark) when > 0.
3. **No popstate sync** (`frontend/app/page.tsx`): only `hashchange` opened the
   drawer; Back/Forward left stale view/drawer state. Now one `syncFromHash` on
   `hashchange` + `popstate`: `#add-job` opens drawer, view hashes switch view and
   scroll to top, empty hash returns to Pipeline, leaving `#add-job` closes drawer.
4. **Prop naming**: `showToggle` renamed `showViewToggle` (Pipeline true, Jobs false).
5. **Search `/` hint** hidden below 1024px (was only below 768px).
6. **Kanban widths aligned to spec**: desktop column 310px (320px ≥1280px);
   mobile `flex: 0 0 min(84vw, 340px)`, snap-center.
7. **Bottom clearance**: `padding-bottom: calc(104px + env(safe-area-inset-bottom, 0px))`.
8. **Jobs sort** gained `Newest applied` and `Recently updated`.
9. **Companies card** shows active vs total (`1 active · 1 total`) + stage pills.
10. **Global button cursor** per ui-ux-pro-max checklist.

## QA (local seeded backend, throwaway account, Asia/Dhaka)

Seed: Cloud Gen (Applied, deadline +1d), Stripe (Screening, deadline −3d overdue),
Google (Saved). Frontend production build against local API.

- Viewports 360x800, 390x844, 768x1024, 1440x900 × light/dark ×
  Pipeline/Jobs/Companies/Applications = **32 combos, 0px page overflow, 0 page errors**.
- KPI verified: Total active 3, **Due soon 1 with `1 overdue`**, Response rate 50%.
- Back/Forward: Pipeline → Jobs → Back = Pipeline → Forward = Jobs.
  `#add-job` opens drawer; Back closes it; Forward reopens; Escape closes + clears hash.
- Jobs: Board/List toggle absent, sort options newest/deadline/title/company/applied/updated.
- Import button `aria-label`/`title` = `Import JSON`; `/` hint hidden at 390px, visible 1440px.
- Mobile column 327.6px at 390px viewport (84vw), stage pill click syncs active pill.
- Initials rendered GO / CG / ST. Screenshots visually checked (390 light, 1440 dark;
  PNGs local only, snapshot push is UTF-8 only).

## Validation

- `npx tsc --noEmit` clean.
- `npm run build` passed (Next.js 15.5.9).
- Backend `pytest` **20 passed**. No ESLint config exists — lint not claimed.

## Remaining / Phase 3 candidates (not in this pass)

- `JobExtras` (workMode/tags/currency/notes/reminder) still localStorage-only.
- `?limit=100` fetch instead of server pagination/search.
- Multi-step job+company+application creation not yet one atomic endpoint.
- Drag-and-drop desktop only; undo recreates with new IDs.
- Live Vercel verification + kz phone verdict after deploy.
