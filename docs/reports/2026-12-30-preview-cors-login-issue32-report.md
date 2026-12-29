# Preview CORS login fix (issue #32)

## Problem

Logging in from a Vercel preview deployment showed "Failed to fetch".
The preview frontend calls the production backend, whose CORS allowlist
contained only the production frontend origin and localhost. Verified
live: preflight `OPTIONS /auth/login` from the preview origin returned
400 with no `Access-Control-Allow-Origin`; from the production origin it
returned 200. The `/auth` origin guard would also have rejected the
preview origin with 403.

## Fix

- `app/config.py`: scoped preview pattern
  `https://job-tracker-api(-[a-z0-9-]+)?-kazisamirs-projects\.vercel\.app`
  (this project's branch/hash preview URLs under the team slug only),
  overridable via `CORS_ORIGIN_REGEX` (empty disables). New
  `is_allowed_origin()` combines exact origins + pattern.
- `app/main.py`: CORS middleware gets `allow_origin_regex`; the
  `/auth` + `/oauth` + `/mcp` origin guard uses `is_allowed_origin()`.
- Unrelated `*.vercel.app` origins remain rejected (existing test kept).
- MCP transport-security allowed origins stay exact-only.

## Verification

- Backend suite: 64 passed, including new tests: preview preflight 200
  with matching `Access-Control-Allow-Origin`; guard passes preview
  origin, rejects unrelated Vercel origin with 403.
- Live verification pending backend deploy: after deploy, preflight from
  the preview origin must return 200 and preview login must succeed.
