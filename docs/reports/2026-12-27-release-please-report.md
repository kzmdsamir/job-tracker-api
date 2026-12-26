# Release Please setup — 2026-12-27

Issue: #15

## Verified current version
- Production `/health`: `0.13.0`
- `app/main.py`: `VERSION = "0.13.0"` (serves `/health`)
- `frontend/package.json`: `"version": "0.13.0"`

## Added
- `.github/workflows/release-please.yml` — push to `main`, `googleapis/release-please-action@v4`, `contents: write` + `pull-requests: write` only.
- `release-please-config.json` — `simple` release type, `bump-minor-pre-major`, changelog sections for feat/fix/perf/refactor/docs/chore, extra-files for `app/main.py` (generic, `x-release-please-version` marker) and `frontend/package.json` (json `$.version`).
- `.release-please-manifest.json` — `{ ".": "0.13.0" }`.
- `CONTRIBUTING.md` — category branch + commit scope convention.

No Git history rewritten, no manual tags, no business-logic change.

## Owner action
Enable: Settings -> Actions -> General -> Workflow permissions ->
Allow GitHub Actions to create and approve pull requests.
