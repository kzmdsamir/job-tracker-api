# Technical Debt and Roadmap

Verification taxonomy (verbatim): `VERIFIED IMPLEMENTED`, `PARTIALLY IMPLEMENTED`, `NOT IMPLEMENTED`, `CONFIGURED BUT UNVERIFIED`, `PRODUCTION VERIFIED`, `UNKNOWN / NEEDS VERIFICATION`. Code is source of truth; no live production check was run in this audit, so nothing here is newly labelled `PRODUCTION VERIFIED`. Current architecture is a modular monolith — keep it; no microservices/rewrite proposed.

| Priority | Item | Area | Impact | Effort | Risk reduction | Depends on |
|---|---|---|---|---|---|---|
| P0 | JWT fail-fast + key separation | Security | High | S | High | deploy env check |
| P0 | PAT delete restriction + audit | Security/Data | High | S | High | scope design |
| P1 | Service-layer web mutations + events | Data integrity | High | M | High | — |
| P1 | Schema bootstrap + migration CI (Postgres) | Reliability/DX | High | M | High | CI |
| P1 | CI: pytest, mcp tests, tsc, frontend test | DX | Medium | S | Medium | — |
| P2 | OAuth atomic redemption/rotation | Security | Medium | M | Medium | DB constraints |
| P2 | Pagination + atomic web create | Product/Perf | Medium | M | Medium | API |
| P2 | /mcp body/rate limits, CSP, session hardening | Security | Medium | M | Medium | frontend auth |
| P3 | SQL analytics aggregation, parity contract tests | Perf/AI-MCP | Medium | M | Low | event completeness |
| P3 | Logging/metrics, backup/restore drill | Ops | Medium | M | Medium | hosting access |

## Proposed future (separate from current)
Only after P0–P1: scheduled triage delivery via external cron calling `GET /analytics/daily-triage` with read PAT (endpoint exists; no scheduler in repo — `NOT IMPLEMENTED`), richer reply-event capture, and RLS policy rollout verified against live Supabase (`UNKNOWN / NEEDS VERIFICATION` today).
