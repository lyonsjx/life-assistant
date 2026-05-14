# Stabilization Report

Date: 2026-05-14

## Environment

- Repo: `life-assistant`
- Branch: `main`
- Focus: high-friction daily UX, Planner action safety, and validation after recent large feature work.

## Commands Run

- `PYTHONPATH=backend backend/.venv/bin/pytest backend/tests/test_tasks.py::test_status_only_skip_allows_old_overnight_block_shape backend/tests/test_tasks.py::test_status_only_skip_allows_existing_overlapping_time_block -q`
- `PYTHONPATH=backend backend/.venv/bin/pytest -q`
- `npm --prefix frontend run build`
- `npm --prefix frontend run test:planner`
- `npm --prefix frontend run test:routes`
- `npm --prefix frontend run test:forms`
- `npm --prefix frontend run test:states`
- `npm --prefix frontend run test:data`
- `backend/.venv/bin/python -m pytest backend/tests/test_dashboard.py backend/tests/test_review_queue.py backend/tests/test_reminders.py backend/tests/test_calendar_integration.py backend/tests/test_fitness.py`
- `npm run build` from `frontend/`

## Status

- Backend tests: passed, `321 passed`.
- Frontend production build: passed.
- Frontend planner/routes/forms/states/data audits: passed.

## Bugs Fixed

- Today Dashboard now filters technical/system/sync/finance/reminder failure noise out of the main landing experience.
- Today Dashboard caps visible reminder nudges to a small human-sized set and stops showing intimidating full backlog counts on the landing page.
- Review items are now parked behind a softer “Parked for later” section instead of listing critical production/system chores as if they are immediate personal tasks.
- Schedule Request creation from the Planner now attempts to place the request immediately, reducing the two-step “create then remember to process” workflow.
- Planner overlap errors now use warmer language and correctly trigger the Planner recovery guidance.
- Status-only updates can now skip/cancel/complete old imported TimeBlocks even if the old block shape has an overnight end time earlier than the start time.
- Added Daily Autopilot to Today so routine work is grouped as handled, queued, needs-you, or quiet system maintenance.
- Added Review Queue presets that separate Personal Today, Personal This Week, System Maintenance, All Open, and Snoozed/Parked.
- Added reminder hygiene tools to archive stale generated reminders, snooze old reminders, complete reminders linked to resolved ReviewItems, and dedupe duplicates.
- Added calendar cleanup for stale/private imported Google busy events; cleanup is local-only and does not delete Google Calendar events.
- Added fitness placement smoke checks for the chain planned workout -> ScheduleRequest -> Planner TimeBlock.
- Added System Maintenance Overview so reminder hygiene, calendar cleanup, fitness placement, and system review items live away from the Today landing page.

## Remaining Issues

- Daily Autopilot is now in place, but production usage should tune the exact phrasing/count thresholds after a few real mornings.
- Review Queue classification is service-layer based to avoid a schema migration; if it grows, persisted `review_domain` fields may be useful.
- Calendar cleanup archives stale private/placeholder imported events by local status; future work could add a review table for ignored events.
- Reminder hygiene is manual/user-triggered for now. A scheduled hygiene run can be added later if it proves safe.
- Fitness placement smoke reports gaps but does not auto-fix production data. Failed chains still need a human confirmation path.

## Recommended Next Steps

1. Deploy and run System -> Maintenance Overview actions once against production data.
2. Run Fitness Placement Check after generating next week’s plan and confirm gym workouts appear on Planner.
3. Run Calendar Cleanup to remove stale Private Event leftovers, then pull Google events again.
4. Run Reminder Hygiene and verify Today shows only a small personal set of reminders.
5. Watch Daily Autopilot for one week and tune which module messages are too noisy or too vague.
