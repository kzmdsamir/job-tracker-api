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
