# Selective affectUI integration — issue #28 (redo)

Date: 2026-12-30. Branch `ui-ux`, PR #29. No merge, no release;
version stays 0.13.2. No Tailwind, no new dependencies, no Pro components.

## Why the redo
kz rejected the first preview ("look very bad"). Verified causes: the
screenshots were a harness page with sample markup (not the real app),
monogram initials were near-invisible pastel in dark theme, badges were
dark indigo on dark, cards had large empty voids, and footer buttons
rendered black. This pass fixes the components and the preview method.

## affectUI registry research (free, zero dependencies)
Checked live at affectui.com: Card (Clean) `/r/card-clean.json`,
Badge `/r/badge.json`, Avatar `/r/avatar.json`,
Dropdown Menu `/r/dropdown-menu.json` — all free, `dependencies: []`.
Segmented Control, Skeleton and Empty State also exist; skipped because
the app already has working equivalents (board/list toggle, skeleton
board, empty states) and churn there had no visual payoff. Pro
components were not used; nothing required `AFFECTUI_TOKEN`.

Real specs applied:
- Card (Clean): padding 16, gap 12, 13px/20px text, hairline border +
  soft shadow, radius 10, header = icon + title + muted description +
  action, footer min-height 28 with a 1px separator and no gray tray.
- Badge: soft-tint tones neutral/info/success/warning/danger/purple,
  small height, optional dot, live pulse and count.
- Avatar: square shape radius 30%, soft-hue initials across 8 hues,
  sizes 20/24/32/40.
- Dropdown Menu: soft panel, radius, gliding hover highlight, danger
  item, divider, description text, keyboard + typeahead.

## Changes
- `frontend/components/affect.tsx` rewritten: `AuiCard`,
  `AuiCardHeader` (icon/title/description/action), `AuiCardContent`,
  `AuiCardFooter`, `AuiBadge` (tone/dot/live/count), `AuiAvatar`
  (name, shape=square|circle, size). Avatar hue travels as a CSS
  variable; light theme = pale tint + deep ink, dark theme = deep tint
  + pale ink, so initials are readable in both themes.
- `frontend/app/globals.css`: `--aui-*` tokens mapped to the indigo
  identity for both themes; badge tone + stage colours with explicit
  dark variants; menu panel restyled to the affectUI dropdown look
  (soft elevated panel, radius 12, gliding hover/focus highlight,
  danger hover, divider, description). Footer quiet buttons are
  transparent with a hairline border and full-strength text.
- Companies (desktop + mobile): square Avatar 40, name + location,
  website icon action + overflow menu in the header (Open website /
  Edit company / divider / Delete), metrics as badges (active = info
  with dot + count, total = neutral + count, stages keep stage colours,
  badge-shaped), transparent footer with Add job / Edit. Counts are the
  real computed values; no invented metrics. Compact height, no voids.
- Mobile Applications / Jobs / Pipeline-list cards: same card anatomy,
  Avatar 40, stage pill or status select in the header, tag badges
  capped at 2 + "+N", lightweight NEXT row (top border, sentence-case
  text), footer separator with 40px touch targets. Single-row toolbar,
  dates, archived-in-filters and the 5-item bottom nav untouched; all
  actions and logic preserved.
- Pipeline JobCard: Avatar replaces the pastel monogram, tech tags are
  purple badges (2 + "+N"), danger divider in the card menu. Layout,
  drag, dates and NEXT behaviour unchanged.
- Desktop Jobs/Applications tables: Avatar 32 replaces monograms.
- `OverflowMenu`/`PortalMenu`: portal, Escape and outside-click kept;
  added ArrowUp/Down/Home/End navigation and typeahead, plus optional
  item description and divider-before.

## Preview method (honest)
Real frontend (`next build` + `next start`) driven in headless Chromium
with the API mocked by request interception — full app shell
(sidebar/header/toolbar/bottom nav) visible, realistic sample data
labelled in the UI as "Kazi Samir (sample data)" /
sample@example.com. Not a logged-in production session; kz visual
check on the Vercel preview of PR #29 is still the deciding test.
Every screenshot was visually inspected and iterated (fixed uppercase
NEXT text and mobile card dead space found in the first pass).

Screenshots (untracked, per repo convention):
- `issue28-companies-1440-dark.png`, `issue28-companies-1440-light.png`
- `issue28-companies-menu-1440-dark.png` (overflow menu open)
- `issue28-pipeline-1440-dark.png`, `issue28-pipeline-1440-light.png`
- `issue28-mobile-applications-390-dark.png`
- `issue28-mobile-jobs-390-dark.png`
- `issue28-mobile-companies-390-dark.png`

## Verification
- `npx tsc --noEmit` pass.
- `npm test` pass (extrasSync, mcpConfig, utils date tests).
- `npm run build` pass (route 28 kB, first load 135 kB).
- Version unchanged at 0.13.2; PR #29 not merged.
