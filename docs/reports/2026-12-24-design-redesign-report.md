# Job Tracker Design Redesign Report — 2026-12-24

## Goal
Make the Job Tracker site attractive and professional SaaS quality before Week 2 RAG work, without fake data and without changing API behaviour.

## Research patterns applied
- App shell with persistent sidebar navigation and topbar actions (Linear/Notion-style SaaS pattern).
- Kanban columns as meaningful workflow states with count in each column header.
- Cards designed for scanning: title first, company, then small high-signal metadata (location, deadline, applied date, next step).
- Board/list view toggle for dense review.
- Restrained status colour system so colour means state, not decoration.
- Sources consulted: SaaS kanban UX patterns (saasui.design), SaaS UI workflow patterns list, dashboard design references.

## Design system
- Colours: dark navy `#0b1226`, violet `#7c3aed`, teal `#14b8a6`, blue/amber status accents, light `#f4f6fb` app background.
- Typography: Inter-like system stack, tight display headings.
- Radius/shadow: 16–26px cards, soft layered shadows, gradient primary actions.

## Built
- Login split hero: navy/violet/teal gradient, headline, pipeline/deadline/application feature cards, polished auth card; compact mobile hero.
- Dashboard app shell: sidebar (Overview, Pipeline, Jobs, Companies, Applications), user block, logout; topbar greeting + Refresh/Add job.
- Stat cards: Jobs, Companies, Applications, Deadlines ≤7d with icon tones.
- Toolbar: search, status filter, company filter, Search/Clear, Board/List toggle.
- Kanban: Saved, Applied, Screening, Interview, Offer, Rejected, Accepted columns with counts, empty states, job cards, status move select.
- List view: applications table with status badges.
- Add/edit company and job forms, jobs list, applications list retained with polished cards and empty states.
- Mobile responsive: top nav scroll, 2-column stats, 82vw kanban columns, stacked forms.
- No fake data: all numbers/cards come from existing API; empty account shows honest zeroes/empty states.

## Verification
- TypeScript: `npx tsc --noEmit` passed.
- Production build: `npm run build` passed (Next.js 15.5.9, route `/` 5.22 kB, first load 107 kB).
- Screenshots checked visually:
  - `design-login-desktop.png` (1440×1000)
  - `design-login-mobile.png` (390×844)
  - `design-dashboard-desktop.png` (1440×1000)
  - `design-dashboard-mobile.png` (390×844)
- Screenshot dashboard used a local empty SQLite backend + throwaway design-check account because the screenshot browser could not fetch the live Render API directly; production API functions unchanged. Screenshots are local files (binary PNGs are not pushed through the GitHub snapshot connector).
- Visual fixes after screenshot: mobile login hero compacted so form is visible without long scroll.

## Deploy
- Vercel deploy is handled separately after push; frontend URL remains https://job-tracker-api-two.vercel.app
- Backend unchanged in this redesign.

## Limits / next
- Kanban status change uses select control, not drag-and-drop yet.
- No dark-mode toggle yet; sidebar/login are dark, workspace is light.
- Next polish candidates: drag-and-drop, job detail drawer, deadline urgency colours, import remaining applied jobs.
