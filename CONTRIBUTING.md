# Contributing

## Branch + commit convention

Use a category branch and a matching Conventional Commit scope:

| Category | Branch prefix | Commit scope |
| --- | --- | --- |
| UI / UX | `ui-ux/` | `feat(ui-ux): ...` / `fix(ui-ux): ...` |
| MCP | `mcp/` | `feat(mcp): ...` / `fix(mcp): ...` |
| Security | `security/` | `feat(security): ...` / `fix(security): ...` |
| Backend | `backend/` | `feat(backend): ...` / `fix(backend): ...` |
| Docs | `docs/` | `docs(docs): ...` |

Examples: `feat(ui-ux): add settings tabs`, `fix(mcp): handle revoked token`,
`chore(release): automate versioning`.

## Releases

Releases are automated with Release Please from `main`. Conventional Commits
drive the semantic version bump, `CHANGELOG.md`, Git tags, and GitHub Releases.
Do not create release tags manually.
