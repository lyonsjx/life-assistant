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

## Status

- Backend tests: passed, `313 passed`.
- Frontend production build: passed.
- Frontend planner/routes/forms/states/data audits: passed.

## Bugs Fixed

- Today Dashboard now filters technical/system/sync/finance/reminder failure noise out of the main landing experience.
- Today Dashboard caps visible reminder nudges to a small human-sized set and stops showing intimidating full backlog counts on the landing page.
- Review items are now parked behind a softer “Parked for later” section instead of listing critical production/system chores as if they are immediate personal tasks.
- Schedule Request creation from the Planner now attempts to place the request immediately, reducing the two-step “create then remember to process” workflow.
- Planner overlap errors now use warmer language and correctly trigger the Planner recovery guidance.
- Status-only updates can now skip/cancel/complete old imported TimeBlocks even if the old block shape has an overnight end time earlier than the start time.

## Remaining Issues

- Today still needs a deeper product pass to turn module summaries into clearer “what happens automatically next” guidance.
- Review Queue still needs stronger separation between personal review work and technical/admin maintenance.
- Planner still needs an explicit stale imported Google event cleanup affordance for “Private Event” leftovers.
- Reminder creation rules need a cleanup pass so seeded/system reminders do not create intimidating backlog counts.
- Fitness scheduling should be monitored in production data to confirm workout requests are being auto-placed as intended.

## Recommended Next Steps

1. Add a “Daily autopilot” summary explaining what the app already handled automatically today.
2. Add a Review Queue filter preset for “Personal today” versus “System maintenance”.
3. Add a Calendar cleanup action for old hidden/private imported events.
4. Add reminder hygiene tools: bulk snooze old reminders, archive generated stale reminders, and suppress technical reminder rules from Today.
5. Add a production smoke check for fitness workout placement: planned workout exists, ScheduleRequest exists, TimeBlock exists.

