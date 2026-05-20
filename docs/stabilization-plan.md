# Stabilization Plan

Date: 2026-05-13

## Summary

The QA regression report did not contain any remaining critical or high-priority runtime failures. The app started, backend tests passed, frontend build passed, production health was clean, protected production endpoints required auth, and the browser route sweep was clean after the previous QA fixes.

This stabilization pass first focused on the production build bundle warning. A follow-up on 2026-05-19 completed the highest-priority deferred QA tooling item: an automated authenticated browser smoke test for route rendering and console/network failures.

## Critical Issues Fixed

None found in `docs/qa-regression-report.md`.

No issues were reported that prevented app startup, broke auth, failed tests/builds, crashed routes, broke Railway production health, or made the Planner unusable.

## High-Priority Issues Fixed

None found in `docs/qa-regression-report.md`.

The previous QA pass had already fixed the high-risk items it found:

- Local CORS on alternate Vite ports.
- Finance duplicate React key warning.
- Planner Requests/Conflicts discoverability.
- Missing `/security/settings` route.
- Common route aliases for `/core/review` and `/backups`.
- Deprecated PWA metadata warning.

## Medium-Priority Issues Fixed

### Frontend Bundle Warning

Issue:

- Vite reported chunks larger than 500 kB during production builds.

Fix:

- Added targeted Rollup manual chunks in `frontend/vite.config.ts`.
- Vendor libraries are split into React, FullCalendar, icons, and generic vendor chunks.
- Large app sections are split into module chunks for Planner, Meals, Finance, Fitness, Housework, Settings, System, and Assistant.

Result:

- `npm run build` now completes without the chunk-size warning.
- Largest emitted chunks are below the 500 kB warning threshold.

### Automated Browser Smoke Script

Issue:

- Route rendering and console-error checks depended on manual or ad hoc browser sweeps.

Fix:

- Added `frontend/scripts/check-browser-smoke.mjs`.
- Added `backend/scripts/run_smoke_backend.py` to boot a disposable authenticated FastAPI backend with a temp SQLite database and temp storage directory.
- Added `npm run test:smoke` and `make smoke`.
- Added the browser smoke step to `scripts/doctor.sh` after the frontend build step, with `SKIP_SMOKE=1` for faster casual doctor runs.
- Updated `scripts/setup-env.sh` to install Playwright Chromium for the smoke harness, with `SKIP_PLAYWRIGHT_INSTALL=1` available when needed.

Result:

- The smoke command builds the frontend against the disposable backend, serves it with Vite preview, logs in through the UI, walks every route and alias declared in `frontend/src/routes.ts`, verifies the app shell is mounted, and fails on console errors, failed network requests, 5xx responses, or blank pages.
- Failures include route-specific reasons and screenshots under `.dev/smoke-failures/`.

## Remaining High-Priority Issues

None known from the QA report.

## Deferred Issues

These are not runtime regressions and should stay separate from stabilization work:

- Add a safe seeded QA fixture mode for browser workflow checks.
- Consider a standalone `/search` page if Command Palette-only search becomes too hidden.

## Recommended Next Pass

Run the new browser smoke tooling regularly:

- `npm run test:smoke`
- `make smoke`
- `SKIP_SMOKE=1 make doctor` when a fast local doctor pass is enough.
- Optionally add demo-marked QA records for workflow-level browser checks.
- Keep this separate from user-facing product behavior.

## Known Risks

- Browser workflow coverage now has route-level automation, but deeper workflow coverage still depends partly on manual or ad hoc headless checks.
- Fresh local QA databases may show expected smoke warnings for missing backups and unconfigured external integrations.
- Some module routes may show disabled-module states until defaults/setup enable them.

## Commands Run

Initial QA report review:

- `sed -n '1,260p' docs/qa-regression-report.md`
- `git status --short && git rev-parse --short HEAD`

Frontend validation:

- `npm run build`

Final validation:

- `pytest -q`
- `npm run test:planner`
- `npm run test:routes`
- `npm run test:states`
- `npm run test:data`
- `npm run test:forms`
- `npm run build`
- `npm run test:smoke`
- Temporary failure-mode check: injected a route console error, confirmed `npm run test:smoke` failed with a route-specific screenshot, then removed the injected break.
- `make doctor`

## Test/Build Status

Current status after browser smoke tooling:

- Backend tests: `321 passed`.
- Frontend checker scripts: passed.
- Frontend build: passed.
- Chunk-size warning: resolved.
- Browser route smoke: passed locally with disposable authenticated backend/frontend.
- Repo-level doctor: completed; browser smoke passed. The existing local dev health portion reported that `localhost:5173` was not running and that port `8000` was occupied by an unrelated local Python listener, which is diagnostic output rather than a smoke harness failure.
