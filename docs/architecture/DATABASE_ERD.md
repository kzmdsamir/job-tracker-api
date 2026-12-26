# Database ERD

Complete entity-relationship diagram for the 15 tables declared in
`app/models.py:31-370`, with every column, PK/FK/UK marker, and quoted
attribute comments:

**[diagrams/05-database-erd.mmd](diagrams/05-database-erd.mmd)**

The `.mmd` file is the single source for the diagram (not duplicated
here, so the two cannot drift). Column-level types, nullability,
defaults, CHECKs, and indexes are in
[DATABASE_ARCHITECTURE.md](DATABASE_ARCHITECTURE.md) §3; this document
covers relationships, cardinality, and domain boundaries.

## Verification taxonomy (verbatim)

- `VERIFIED IMPLEMENTED` — Direct executable evidence in source code, migrations, and/or tests.
- `PARTIALLY IMPLEMENTED` — Some logic exists, but required behavior/edge cases/guards are missing.
- `NOT IMPLEMENTED` — No implementation evidence found in the repository.
- `CONFIGURED BUT UNVERIFIED` — Config/wiring exists, but runtime behavior is not verified.
- `PRODUCTION VERIFIED` — Direct deployment/live smoke evidence present (cite exact source; never assume).
- `UNKNOWN / NEEDS VERIFICATION` — Repository lacks sufficient evidence (e.g., live DB state, RLS, secrets on Render/Vercel/Supabase).

All relationships below are `VERIFIED IMPLEMENTED` in models and
migrations. Whether the live database matches is
`UNKNOWN / NEEDS VERIFICATION` (no live DB was inspected; `schema.sql`
alone creates only 6 of the 15 tables — see
[DATABASE_ARCHITECTURE.md](DATABASE_ARCHITECTURE.md) §5).

## Relationship matrix

Cardinality reads parent → child. `ON DELETE` is the FK behaviour;
there is no `ON UPDATE` clause anywhere (default `NO ACTION`).

| Parent | Child | Cardinality | FK column | ON DELETE | Evidence |
|---|---|---|---|---|---|
| `users` | `companies` | 1 → 0..n | `companies.user_id` | CASCADE | `app/models.py:62` |
| `users` | `jobs` | 1 → 0..n | `jobs.user_id` | CASCADE | `app/models.py:89-91` |
| `users` | `api_tokens` | 1 → 0..n | `api_tokens.user_id` | CASCADE | `app/models.py:194-196` |
| `users` | `idempotency_keys` | 1 → 0..n | `idempotency_keys.user_id` | CASCADE | `app/models.py:216` |
| `users` | `application_events` | 1 → 0..n | `application_events.user_id` | CASCADE | `app/models.py:232` |
| `users` | `audit_logs` | 1 → 0..n | `audit_logs.user_id` | CASCADE | `app/models.py:252` |
| `users` | `oauth_grants` | 1 → 0..n | `oauth_grants.user_id` | CASCADE | `app/models.py:294` |
| `users` | `oauth_authorization_codes` | 1 → 0..n | `oauth_authorization_codes.user_id` | CASCADE | `app/models.py:330` |
| `users` | `oauth_access_tokens` | 1 → 0..n | `oauth_access_tokens.user_id` | CASCADE | `app/models.py:347` |
| `users` | `oauth_refresh_tokens` | 1 → 0..n | `oauth_refresh_tokens.user_id` | CASCADE | `app/models.py:363` |
| `companies` | `jobs` | 0..1 → 0..n | `jobs.company_id` (nullable) | SET NULL | `app/models.py:92-94` |
| `jobs` | `applications` | 1 → 0..1 | `applications.job_id` (unique) | CASCADE | `app/models.py:139`, `app/models.py:143-145` |
| `applications` | `notes` | 1 → 0..n | `notes.application_id` | CASCADE | `app/models.py:171-175` |
| `applications` | `application_events` | 1 → 0..n | `application_events.application_id` | CASCADE | `app/models.py:233` |
| `api_tokens` | `audit_logs` | 0..1 → 0..n | `audit_logs.token_id` (nullable) | SET NULL | `app/models.py:254` |
| `oauth_clients` | `oauth_grants` | 1 → 0..n | `oauth_grants.client_id` → `oauth_clients.client_id` | CASCADE | `app/models.py:295` |
| `oauth_clients` | `oauth_authorization_requests` | 1 → 0..n | `oauth_authorization_requests.client_id` → `oauth_clients.client_id` | CASCADE | `app/models.py:311` |
| `oauth_clients` | `oauth_authorization_codes` | 1 → 0..n | `oauth_authorization_codes.client_id` → `oauth_clients.client_id` | CASCADE | `app/models.py:329` |
| `oauth_clients` | `oauth_access_tokens` | 1 → 0..n | `oauth_access_tokens.client_id` → `oauth_clients.client_id` | CASCADE | `app/models.py:346` |
| `oauth_clients` | `oauth_refresh_tokens` | 1 → 0..n | `oauth_refresh_tokens.client_id` → `oauth_clients.client_id` | CASCADE | `app/models.py:362` |

Notes on shape:

- **One application per job, enforced by `UNIQUE(job_id)`**
  (`app/models.py:139`), mirrored as a one-to-one ORM relationship
  (`app/models.py:116-118`). Re-applying to the same job row is
  impossible; a repeat application must be a new `jobs` row (quick-add
  duplicate warnings exist precisely because of this).
- **OAuth child tables FK to the business key `oauth_clients.client_id`**
  (unique VARCHAR), not the surrogate `id`. Renaming a `client_id` would
  be blocked by `NO ACTION` on update while children exist.
- **No FK (deliberate or omitted):** `audit_logs.oauth_client_id`,
  `audit_logs.oauth_token_id`, `oauth_refresh_tokens.replaced_by_id`
  (`app/models.py:256-257`, `app/models.py:369`). Audit attribution
  survives client/token deletion; the refresh rotation chain is
  unenforced.
- **Composite uniques not visible as single-column UK in the diagram:**
  `companies (user_id, name, location)` (`app/models.py:59`),
  `idempotency_keys (user_id, operation, key)` (`app/models.py:213`),
  `oauth_grants (user_id, client_id, resource)` (`app/models.py:291`).
  PostgreSQL treats NULLs as distinct, so the companies constraint does
  not prevent duplicate `(user, name, NULL)` rows.

## Domain boundaries

| Domain | Tables | Boundary rule |
|---|---|---|
| Business | `companies`, `jobs`, `applications`, `notes` | Everything reachable from `users` via `jobs`; `applications`/`notes` have no own `user_id` and inherit ownership transitively |
| Agent auth (local) | `api_tokens` | Hashed PATs only; raw token never stored |
| History & accountability | `application_events` (business timeline) vs `audit_logs` (actor accountability) | Separate tables, separate writers (`app/services/tracker_service.py:109-137`); events cascade with the application, audit rows survive token deletion (SET NULL) but cascade with the user |
| Idempotency | `idempotency_keys` | Stores full response bodies; no expiry |
| OAuth (remote) | `oauth_clients`, `oauth_grants`, `oauth_authorization_requests`, `oauth_authorization_codes`, `oauth_access_tokens`, `oauth_refresh_tokens` | `oauth_clients` is global (no owner); the user binding appears at grant/code/token level; pending consent requests are ownerless until approved |

Cross-domain links are intentionally few: `audit_logs` → `api_tokens`
(SET NULL) and the FK-less OAuth attribution columns. Business tables
never reference auth/OAuth tables, so revoking credentials cannot
cascade into tracker data. The reverse is not true for user deletion:
deleting a `users` row cascades through every domain except
`oauth_clients` (global) and ownerless pending
`oauth_authorization_requests`.

## Ownership reading of the diagram

- Direct `user_id`: `companies`, `jobs`, `api_tokens`,
  `idempotency_keys`, `application_events`, `audit_logs`,
  `oauth_grants`, `oauth_authorization_codes`, `oauth_access_tokens`,
  `oauth_refresh_tokens`.
- Transitive: `applications` (via `jobs`), `notes` (via
  `applications` → `jobs`). Application code joins to enforce this
  (`app/services/tracker_service.py:160-169`, `app/routes.py:632-641`).
- None: `oauth_clients` (global registry),
  `oauth_authorization_requests` (bound by unguessable `request_id`
  until a JWT user approves).

Database-level enforcement of these boundaries (RLS) is
`UNKNOWN / NEEDS VERIFICATION`: repo SQL enables RLS only on
`api_tokens`, with no policies anywhere — see
[DATABASE_ARCHITECTURE.md](DATABASE_ARCHITECTURE.md) §6.
