# Design v2 report: Cook workflow applied

Date: 2026-12-24. Source studied: Leon Lin Cook workflow video (youtu.be/-bv2xKQzZio) and github.com/Leonxlnx/cook (SKILL.md, rules, target-and-bar, loop-and-critics). Transcript was not accessible; description, chapters and the repo were read in full.

## What the workflow says
Short prompt, strong references. Mockups/stills first. Set a numeric bar per dimension. Ban the slop that makes AI design look AI-made. Design first, motion after. Feedback with targets, another model judges. Loop build, stills, fresh-context critics, fixes until the bar.

## Bar and references
References as minimum bar: Linear/Attio quiet product UI, Huntr/Teal pipeline-first job trackers, kz phone screenshot as anti-reference. Bar 9/10 layout, typography, color, components, mobile; 8.5 motion. Brief in `cook/BRIEF.md`, rounds in `cook/ROUNDS.md`.

## Slop removed from v1
Eyebrow labels, purple gradients and purple default accent, glowing hero, hero feature cards, unicode-glyph icons, oversized greeting, card-per-stat, dark navy sidebar squeezing mobile, always-open add forms filling the page, API URL and stack text on login, raw ISO dates.

## V2 built
- White sidebar (desktop), top bar + bottom navigation (mobile, breakpoint 1023px so landscape phones never squeeze).
- Pipeline first: title, one-line summary, search/filters, board. Records (Jobs/Companies/Applications) as tabs below.
- Add/edit job and company in a drawer; bottom sheet on mobile; Escape closes.
- Ink + deep teal accent, hairline borders, 13-14px dense type, SVG icons, status dots.
- Human dates with urgency: "Deadline tomorrow" in amber inside 7 days.
- Mobile board auto-scrolls to the first populated column; only Add job in the mobile header.
- Subtle motion: drawer slide, content rise, reduced-motion respected.
- No fake data. Screenshot seed was a local throwaway account holding kz's two real applications (Cloud Gen, DNS Group); nothing seeded in production.

## Critic round
Fresh-context critic scored the round-3 stills: layout 6, typography 6, color 5, components 5, mobile 4, overall 5.2/10 against the 9 bar. Round 4 applied its three biggest gaps (mobile burial, redundant stat strip, implementation-looking cards). Final stills: `design-v2-final-desktop.png`, `design-v2-final-mobile.png`, `design-v2-final-login-desktop.png`, `design-v2-final-drawer-mobile.png` (local only, binary not pushed).

Honest status: improved and mobile-fixed, but not proven at the 9/10 bar. kz verdict on the live site decides the next round.

## Verified
TypeScript clean, production build passed, backend pytest 20 passed, slop scan clean (no gradients/eyebrows in frontend CSS/TSX).
