# Stabilization Plan

Date: 2026-05-13

## Summary

The QA regression report did not contain any remaining critical or high-priority runtime failures. The app started, backend tests passed, frontend build passed, production health was clean, protected production endpoints required auth, and the browser route sweep was clean after the previous QA fixes.

This stabilization pass therefore focused on the highest-priority remaining non-runtime issue: the production build bundle warning.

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

## Remaining High-Priority Issues

None known from the QA report.

## Deferred Issues

These are not runtime regressions and should stay separate from stabilization work:

- Add an automated browser smoke script for route rendering and console-error checks.
- Add a safe seeded QA fixture mode for browser workflow checks.
- Consider a standalone `/search` page if Command Palette-only search becomes too hidden.

## Recommended Next Pass

Run a focused QA tooling pass:

- Create a repeatable browser smoke command that can run against a local disposable backend/frontend.
- Optionally add demo-marked QA records for workflow-level browser checks.
- Keep this separate from user-facing product behavior.

## Known Risks

- Browser workflow coverage still depends partly on manual or ad hoc headless checks.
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

## Test/Build Status

Current status after bundle fix:

- Backend tests: `258 passed`.
- Frontend checker scripts: passed.
- Frontend build: passed.
- Chunk-size warning: resolved.
