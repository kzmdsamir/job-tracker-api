# Job Tracker — Architecture Documentation

Evidence-driven, read-only audit of `job-tracker-api` (v0.12.0 in repo manifests). Verification taxonomy (verbatim): `VERIFIED IMPLEMENTED`, `PARTIALLY IMPLEMENTED`, `NOT IMPLEMENTED`, `CONFIGURED BUT UNVERIFIED`, `PRODUCTION VERIFIED`, `UNKNOWN / NEEDS VERIFICATION`. Code is source of truth; no live production check was run in this audit, so nothing here is newly labelled `PRODUCTION VERIFIED`.

## Snapshot
Next.js 15.5.9/React 19 frontend; FastAPI 0.168.5 backend; SQLAlchemy/PostgreSQL (Supabase-configured); local stdio MCP and remote Streamable HTTP `/mcp`, both Python MCP SDK `mcp==2.4.1` (`MCPServer`); 12 tools, 3 resources, 3 prompts; OAuth 2.1 PKCE for remote MCP; PATs for local/REST; event-backed analytics and soft-archive. See [SYSTEM_OVERVIEW.md](SYSTEM_OVERVIEW.md).

## Documents
- [EXECUTIVE_SUMMARY.md](EXECUTIVE_SUMMARY.md) — verdict, maturity rubric, top priorities
- [SYSTEM_OVERVIEW.md](SYSTEM_OVERVIEW.md) — context, phases, versions
- [BACKEND_ARCHITECTURE.md](BACKEND_ARCHITECTURE.md) · [FRONTEND_ARCHITECTURE.md](FRONTEND_ARCHITECTURE.md)
- [DATABASE_ARCHITECTURE.md](DATABASE_ARCHITECTURE.md) · [DATABASE_ERD.md](DATABASE_ERD.md)
- [API_REFERENCE.md](API_REFERENCE.md)
- [AUTHENTICATION_SECURITY.md](AUTHENTICATION_SECURITY.md)
- [MCP_ARCHITECTURE.md](MCP_ARCHITECTURE.md) · [MCP_TOOLS_RESOURCES_PROMPTS.md](MCP_TOOLS_RESOURCES_PROMPTS.md)
- [ANALYTICS_ARCHITECTURE.md](ANALYTICS_ARCHITECTURE.md) · [DOMAIN_AND_WORKFLOWS.md](DOMAIN_AND_WORKFLOWS.md)
- [DEPLOYMENT_INFRASTRUCTURE.md](DEPLOYMENT_INFRASTRUCTURE.md) · [TESTING_AND_QUALITY.md](TESTING_AND_QUALITY.md)
- [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md) — Phase 1–5 matrix
- [ARCHITECTURE_AUDIT.md](ARCHITECTURE_AUDIT.md) — findings with severity/scenario/fix
- [TECHNICAL_DEBT_AND_ROADMAP.md](TECHNICAL_DEBT_AND_ROADMAP.md) · [GLOSSARY.md](GLOSSARY.md)

## Diagrams
- [01](diagrams/01-system-context.mmd)
- [02](diagrams/02-high-level-architecture.mmd)
- [03](diagrams/03-backend-architecture.mmd)
- [04](diagrams/04-frontend-architecture.mmd)
- [05](diagrams/05-database-erd.mmd)
- [06](diagrams/06-auth-flows.mmd)
- [07](diagrams/07-application-lifecycle.mmd)
- [08](diagrams/08-quick-add-idempotency.mmd)
- [09](diagrams/09-mcp-architecture.mmd)
- [10](diagrams/10-mcp-tool-sequences.mmd)
- [11](diagrams/11-analytics-data-flow.mmd)
- [12](diagrams/12-deployment-infrastructure.mmd)
- [13](diagrams/13-data-flow-trust-boundaries.mmd)
- [14](diagrams/14-module-dependency-graph.mmd)
- [15](diagrams/15-end-to-end-request-lifecycle.mmd)

## Conventions
Citations are `path:line` (`symbol`). Env vars are names only, values redacted. Counts only; no PII, company/application records, tokens, or DSNs.
