# Cohesive polish — limited-data mobile list rows + desktop Companies (issue #28)

- Mobile Jobs/Applications/Companies: one divided list, rows show only what matters —
  initials, title (max 2 lines), company, one meta line (location · work mode), stage pill, ⋮ menu.
  Tags, deadline chips, salary/location clutter and inline Edit/Move buttons hidden on mobile
  (actions remain in ⋮ / status select). Applications rows gained initials + one-line NEXT.
  Companies rows: name, location, active count, chevron, ⋮.
- Desktop Companies: clean single-surface cards — header (initials, name, location, active count, ⋮
  with Add job/Edit/Website/Delete), real metrics line (roles · stage counts), hairline footer
  (last applied date · View jobs → filters Jobs by company). No gray tray, no hover lift.
- Add Job form already polished in previous commit (sections, hints, unified 40px tokens,
  color-scheme, indigo focus); untouched here. Pipeline toolbar/dates/bottom nav untouched.
- Pure custom CSS tokens; no affectUI code copied, no Tailwind, no new colours.
- Verified: tsc, npm test, production build pass. Preview screenshots (sample data, real CSS):
  issue28-cohesive-preview.png (desktop Companies), issue28-cohesive-mobile.png (390px rows).

## Follow-up — glass monogram tiles, initials, stage dots

- Company monograms no longer use solid bright pastel fills. Shared
  `CompanyMonogram` (components/ui.tsx) passes only a deterministic
  `--mono-hue`; globals.css renders a low-contrast glass tile in both themes
  (dark: ~11% tint fill, ~20% border, soft tinted text; light: ~7% fill,
  subtle border, dark tinted text). 36px desktop Companies cards, 34px
  elsewhere, 32px mobile list rows, radius 8px, 12px/600 initials.
  Applied everywhere the old inline pastel style was used: Pipeline cards,
  Jobs/Applications tables + mobile rows, Companies cards/rows.
- `companyInitials` fixed properly: first letters of first two words
  (Nagorik Technologies → NT, Innjoy Technology Ltd. → IT, Sample Studio →
  SS), camelCase humps for single words (WorkSprout → WS, GoInnovior → GI),
  trailing legal suffixes dropped (Acme Ltd → AC). Unit tests added.
- Stage dots: pill dots now carry their own `st-<stage>` class (StatusPill +
  StatusPillSelect) and dark theme gets muted-but-distinct stage tokens —
  Saved slate, Applied blue, Screening violet (Interview amber, Offer/
  Accepted green, Rejected rose). No layout changes.
- Verified: npm test (incl. new initials tests), tsc --noEmit, production
  build pass. Preview screenshots (sample data, real globals.css, headless
  Chromium; untracked per repo convention): issue28-companies-glass-dark.png,
  issue28-companies-glass-light.png, issue28-mobile-rows-glass-dark.png,
  issue28-mobile-rows-glass-light.png.
