# Top Friction Log

Date: 2026-05-14

## 1. Today feels like an alarm panel

Status: fixed in this pass.

The landing page was surfacing technical ReviewItems, stale sync/import warnings, and large reminder backlogs too prominently. Today now shows only a small human-facing reminder set and parks review/system noise behind a calmer section.

## 2. Reminder counts feel punishing

Status: partially fixed.

Today no longer prints the full scheduled/overdue/snoozed counts in its helper text. Remaining work: add reminder hygiene tools for old generated reminders.

## 3. Review Queue appears like a failure list

Status: partially fixed.

Today no longer lists critical production/auth/import items as first-page tasks. Remaining work: Review Queue itself should separate “personal triage” from “system maintenance”.

## 4. Planner requests require too many manual steps

Status: fixed in this pass.

Creating a ScheduleRequest from the Planner now asks the Planner to place pending requests immediately. If placement cannot run, the request stays parked in Requests with a clear message.

## 5. Overlap errors are technically correct but emotionally useless

Status: improved.

Overlap copy now says what happened in plain language and points the user to Planner recovery actions. Remaining work: add one-click “find another slot” for more action types.

## 6. Old imported calendar blocks can be hard to dismiss

Status: partially fixed.

Status-only skip/cancel/complete now works even on old overnight-shaped blocks. Remaining work: add a direct cleanup tool for stale private/imported Google events.

## 7. Fitness scheduling feels untrustworthy

Status: deferred.

Backend support for auto-placing workouts exists and tests pass, but production data needs a smoke check that confirms workouts land on the Planner calendar after generation/import.

## 8. Backend/CORS warnings are too visible

Status: partially fixed from previous pass.

Technical details are hidden behind calmer error copy. Remaining work: push more recurring production configuration warnings into System instead of Today.

## 9. Planner calendar readability

Status: previously improved, monitor.

The current CSS uses stronger category colors and the legend is below the calendar. Remaining work: verify with populated production data after deployment.

## 10. The app still asks the user to manage too much

Status: ongoing.

The product direction should keep moving toward “set and forget”: automatic placement, quiet maintenance queues, clear next action, fewer dashboards competing for attention.

