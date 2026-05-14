# Top Friction Log

Date: 2026-05-14

## 1. Today feels like an alarm panel

Status: fixed further in this pass.

The landing page was surfacing technical ReviewItems, stale sync/import warnings, and large reminder backlogs too prominently. Today now includes Daily Autopilot, shows personal review items by default, limits visible reminders, and parks app maintenance in quiet system details.

## 2. Reminder counts feel punishing

Status: fixed for the main flow, monitor production data.

Today no longer prints the full scheduled/overdue/snoozed counts in its helper text. Reminder Hygiene now archives stale generated reminders, snoozes old reminders, completes reminders linked to resolved ReviewItems, dedupes duplicates, and suppresses technical reminders from Today.

## 3. Review Queue appears like a failure list

Status: fixed for triage.

Today no longer lists critical production/auth/import items as first-page tasks. Review Queue now has Personal Today, Personal This Week, System Maintenance, All Open, and Snoozed/Parked presets. System Maintenance is explicitly described as app upkeep, not personal failure.

## 4. Planner requests require too many manual steps

Status: fixed in this pass.

Creating a ScheduleRequest from the Planner now asks the Planner to place pending requests immediately. If placement cannot run, the request stays parked in Requests with a clear message.

## 5. Overlap errors are technically correct but emotionally useless

Status: improved.

Overlap copy now says what happened in plain language and points the user to Planner recovery actions. Remaining work: add one-click “find another slot” for more action types.

## 6. Old imported calendar blocks can be hard to dismiss

Status: fixed for stale private placeholders.

Status-only skip/cancel/complete works even on old overnight-shaped blocks. Calendar Cleanup now archives stale private/imported Google placeholders locally, hides their Planner blocks, and does not delete anything from Google Calendar.

## 7. Fitness scheduling feels untrustworthy

Status: improved.

Fitness Placement Smoke Check now verifies the production chain from planned workout to ScheduleRequest to Planner TimeBlock. It reports missing requests or missing Planner blocks without creating duplicate production workouts.

## 8. Backend/CORS warnings are too visible

Status: partially fixed from previous pass.

Technical details are hidden behind calmer error copy. Remaining work: push more recurring production configuration warnings into System instead of Today.

## 9. Planner calendar readability

Status: previously improved, monitor.

The current CSS uses stronger category colors and the legend is below the calendar. Remaining work: verify with populated production data after deployment.

## 10. The app still asks the user to manage too much

Status: improved, still the main product direction.

Daily Autopilot, reminder hygiene, system maintenance separation, and fitness placement checks all move toward “set and forget.” Remaining work should keep reducing manual daily management: one clear plan, automatic placement, quiet maintenance, and fewer competing dashboards.
