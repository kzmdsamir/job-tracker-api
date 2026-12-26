# Frontend Architecture

> Scope: the Next.js web client in `frontend/`, traced from executable code.
> Companion diagram: [04-frontend-architecture.mmd](diagrams/04-frontend-architecture.mmd).
> Related: [ANALYTICS_ARCHITECTURE.md](ANALYTICS_ARCHITECTURE.md),
> [DOMAIN_AND_WORKFLOWS.md](DOMAIN_AND_WORKFLOWS.md),
> [15-end-to-end-request-lifecycle.mmd](diagrams/15-end-to-end-request-lifecycle.mmd).
>
> Verification taxonomy (verbatim): `VERIFIED IMPLEMENTED`,
> `PARTIALLY IMPLEMENTED`, `NOT IMPLEMENTED`, `CONFIGURED BUT UNVERIFIED`,
> `PRODUCTION VERIFIED`, `UNKNOWN / NEEDS VERIFICATION`. No claim in this
> document is marked `PRODUCTION VERIFIED`: this slice inspected source only
> and ran no live deployment check.

## 1. Verdict

The frontend is a **single-page, client-rendered application shell** with one
additional OAuth consent route. It is not a multi-route App Router site and
it has no server-side data fetching, no global store library, and no CSS
framework. Almost all orchestration lives in one 1,077-line component,
`frontend/app/page.tsx:33` (`Home`), which owns auth state, the loaded
companies/jobs/applications, view selection, filters, drawers, toasts,
import/export, legacy sync, and every mutation callback passed to child
components.

| Feature | Status | Evidence |
|---|---|---|
| Next.js/React/TypeScript shell | `VERIFIED IMPLEMENTED` | `frontend/package.json:13` pins `next` 15.5.9, `react`/`react-dom` 19.1.0; TypeScript is a dev dependency (`frontend/package.json:21`); `frontend/next.config.ts:1` is an empty config |
| Six in-app views (pipeline/jobs/companies/applications/analytics/settings) | `VERIFIED IMPLEMENTED` | View union and nav at `frontend/app/page.tsx:22`; conditional rendering at `frontend/app/page.tsx:637`, `:765`, `:877`, `:933`, `:1024`, `:1031` |
| Hash-based view/drawer history | `VERIFIED IMPLEMENTED` | Boot hash read `frontend/app/page.tsx:83`; `hashchange`/`popstate` sync `frontend/app/page.tsx:129`; `goView` pushes `#<view>` at `frontend/app/page.tsx:147`; `#add-job` drawer hash at `frontend/app/page.tsx:120` |
| Server-side rendering of tracker data | `NOT IMPLEMENTED` | `frontend/app/page.tsx:1`, `frontend/app/oauth/consent/page.tsx:1`, and every component file start with `"use client"`; the only server component is the root layout (`frontend/app/layout.tsx:11`), which renders metadata, fonts, and a theme script |
| Pagination beyond the first page | `PARTIALLY IMPLEMENTED` | Initial load requests `limit=100` for companies, jobs, and applications and never follows `total`/`skip` (`frontend/app/page.tsx:103`); see §4 |
| Analytics view | `VERIFIED IMPLEMENTED` | `frontend/components/AnalyticsView.tsx:19`; rendering caveats in §8 and in [ANALYTICS_ARCHITECTURE.md](ANALYTICS_ARCHITECTURE.md) |
| Connected Apps / PAT settings | `VERIFIED IMPLEMENTED` | `frontend/components/SettingsView.tsx:103` |
| OAuth consent UI | `VERIFIED IMPLEMENTED` | `frontend/app/oauth/consent/page.tsx:6` |
| Legacy `localStorage` extras sync | `PARTIALLY IMPLEMENTED` | Safe server-wins plan in `frontend/lib/extrasSync.ts:48`, but the plan is computed only over the first 100 loaded jobs/applications and skipped jobs do not block the synced flag (§9) |
| Light/dark theme | `VERIFIED IMPLEMENTED` | Pre-hydration script `frontend/app/layout.tsx:9`; toggle/persist `frontend/app/page.tsx:149`; CSS variables `frontend/app/globals.css:2` and dark overrides `frontend/app/globals.css:14` |
| Frontend automated tests | `PARTIALLY IMPLEMENTED` | One Node test for extras sync (`frontend/tests/extrasSync.test.mjs:1`, wired as `npm test` in `frontend/package.json:10`); no component, routing, or end-to-end tests exist in `frontend/` |

## 2. Routes and view model

There are exactly two Next.js routes in the tracked tree:

1. `/` — `frontend/app/page.tsx` (`Home`, line 33). Login/register, the app
   shell, and all six views live here.
2. `/oauth/consent` — `frontend/app/oauth/consent/page.tsx`
   (`OAuthConsentPage`, line 6).

`frontend/app/layout.tsx:11` (`RootLayout`) wraps both: it imports
`globals.css`, sets metadata (`frontend/app/layout.tsx:4`), loads Inter and
JetBrains Mono from Google Fonts (`frontend/app/layout.tsx:15`), and inlines
a theme bootstrap script (`frontend/app/layout.tsx:9`, injected at line 21)
that reads `jt_theme` from `localStorage`, falls back to
`prefers-color-scheme`, and sets `document.documentElement.dataset.theme`
before first paint. `suppressHydrationWarning` is set on `<html>`
(`frontend/app/layout.tsx:13`) because that script mutates the DOM outside
React.

Inside `/`, "routing" is a `view` state variable
(`frontend/app/page.tsx:49`) mirrored into the URL hash. The sidebar renders
all six nav items (`frontend/app/page.tsx:588`); the mobile bottom nav is a
filtered subset — pipeline, jobs, applications, settings
(`frontend/app/page.tsx:31`, rendered at `frontend/app/page.tsx:1036`).
Analytics is reachable on mobile through the header chart button
(`frontend/app/page.tsx:614`); Companies has no mobile nav entry and is only
reachable by hash (`#companies`) on small screens, because the sidebar is
hidden at `max-width:767px` (`frontend/app/globals.css:420`).

Consequences of the hash model, all verified in code:

- Views are not independently loadable server routes; a refresh always boots
  `Home`, reads the hash (`frontend/app/page.tsx:83`), then fetches data.
- Unknown hashes fall back to the pipeline view
  (`frontend/app/page.tsx:137`).
- The add/edit drawer participates in history via `#add-job`
  (`frontend/app/page.tsx:121`), so Back closes the drawer instead of
  leaving the app. Editing an existing job also uses `#add-job`; the edited
  job id is state only (`frontend/app/page.tsx:54`) and is lost on refresh.

## 3. State management

There is no Redux/Zustand/React Query/SWR dependency
(`frontend/package.json:12` lists only Next and React). State is plain React
hooks in `Home` plus local component state:

- **Session state**: `token`, `user`, `mode` (login/register), `auth` form
  (`frontend/app/page.tsx:34`).
- **Server data**: `stats`, `companies`, `jobs`, `applications`
  (`frontend/app/page.tsx:39`), replaced wholesale by `load()` and mutated
  optimistically for stage moves and next-step edits (§6).
- **UI state**: `view`, `boardView` (board/list), `filters`, drawer/company
  drawer/confirm/toast state, `dragId`, `collapsed`, per-view search strings,
  `showArchived`, `jobSort`, `activeStage`, `theme`
  (`frontend/app/page.tsx:49`).
- **Derived data**: `appByJob` map (`frontend/app/page.tsx:220`),
  `matches` predicate (`frontend/app/page.tsx:480`), and the
  `filteredApps`/`filteredJobs`/`filteredCompanies`/`filteredApplications`
  memos (`frontend/app/page.tsx:504`). Filtering, searching, and sorting are
  entirely client-side over the loaded page of data; the backend search
  parameters are not used by the web UI.
- **Child-local state**: drawer form (`frontend/components/AddJobDrawer.tsx:24`),
  analytics window/data (`frontend/components/AnalyticsView.tsx:25`),
  settings PAT/client lists (`frontend/components/SettingsView.tsx:104`),
  toolbar search debounce (`frontend/components/PipelineToolbar.tsx:15`),
  card menu/next-step editing (`frontend/components/JobCard.tsx:20`).

Persisted browser state is limited to four `localStorage` keys:
`job_tracker_token` (JWT, `frontend/app/page.tsx:78`), `jt_theme`
(`frontend/app/page.tsx:153`), `jt_sidebar` (`frontend/app/page.tsx:81`),
and the legacy extras pair `job_tracker_extras_v1` /
`job_tracker_extras_v1_synced` (§9). The JWT in `localStorage` is readable by
any script running on the origin; that is a deliberate current design, and
its risk is assessed in the security document, not here.

## 4. Data loading and the 100-row ceiling

`load()` (`frontend/app/page.tsx:99`) fires five requests in parallel with
`Promise.all`: `GET /auth/me`, `GET /stats`, `GET /companies?limit=100`,
`GET /jobs?limit=100&include_archived=true`, and
`GET /applications?limit=100&include_archived=true`
(`frontend/app/page.tsx:103`). Results replace state in one batch
(`frontend/app/page.tsx:110`). It runs on token change
(`frontend/app/page.tsx:118`), after most mutations, and on manual refresh.

Verified limitations:

- **Silent truncation.** The API page envelope carries `total`
  (`frontend/lib/api.ts:11`), but the UI never compares `total` with the
  loaded count and offers no "load more". With more than 100 jobs or
  applications, the board, tables, filters, KPI strip, export, and legacy
  sync all operate on a subset with no warning. Status:
  `PARTIALLY IMPLEMENTED` for large accounts.
- **All-or-nothing failure.** Because the five calls share one
  `Promise.all`, one failing endpoint discards the other four results; the
  catch shows a toast (or stays silent on 401, §5) and leaves previous state
  in place (`frontend/app/page.tsx:111`).
- **Stats are loaded but mostly unused for KPIs.** `stats` drives only the
  loading subtitle check (`frontend/app/page.tsx:640`); the KPI strip
  recomputes its own numbers client-side (§8), so `/stats` and the visible
  KPIs can disagree.

## 5. API client, auth, and session expiry

`frontend/lib/api.ts:40` (`api<T>`) is the single fetch wrapper. It prefixes
`API_URL` — `NEXT_PUBLIC_API_URL` if set, otherwise a hard-coded production
fallback, with any trailing slash stripped (`frontend/lib/api.ts:1`) — sets
`Content-Type: application/json`, adds `Authorization: Bearer <token>` when a
token is passed, parses the error body's `detail` into an `ApiError`
(`frontend/lib/api.ts:34`, thrown at line 51), returns `undefined` for 204
(line 53), and otherwise returns parsed JSON. There is no request timeout,
no retry, and no abort handling in the client; a hung request hangs the
calling spinner.

Session handling:

- Login/register POST to `/auth/login` or `/auth/register`
  (`frontend/app/page.tsx:208`); the returned token is stored in
  `localStorage` and state (`frontend/app/page.tsx:209`). The auth form is
  rendered by `Home` itself when `token` is null
  (`frontend/app/page.tsx:531`), with register password `minLength={8}`
  (`frontend/app/page.tsx:548`).
- On any 401 response to an authenticated call, `api()` dispatches the
  `job-tracker:session-expired` window event (`frontend/lib/api.ts:38`,
  dispatched at line 49). `Home` listens once
  (`frontend/app/page.tsx:88`), clears the stored token and all loaded data,
  closes drawers/dialogs, returns to login mode, and shows "Session expired.
  Your data is safe — please log in again." (`frontend/app/page.tsx:93`).
  `load()` deliberately suppresses its own toast for 401 so the listener's
  message is the only one (`frontend/app/page.tsx:113`).
- Logout is purely local: remove the token, clear state
  (`frontend/app/page.tsx:215`). No server revocation call exists for the
  web JWT.
- The consent page reuses the same stored token
  (`frontend/app/oauth/consent/page.tsx:17`) and handles its own 401s by
  clearing the token and asking the user to log in and reopen the link
  (`frontend/app/oauth/consent/page.tsx:26`). There is no return-to-consent
  redirect after login; the user must keep the original link
  (`frontend/app/oauth/consent/page.tsx:88`).

Type contracts for the wire format live in `frontend/lib/api.ts`: `Status`
and `STATUSES` (lines 2–3), `User`/`Company`/`Job`/`Application`/`Note`/
`Stats`/`Page<T>` (lines 4–11), PAT/OAuth shapes (lines 14–32), and the
analytics shapes `Ratio`/`StaleApplication`/`AnalyticsOverview`
(lines 58–73). These are compile-time only; responses are cast, not
validated at runtime.

## 6. Mutation workflows

All mutations are orchestrated by callbacks in `Home`; child components are
presentational plus local form state.

### 6.1 Create/edit job (drawer) — non-atomic

`saveJobForm` (`frontend/app/page.tsx:265`) performs up to three sequential
requests: resolve the company by case-insensitive name from loaded state,
creating it (`POST /companies`) or patching its website if changed
(`frontend/app/page.tsx:269`); create or patch the job
(`frontend/app/page.tsx:287`); then patch the existing application or create
one (`frontend/app/page.tsx:300`). It does **not** use the atomic
`POST /jobs/quick-add` endpoint (see
[DOMAIN_AND_WORKFLOWS.md](DOMAIN_AND_WORKFLOWS.md) §6). A failure midway
leaves the earlier writes committed — for example a created company and job
with no application — and the toast reports only the final error
(`frontend/app/page.tsx:309`). Retrying can then create a second job for the
same role. Status: `PARTIALLY IMPLEMENTED` as a transactional workflow;
each individual request is `VERIFIED IMPLEMENTED`.

Drawer details (`frontend/components/AddJobDrawer.tsx:20`): local
`JobFormState` (line 8) with defaults work mode "On-site", stage "saved",
currency "BDT" (line 14); validation for required title/company, URL shape,
salary order, and deadline-before-applied (line 54); quick-paste URL that
prefills source URL, company name from the hostname's first label, and
company website (line 76); stage pills that exclude `accepted` and stamp
`appliedAt` with the **browser-local** today (`todayISO`,
`frontend/lib/utils.ts:62`) when a non-saved stage is picked (line 163);
focus trap, Escape-to-close, and focus restore (line 34). Because the drawer
stamps `appliedAt` itself, the backend's user-timezone defaulting is usually
bypassed for web-created applications (see
[DOMAIN_AND_WORKFLOWS.md](DOMAIN_AND_WORKFLOWS.md) §4). The form's `notes`
field is the job **description**, not an application note
(`frontend/app/page.tsx:285`, labelled "Job description" at
`frontend/components/AddJobDrawer.tsx:217`).

`formForJob` (`frontend/app/page.tsx:247`) seeds the edit form from the job,
its application, and — only while legacy sync is outstanding — legacy extras
fallbacks for work mode, currency, tags, and reminder.

### 6.2 Stage moves and next step — optimistic with rollback

`moveStatus` (`frontend/app/page.tsx:223`) updates local state immediately,
PATCHes `/applications/{id}` with `{status}`, merges the response while
keeping the local `job` object, refreshes `/stats` fire-and-forget, and
restores the previous array on error. Entry points: drag-and-drop
(`frontend/components/JobCard.tsx:33` sets the application id as drag data;
`frontend/components/KanbanColumn.tsx:14` handles dragover/drop, wired at
`frontend/app/page.tsx:691`), the status pill select
(`frontend/components/ui.tsx:123`), and "Move to next stage"/"Mark applied"
buttons in the jobs tables (`frontend/app/page.tsx:801`). `patchNextStep`
(`frontend/app/page.tsx:238`) uses the same optimistic pattern for
`next_step`. No transition restrictions are enforced in the UI: the pill
select offers every status (`frontend/components/ui.tsx:134`), matching the
backend's any-to-any rule.

### 6.3 Duplicate, delete, undo, import, export

- Duplicate copies the job fields into `POST /jobs`, then creates a `saved`
  application (`frontend/app/page.tsx:315`). Notes, events, archive state,
  and applied date are not copied.
- Delete job deletes the application first, then the job
  (`frontend/app/page.tsx:342`); the undo toast (8-second window,
  `frontend/app/page.tsx:74`) **recreates** job and application from the
  in-memory copies (`frontend/app/page.tsx:351`), so restored rows get new
  ids and lose notes, events, and archive metadata. Delete application and
  its undo behave the same way (`frontend/app/page.tsx:381`). These are
  hard deletes through REST; MCP exposes no delete (see
  [DOMAIN_AND_WORKFLOWS.md](DOMAIN_AND_WORKFLOWS.md) §9).
- Export downloads `{exported_at, companies, jobs, applications}` from
  loaded state as JSON (`frontend/app/page.tsx:436`) — subject to the
  100-row ceiling in §4, and without notes or events.
- Import parses an export file and replays it with sequential
  company/job/application POSTs (`frontend/app/page.tsx:445`), matching
  companies by lower-cased name. It is non-atomic and not idempotent:
  importing the same file twice duplicates every job, and a mid-import
  failure leaves a partial import with only a generic error toast
  (`frontend/app/page.tsx:476`).

### 6.4 Archive UX

`toggleArchive` (`frontend/app/page.tsx:401`) POSTs
`/applications/{id}/archive` or `/unarchive` with an empty JSON body — so the
web UI never sends an `archive_reason` — then reloads. Archive/unarchive
actions appear in the jobs and applications overflow menus
(`frontend/app/page.tsx:820`, `:981`). The pipeline board always excludes
archived applications (`frontend/app/page.tsx:504`); jobs and applications
views have a shared "Show archived" checkbox (`frontend/app/page.tsx:63`,
rendered at lines 786 and 955) that gates `filteredJobs` and
`filteredApplications` (`frontend/app/page.tsx:505`, `:521`). Status:
`VERIFIED IMPLEMENTED`, with the reason field `NOT IMPLEMENTED` in the UI.

## 7. Component map

| Component | File | Responsibility |
|---|---|---|
| `Home` | `frontend/app/page.tsx:33` | Auth gate, shell, all views, all mutation orchestration |
| `RootLayout` | `frontend/app/layout.tsx:11` | Metadata, fonts, theme bootstrap |
| `OAuthConsentPage` | `frontend/app/oauth/consent/page.tsx:6` | Consent request load, scope/redirect/resource display, approve/deny POST, redirect |
| `AddJobDrawer` | `frontend/components/AddJobDrawer.tsx:20` | Create/edit form, validation, paste-URL prefill, tag input, focus trap |
| `AnalyticsView` | `frontend/components/AnalyticsView.tsx:19` | Window toggle, KPI cards, funnel bars, velocity, work-mode/tag, stale list |
| `SettingsView` | `frontend/components/SettingsView.tsx:103` | PAT create/list/revoke, OAuth client list/revoke, MCP config snippets |
| `JobCard` | `frontend/components/JobCard.tsx:16` | Draggable pipeline card, overflow menu, inline next-step editor |
| `KanbanColumn` | `frontend/components/KanbanColumn.tsx:7` | Drop target column with count and add button |
| `KpiStrip` | `frontend/components/KpiStrip.tsx:5` | Client-computed pipeline KPIs (§8) |
| `PipelineToolbar` | `frontend/components/PipelineToolbar.tsx:11` | Debounced search (200 ms, line 20), `/` shortcut (line 24), status/company/work-mode/deadline filters, board/list toggle |
| UI primitives | `frontend/components/ui.tsx:7` | `Icon`/`icons`, `PortalMenu` (line 48), `OverflowMenu` (line 95), `StatusPill`/`StatusPillSelect` (lines 119/123), `EmptyState`, skeletons, `Toasts` (line 175), `ConfirmDialog` (line 189), `DeadlineBadge`, `Spinner` |

`frontend/lib/utils.ts` holds presentation helpers: stage labels and
`NEXT_STAGE` (lines 4–10), date formatting and browser-local `relDays`
(lines 11–27), company initials/hue (lines 28–38), tech-tag extraction from
titles (line 40), salary formatting (line 55), `todayISO` (line 62), and the
legacy extras shape/loaders (lines 73–97). Note that deadline tones in the UI
are computed against the **browser's** local date (`relDays`,
`frontend/lib/utils.ts:17`), not the user's stored timezone that the backend
uses for stats, deadlines, and analytics.

## 8. Analytics and KPI rendering

`AnalyticsView` fetches `GET /analytics/overview?window_days=<30|90|all>&stale_days=14`
whenever the window changes (`frontend/components/AnalyticsView.tsx:30`);
the stale threshold is hard-coded to 14 with no UI control. It renders four
KPI cards (response rate, active funnel, median reply time, stale count,
lines 67–97), funnel bars for applied→accepted from `by_stage` (line 125),
conversion chips from `conversions` (line 142), 8-week velocity bars
(line 154), work-mode rows filtered to non-zero counts plus tag chips that
show counts only — the per-tag response rate returned by the API is not
displayed (lines 169–192) — and the stale list (line 194), whose rows jump
to the applications view pre-filtered by **title text search**
(`frontend/app/page.tsx:1027`), which can match other applications with the
same title. The backend `methodology` string is shown verbatim (line 211).
Loading keeps stale data visible with an "Updating…" indicator (line 112);
an error with no data shows a retry empty state (line 50).

Two rendering discrepancies matter (formulas in
[ANALYTICS_ARCHITECTURE.md](ANALYTICS_ARCHITECTURE.md)):

1. The "Conversion funnel" bars are **current-stage counts** (`by_stage`),
   not reached-stage counts, while the chips beside them are event-backed
   reached-stage conversions. The bars therefore need not decrease
   monotonically and do not depict the conversions.
2. The stale card is labelled "Stale (>14d)" (line 92) but the backend
   includes applications at exactly 14 days (`days >= stale_days`), and the
   empty hint says "nothing ghosted" (line 94) although the backend only
   asserts staleness, not ghosting.

Separately, the pipeline `KpiStrip` computes a **different** response rate
from current stages only: numerator = applications currently in
screening/interview/offer/accepted, denominator = applications not currently
saved (so currently-rejected applications count in the denominator but never
the numerator), over non-archived loaded applications
(`frontend/components/KpiStrip.tsx:5`, fed at `frontend/app/page.tsx:659`).
It also counts due-soon/overdue from browser-local dates. The same user can
therefore see two different "Response rate" values on the pipeline and
analytics views. Status: `PARTIALLY IMPLEMENTED` as a consistent metrics
surface; each computation is individually `VERIFIED IMPLEMENTED` as coded.

## 9. Legacy `localStorage` extras sync

Before Phase 2 persisted `work_mode`/`tags`/`currency`/`description` on jobs
and `follow_up_due_at` on applications, the browser kept per-job extras in
`job_tracker_extras_v1` (`JobExtras`, `frontend/lib/utils.ts:73`). The
current code only **reads** that key: `saveExtras`
(`frontend/lib/utils.ts:78`) has no caller anywhere in `frontend/`, so no new
legacy writes occur. Status for "no stale localStorage writes":
`VERIFIED IMPLEMENTED`.

Sync flow:

1. On boot, extras and the synced flag are loaded
   (`frontend/app/page.tsx:79`). The banner shows only when logged in, not
   yet synced, and extras are non-empty (`frontend/app/page.tsx:162`,
   rendered at line 621).
2. `planLegacyExtrasSync` (`frontend/lib/extrasSync.ts:48`) builds a
   server-wins plan: a legacy value fills only a null/empty server field —
   work mode (line 74), tags (line 76), 3-letter currency (line 78),
   follow-up reminder as `follow_up_due_at` (line 89). Legacy notes become
   application notes, or the job description only when no application exists
   to attach them to (lines 82–95). Jobs not present in the loaded data are
   counted as skipped (line 66).
3. `executeLegacyExtrasSync` (`frontend/lib/extrasSync.ts:121`) runs job
   patches, application patches, then note creation with an exact-text
   duplicate check against existing note bodies (line 132). It throws on the
   first failure, so the caller does not mark synced
   (`frontend/app/page.tsx:194`); already-applied patches stay applied, and
   a retry replans against fresh server state, which makes retries safe
   because server values now win.
4. On success only the synced flag is set; the raw extras backup is
   deliberately kept (`frontend/app/page.tsx:187`).

Gaps: the plan is computed over the first 100 loaded jobs/applications (§4),
and `syncLegacyExtras` ignores `result.skippedJobs` — extras for jobs beyond
the loaded page (or deleted jobs) are silently left unsynced while the flag
is set to synced and the banner never returns. The duplicate-note check reads
at most 100 notes (`frontend/app/page.tsx:176`). The plan/execute logic
itself is covered by `frontend/tests/extrasSync.test.mjs:17`, which asserts
server-wins patching, skipped-job counting, and duplicate-note skipping.
Overall status: `PARTIALLY IMPLEMENTED`.

While sync is outstanding, legacy values also leak into display: work-mode
filtering and the edit form fall back to extras
(`frontend/app/page.tsx:487`, `:249`), and `inferWorkMode` guesses a mode
from the location string (`frontend/lib/utils.ts:81`), as does `JobCard`
(`frontend/components/JobCard.tsx:29`). Displayed work mode can therefore
differ from the persisted value.

## 10. Settings and consent UI

`SettingsView` (`frontend/components/SettingsView.tsx:103`) loads PATs and
OAuth clients with `Promise.allSettled` so one failing list does not blank
the other (line 120). PAT creation sends label plus scopes — read always,
write optional (line 147) — and shows the created token once with copy
support and a warning (line 270); the list entry is stored without the raw
token (line 159). Revoke actions confirm first (lines 167/189), call
`DELETE /auth/tokens/{id}` or `DELETE /oauth/clients/{client_id}`, and mark
the row revoked locally with a client-side timestamp (lines 175/197). Config
snippets for remote (OAuth URL) and local (stdio command with
`<YOUR_JT_PAT>` and absolute-path placeholders) are generated in
`snippets()` (line 51) — placeholders only, no real credential is embedded.
There is no UI for token expiry, timezone, or profile editing, although the
API types carry those fields (`frontend/lib/api.ts:4`, `:20`).

The consent page loads `GET /oauth/authorize-requests/{request_id}` with the
web JWT (`frontend/app/oauth/consent/page.tsx:23`), displays client name,
human-readable scope labels (`SCOPE_LABELS`, `frontend/lib/api.ts:15`),
redirect URI, resource, and expiry (lines 101–143), and POSTs approve/deny,
then navigates to the returned `redirect_url` (line 37). Missing
`request_id`, missing token, expired request, and decision errors each have
dedicated states (lines 74–100). It does not itself perform any PKCE or
token handling; that is backend OAuth machinery outside this document.

## 11. Styling, theme, and responsiveness

All styling is one hand-written stylesheet, `frontend/app/globals.css`
(595 lines); there is no Tailwind or CSS-in-JS dependency
(`frontend/package.json:12`). Design tokens are CSS variables on `:root`
(`frontend/app/globals.css:2`) with a dark palette under
`html[data-theme="dark"]` (line 14) plus targeted dark overrides for stage
pills (line 95), KPI tones (line 167), and other components. Stage colours
are variables (`--saved` … `--accepted`, lines 10–11) reused by dots, pills,
and funnel fills (lines 80–100).

Layout: the shell is a 220 px sidebar grid, 64 px when collapsed
(`frontend/app/globals.css:124`); main content caps at 1720 px (line 149).
Breakpoints: company grid 2/3 columns at 768/1100 px (lines 321–322);
tables swap to card lists at `max-width:767px` (line 479); at the same
breakpoint the sidebar hides, the mobile bar and 4-item bottom nav appear,
the KPI strip becomes 2 columns, and the drawer becomes a bottom sheet
(lines 420–473); sync banner stacks at 640 px (line 497); settings/consent
adjust at 860/560 px (lines 548–595); `prefers-reduced-motion` is honoured
(line 475). Focus visibility is styled globally (line 36).

Accessibility features verified in code: aria labels/current/pressed on nav
and toggles (`frontend/app/page.tsx:590`), dialog roles and focus trap in
the drawer (`frontend/components/AddJobDrawer.tsx:34`), alert roles on
errors and toasts, labelled icon buttons, and `srOnly` filter labels
(`frontend/components/PipelineToolbar.tsx:41`). No automated accessibility
or visual-regression test exists in the repo: status
`UNKNOWN / NEEDS VERIFICATION` for conformance claims.

## 12. Known gaps and risks (frontend slice)

| # | Issue | Evidence | Severity |
|---|---|---|---|
| F1 | Silent 100-row truncation of jobs/applications/companies; board, KPIs, export, and legacy sync operate on a subset with no indicator | `frontend/app/page.tsx:103` | High |
| F2 | Create/edit/duplicate/import/delete-undo are multi-request and non-atomic; partial writes and duplicate-on-retry are possible; undo loses ids/notes/events/archive state | `frontend/app/page.tsx:265`, `:315`, `:342`, `:445` | High |
| F3 | Two different "Response rate" definitions (pipeline KPI vs analytics) and current-stage funnel bars beside event-backed conversion chips | `frontend/components/KpiStrip.tsx:10`; `frontend/components/AnalyticsView.tsx:125` | Medium |
| F4 | Legacy sync marks itself done even when jobs were skipped (including beyond the 100-row page); backup retained but banner never returns | `frontend/app/page.tsx:165`; `frontend/lib/extrasSync.ts:66` | Medium |
| F5 | Browser-local dates drive deadline tones, KPI due counts, and drawer `appliedAt`, while backend metrics use the stored user timezone | `frontend/lib/utils.ts:17`, `:62`; `frontend/components/AddJobDrawer.tsx:166` | Medium |
| F6 | No fetch timeout/abort/retry; `Promise.all` load discards partial success | `frontend/lib/api.ts:40`; `frontend/app/page.tsx:103` | Medium |
| F7 | Companies view unreachable from mobile navigation (hash only) | `frontend/app/page.tsx:31`; `frontend/app/globals.css:420` | Low |
| F8 | Display-only work-mode inference can contradict persisted data | `frontend/lib/utils.ts:81`; `frontend/components/JobCard.tsx:29` | Low |
| F9 | `saveExtras` is dead code; `stats` is fetched but barely used | `frontend/lib/utils.ts:78`; `frontend/app/page.tsx:105` | Low |
| F10 | Only extras-sync has a frontend test; shell, auth expiry, drawer, analytics, settings, consent are untested | `frontend/tests/extrasSync.test.mjs:1`; `frontend/package.json:10` | Medium |

Production behaviour of the deployed frontend (which build is live, whether
`NEXT_PUBLIC_API_URL` is set, real-device rendering) is
`UNKNOWN / NEEDS VERIFICATION` from source alone.
