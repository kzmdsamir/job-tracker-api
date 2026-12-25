# Session-expired UX fix — 2026-12-26

## Root cause
- Access tokens expired after 24 hours.
- The frontend API helper discarded the HTTP status and threw only the detail text (`Invalid or expired token`).
- The dashboard loader only cleared the token when the message matched `401|credential`, so it stayed on an empty dashboard with a red toast instead of returning to login.

## Fix
- `ApiError` now carries the HTTP status.
- Any authenticated request returning 401 dispatches a session-expired event; the app clears the stored token and in-memory data, closes overlays, and shows the login screen with: "Session expired. Your data is safe — please log in again."
- Login/register 401s (no stored token) do not trigger the session-expired path.
- Default access-token lifetime extended from 24 hours to 7 days (`ACCESS_TOKEN_EXPIRE_MINUTES`, still env-configurable). Existing expired tokens still require one fresh login; data in PostgreSQL is untouched.

## Verification
- Backend pytest: 24 passed (includes 7-day token lifetime test).
- Frontend `tsc --noEmit` clean; `npm run build` passed.
- Browser E2E (390px, mocked API 401): login screen shown, stored token cleared, session-expired message visible.
