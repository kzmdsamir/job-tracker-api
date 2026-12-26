# Archived control inside Jobs Filters panel (issue #19)

## Change
- Removed the standalone `Archived ○/●` pill from Jobs and Applications; no duplicate archive controls remain.
- `PipelineToolbar` gained optional `showArchived` / `setShowArchived` / `showArchivedFilter` props, enabled only on Jobs.
- Expanded filter panel now has a **Visibility** section: "Include archived jobs — Show previously archived roles." with an accessible `role="switch"` (`aria-checked`, 44px touch target, Indigo on-state, Light/Dark tokens).
- Filters badge counts `showArchived`; Reset filters clears it. Archive behavior, search, sort, and other filters unchanged; single existing `showArchived` state reused.
- Desktop: switch sits inline in the always-visible filter row, compact, helper text hidden.

## Verification
- `npm test`, `npx tsc --noEmit`, `npm run build` — pass.
- Headless Chromium (mocked API, sample data): mobile 390px Filters closed shows zero Archived control; open shows Visibility switch; toggle sets `aria-checked=true` and badge `Filters 1`; Reset clears; overflow `scrollWidth <= clientWidth` at 320/360/375/390/414/430/1440px — 13/13 pass.
- Screenshots: mobile 390 closed/open/archived-on/light-open, desktop 1440.

## Status
Branch `ui-ux`, not merged to main; release held for owner decision.
