# Selective affectUI integration — issue #28

Date: 2026-12-30. Branch `ui-ux`. No release; version stays 0.13.2.

## Inspection (Stage 1)
- Next.js 15.5.9, React 19.1.0, TypeScript 5, custom CSS only. No Tailwind, no
  `components.json`, no icon library (inline SVG paths in `components/ui.tsx`).
- affectUI registry checked live: `card` (classic, gray tray) and
  `card-clean` (single surface) are free with zero dependencies
  (`https://www.affectui.com/r/card-clean.json`). No Pro component used;
  nothing required `AFFECTUI_TOKEN`.
- `--aui-*` tokens mapped once in `globals.css` to Job Tracker indigo,
  surfaces, borders, radius and shadow, for both dark and light themes.

## Changes (Stages 2–4)
- New `frontend/components/affect.tsx`: `AuiCard`, `AuiCardHeader`,
  `AuiCardContent`, `AuiCardFooter` (transparent, 1px top separator — never
  the gray tray), `AuiBadge`. Adapted from the free MIT clean-card pattern;
  no new dependencies.
- Stage 2 Pipeline: working single-row toolbar, dates, skeleton and empty
  states preserved untouched; cards already use the elevated surface +
  lightweight NEXT row from issue #26, now backed by the `--aui-*` tokens.
- Stage 3 Companies (desktop + mobile): cards rebuilt on the clean-card
  anatomy — initials, name, location subtitle, website action, real
  active/total/stage counts as badges, transparent footer with Add job /
  Edit / overflow. No invented metrics.
- Stage 4 Mobile Applications/Jobs: list cards use the elevated
  `--aui-surface`, footer action row separated by a hairline with 40px
  touch targets, NEXT as a lightweight top-border row (no filled box).
  Archived stays inside Jobs Filters; 5-item bottom nav untouched.

## Verification
- `npx tsc --noEmit` pass, `npm test` pass, `npm run build` pass
  (27.7 kB route, 135 kB first load).
- Screenshots (mocked sample data, real `globals.css`, headless Chromium):
  `issue28-companies-1440-dark.png`, `issue28-companies-1440-light.png`,
  `issue28-mobile-390-dark.png` (untracked, per repo convention).
- Honest limit: screenshots use a harness page with sample markup, not a
  logged-in session; kz visual check on the Vercel preview still needed.
