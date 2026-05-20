# QA Regression Report

Date: 2026-05-13

## Scope

This pass covered the recent high-risk areas:

- Planner calendar UI overhaul
- Global Search and Command Palette route integration
- Review Queue triage improvements
- Empty, loading, and error states
- Data table/list usability
- Auth/security and CORS behavior
- PWA/mobile metadata
- Railway production health surface
- Meals, Finance, Housework, Fitness, Reminders, Insights, Assistant, Settings, System, and Calendar route rendering

## Tests Run

Backend:

- `pytest -q`
- Result: `321 passed` on 2026-05-19

Frontend:

- `npm run test:planner`
- `npm run test:routes`
- `npm run test:states`
- `npm run test:data`
- `npm run test:forms`
- `npm run test:smoke`
- `npm run build`

Frontend result:

- All checker scripts passed.
- Production build passed.
- Previous build note resolved in the stabilization follow-up: Vite no longer reports chunks larger than 500 kB after targeted chunk splitting.
- Browser smoke coverage added on 2026-05-19:
  - `npm run test:smoke`
  - Boots a disposable authenticated FastAPI backend with a temp SQLite database and temp storage directory.
  - Builds and serves the React app with Vite preview pointed at that backend.
  - Logs in through the UI and walks every primary route and alias declared in `frontend/src/routes.ts`, plus an intentional 404 route.
  - Fails on uncaught browser console errors, failed network requests, 5xx responses, or a blank/unmounted app shell.
  - Failure screenshots are written to `.dev/smoke-failures/`.
  - Failure mode was verified by temporarily injecting a Planner route console error; the smoke script failed that route and saved a screenshot, then the injected break was removed.

Targeted backend tests after fixes:

- `pytest -q tests/test_railway_deployment.py`
- `pytest -q tests/test_railway_deployment.py tests/test_auth_security.py tests/test_smoke_demo.py`
- Results passed.

## Health Checks

Production health checked:

- `GET /core/health/production`
- Result: OK
- Database: Postgres OK
- Storage: writable
- Auth: enabled/required
- CORS: configured
- Scheduler: enabled
- Finance watcher: disabled in production
- Google redirect URI: matches backend public URL
- Warnings: none

Protected production endpoints checked:

- `GET /core/health`
- `GET /core/smoke`
- Result: `401 Authentication required`, expected without a browser session.

Local isolated QA backend checked with temporary SQLite/storage:

- `GET /auth/status`
- `GET /core/health/mobile-summary`
- `GET /core/health`
- `GET /core/smoke`

Local smoke result:

- Overall warning, expected in local mode because Google/Garmin are not configured and no backup exists in the temporary QA database.
- Database, feature flags, planner week, review queue, reminders, and writable storage checks passed.

## Browser Route Checks

Rendered through local Vite + isolated local backend using headless Chrome:

- `/today`
- `/planner`
- `/weekly-review`
- `/review/queue`
- `/core/review`
- `/insights`
- `/reminders`
- `/assistant`
- `/search`
- `/meals`
- `/meals/grocery`
- `/housework`
- `/finance`
- `/fitness`
- `/settings`
- `/security/settings`
- `/system`
- `/system/backups`
- `/backups`
- `/calendar`
- `/settings/calendar`
- `/no-such-route`

Result:

- Routes rendered without request failures.
- No console errors remained after fixes.
- 404 route rendered the intended Not Found state.
- Disabled modules rendered a clear disabled-module state.
- `/security/settings`, `/core/review`, and `/backups` no longer dead-end.

## Planner Checks

Verified:

- Planner renders FullCalendar.
- Week/day/month/agenda controls are present.
- Calendar-first layout is visible.
- Old inline Energy Profiles and Category Load Limits are not visible by default.
- Requests button opens the Requests drawer.
- Conflicts button opens the Conflicts drawer.
- New button opens the Schedule Request drawer.
- Mobile viewport renders the calendar and does not show old inline admin panels.

## Bugs Fixed

1. Local CORS blocked alternate Vite ports.

   Problem: local frontend on `127.0.0.1:5174` was blocked once auth was configured.

   Fix: allow loopback HTTP origins in local mode only. Production behavior still rejects wildcard/unconfigured origins.

2. Finance dashboard emitted duplicate React key warnings.

   Problem: repeated cell values like `$0.00` were used as React keys.

   Fix: finance summary row cells now use row key + cell index.

3. Planner drawer controls were too hidden when counts were zero.

   Problem: Requests and Conflicts were only visible in the More menu unless there were pending/open counts.

   Fix: added visible Requests and Conflicts toolbar buttons while keeping the More menu.

4. `/security/settings` route was missing.

   Problem: direct navigation to security settings showed 404.

   Fix: added a route that opens Settings with the Security tab selected.

5. Common route aliases were missing.

   Fixes:

   - `/core/review` opens Review Queue.
   - `/backups` opens Backup/Restore.
   - `/settings/security` opens Security Settings.

6. Chrome warned about deprecated PWA metadata.

   Fix: added `mobile-web-app-capable` meta tag while preserving Apple PWA tags.

## Known Remaining Issues

- The Search route intentionally opens a “Search lives in Command Palette” state rather than a standalone full search page. This is acceptable for now, but a real `/search` page would be a separate enhancement.
- Local smoke checks warn when using a temporary QA database with no backup and no external integrations configured. That is expected for isolated QA data.
- Some modules are disabled by default in a fresh temporary database, so browser QA verified the disabled-module states rather than full live module flows for those modules.

## Stabilization Triage

Follow-up triage on 2026-05-13 categorized the remaining report items:

- Critical: none.
- High: none.
- Medium: large frontend bundle warning. Fixed with targeted Vite chunk splitting.
- Medium: lack of automated browser smoke script. Fixed on 2026-05-19 with `npm run test:smoke` and `make smoke`.
- Medium: no seeded browser workflow fixture mode. Deferred because it needs careful demo-data boundaries.
- Low: `/search` is Command Palette-only. Deferred because this is current intended behavior, not a broken route.
- Low: local smoke warnings on temporary QA data. Accepted as expected behavior.
- Low: disabled-module states in fresh QA data. Accepted as expected behavior.

## Recommended Next Fixes

- Add CI wiring for `npm run test:smoke` once CI environment provisioning is available.
- Add a standalone Search page if the Command Palette-only search experience starts feeling too hidden.
- Add a small seeded QA fixture mode for browser workflow checks that need real records without touching personal data.
