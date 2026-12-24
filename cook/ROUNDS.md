# Rounds: Job Tracker design v2

Bar: 9/10 layout, typography, color, components, mobile; 8.5 motion.

## Round 1
Rebuilt shell: white sidebar, ink/teal, summary strip, drawer forms, mobile bottom nav, split login without gradients.
Stills: docs/reports/design-v2-r1-*.png. Local API CORS blocked the first stills (Failed to fetch); harness fixed, not a product bug.

## Round 2
Data stills with two real applications (Cloud Gen, DNS Group) on a local throwaway account.
Self-check: pipeline visible, cards readable. Weakest: mobile pipeline below the fold, empty desktop columns too tall, dual nav active state.

## Round 3
Compact mobile summary, shorter columns, grammar fix, smaller mobile login panel.

## Critic (fresh context, no brief)
Scores: layout 6, typography 6, color 5, components 5, mobile 4. Overall 5.2/10.
Biggest gaps: mobile buries the work behind controls and an empty Saved column; redundant stat strip; raw ISO dates, pseudo-input next step, API text on login.

## Round 4 (critic fixes)
- Removed summary strip and login API/stack text.
- Mobile: only Add job in header; board auto-scrolls to first populated column.
- Human dates: "Deadline tomorrow", "Applied 23 Dec 2026", urgency color inside 7 days.
- Next step is plain text, not a fake input. Required markers and BDT salary labels in drawer.
- Cooler neutral palette (critic called v2 beige).
Final stills: docs/reports/design-v2-final-*.png. Honest status: below the 9/10 bar by critic score; kz verdict decides next round.
