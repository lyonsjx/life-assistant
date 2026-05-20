# Life Assistant Usability Sweep

Date: 2026-05-13

Scope: app-wide route, tab, drawer, modal, list, form, notice, and action review. This is a granular working audit focused on confusing behavior, noisy UI, dead-end actions, overly technical language, and places where the user has to guess what the app is doing.

## Validation Notes

Latest continuation validation:
- Backend: `.venv/bin/pytest` from `backend/` passed 285 tests.
- Frontend: `npm run build` passed.
- Frontend checks passed:
  - `npm run test:forms`
  - `npm run test:routes`
  - `npm run test:states`
  - `npm run test:data`
  - `npm run test:planner`
- Static dead-action scan found no remaining native browser prompts, empty click handlers, `href="#"` links, or placeholder TODO/FIXME markers in frontend TSX files.
- A true live browser visual pass was not possible in this session because the required in-app browser control tool was not exposed. Code-level route/state/planner checks and static UI inspection were used instead.

May 14 continuation validation:
- Backend: `.venv/bin/pytest -q` from `backend/` passed 288 tests.
- Frontend checks passed:
  - `npm run test:planner`
  - `npm run test:routes`
  - `npm run test:states`
  - `npm run test:data`
  - `npm run test:forms`
  - `npm run build`

## Changes Applied In This Pass

- Added shared frontend error translation in `frontend/src/errorHandling.ts`.
- Replaced most raw frontend `caught.message` surfaces with friendlier messages.
- Converted common overlap errors into actionable language:
  - Before: `Request failed, Time block overlaps with X`
  - After: `That time is already taken by X. Choose another slot, shorten this block, or move the existing block first.`
- Quieted the sticky backend/offline banner:
  - The banner now shows a short status message.
  - Technical frontend/API URL details are hidden behind a Details button.
  - Last-known counts are no longer shouted at the top of the page by default.
- Moved the backend/offline warning out of the top-of-page sticky position into a compact floating status card.
- Moved Today-page action errors out of the top-of-page red alert position.
  - Today now shows a compact, dismissible amber action notice after the primary landing controls.
- Renamed broad error-card titles from `Request failed` / `X request failed` to calmer `X needs attention` language.
- Planner errors now show as guidance with Refresh Calendar and Dismiss actions instead of a generic red request failure.
- Replaced the Command Palette's native browser prompts for common parameterized commands with an in-app parameter panel.
- Replaced remaining native browser `window.confirm` / `window.prompt` flows in frontend source with app-native confirmation and reason dialogs.
- Consolidated the Today page's separate setup/insight warning panels into one calmer `Today Brief` section.
- Added an `Open Planner` recovery action when a scheduling operation fails because another block already occupies the time.
- Added Planner-local recovery for calendar drag/resize overlap failures:
  - failed moves are reverted,
  - the error offers `Request a different slot`,
  - the error can open the conflicts drawer,
  - successful calendar actions now show completion feedback.
- Replaced the placeholder `/search` route with a usable global search page backed by the existing local search API.
- Turned the top header metric tiles into clickable navigation targets with short helper labels.
- Added transient success feedback for common Today, Weekly Review, Planner, Google Calendar, task, habit, review, and time-block actions.
- Added Review Queue completion feedback after resolve, dismiss, snooze, pin, and create-action/request operations.
- Added Finance completion feedback for accounts, categories, transactions, budgets, bills, debts, goals, uploads, account mapping, import rules, import-row review, statement review, cleanup, and scanner actions.
- Added visible labels and helper text to the high-use Finance account and transaction forms, including currency/account-mapping guidance.
- Added Fitness/Garmin completion feedback for plan generation, metric recalculation, workout scheduling, complete/skip actions, manual logs, Garmin connect/sync/disconnect, and saved-login clearing.
- Extended Housework completion feedback to dashboard chunks, quick jobs, cleaning job approval/complete/skip/split, schedule chunks, and photo-assessment review actions.
- Tightened a brittle reminder regression test so it verifies the TimeBlock generated from the ScheduleRequest instead of whichever seeded block sorts first.
- Tightened Planner calendar visibility for real early blocks:
  - the calendar now opens earlier only when actual non-carryover sleep/calendar blocks require it,
  - default grid rows are one hour to reduce visual noise,
  - dragging still snaps to 15-minute increments.
- Tightened overnight Google carryover rendering so only midnight continuation segments become compact carryover items; normal 1-5 AM calendar events still render in the time grid.
- Mapped `rest`, `routine`, `planning`, and `training` categories to the expected Planner colors so sleep/routines/training no longer look like generic blocks.
- Reconciled legacy default Sleep/AM routine blocks even when older records are missing `schedule_template` source metadata.
- Cancelled all Planner segments for filtered or cancelled Google Calendar events, including overnight events split across midnight.
- Restored previously filtered Planner blocks when a Google Calendar import filter is disabled again.
- Corrected Calendar Settings copy so it no longer claims filters only affect future pulls.
- Added clearer overlap details from backend scheduling endpoints, including the conflicting block's time window.
- Reduced false backend-unavailable noise:
  - floating backend status now waits for repeated failed health/API reachability signals before showing,
  - long-running request timeouts no longer get classified as backend outages,
  - technical CORS/API URL details are hidden behind an explicit details toggle in page-level notices.
- Improved recipe import timeout guidance so slow import requests tell the user to refresh the import run/status instead of implying the whole backend is down.
- Reduced Today-page clutter by consolidating due/overdue/snoozed reminder cards into one Reminders section.
- Renamed Today's always-visible `System Check` to `System Signals` and collapsed it by default unless there are failed imports/syncs or open critical system alerts.

## Mobile Audit 2026-05

Audit setup:
- Viewport: 375 × 800, mobile Chromium.
- Environment: disposable smoke backend plus local Vite frontend.
- Demo data: seeded through the guarded demo-data endpoint.
- Flows walked: Today load, Today section expansion, Planner Day/Agenda views, Planner drag attempt, Schedule Request drawer, Finance Imports, Meals Grocery List, Fitness dashboard, and Settings → Security.

Findings:
- Today loaded without horizontal overflow, but several primary actions were still 40px tall on mobile.
- Planner Day/Agenda loaded and a visible TimeBlock drag completed or reverted without crashing. The toolbar icon buttons were only 40px wide, and agenda day headers could drift a few pixels past the visual viewport.
- The Schedule Request drawer was usable, but Save/Cancel lived at the bottom of a long form and could be hidden by scrolling or the mobile keyboard.
- Finance Imports rendered the full upload/review/settings flow, but the import-rule amount fields were cramped side-by-side on mobile and contributed to horizontal scroll pressure.
- Meals Grocery List was usable and did not overflow, but its action buttons inherited the same 40px mobile touch-target issue.
- Fitness dashboard rendered cleanly, but the seeded demo state had no planned workout, so the "start workout" path could not be exercised in this pass.
- Security settings rendered cleanly, with the same 40px action-button issue before the fix.
- Finance import row review could not be exercised because the demo seed does not create rows needing review. The route and collapsed row-review surfaces still rendered without crashing.

Fixed in this phase:
- Added mobile touch-target guardrails so buttons, summary rows, selects, textareas, and non-checkbox inputs are at least 44px high; icon buttons also get a 44px minimum width.
- Anchored the mobile bottom nav and command button to the visual mobile viewport so fixed controls do not create horizontal scroll.
- Changed Finance budget/import-rule paired numeric fields to stack on phone-sized screens.
- Wrapped FullCalendar list/agenda day headers on mobile so date text stays inside the viewport.
- Made the Planner Schedule Request drawer footer sticky so Create Request and Cancel stay reachable while editing the form.

Remaining mobile follow-ups:
- Add seeded finance import review rows so the mobile row-review drawer can be tested end-to-end.
- Add a seeded planned workout so the mobile "start workout" path can be verified instead of only the dashboard.
- Planner mobile toolbar is functional, but it is still visually dense; a later pass should move secondary actions behind the existing more menu.

## Cross-App Findings

### Critical UX Problems

- Top-level alerts can dominate the first viewport.
  - A backend status warning, app action error, setup warning, insight warning, and module-specific warning can stack before the user reaches useful content.
  - Fixed partially in this pass by quieting backend status, moving it to a floating status card, and moving Today action errors.
  - Remaining work: create a single notification center / status tray for non-urgent system messages.

- Scheduling constraints feel like app failures.
  - Many buttons can fail because a time block overlaps another block.
  - Fixed partially in this pass with shared friendly overlap wording.
  - Remaining work: show conflict-aware choices at the point of action: `Pick another time`, `Open Planner`, `Move existing block`.

- The app often does not distinguish user-action errors from system errors.
  - Example: validation, expected conflicts, auth timeout, backend crash, CORS, and unsupported site import all used similar red cards.
  - Fixed partially with friendlier messages and less alarming titles.
  - Remaining work: introduce separate notice variants: info, warning, constraint, error, system outage.

- Successful actions can feel silent.
  - Fixed partially in this pass for the main shell, Today actions, Planner actions, Google Calendar actions, Weekly Review actions, and Review Queue triage actions.
  - Remaining work: roll the same shared success/status pattern through Meals, Finance, Housework, Fitness, Settings, and System module-specific actions.

### High Priority UX Problems

- Native browser prompts/confirmations were removed from frontend source.
  - Calendar, Planner, Meals, Fitness/Garmin, System, Review Queue, and Command Palette now use app-native dialogs.
  - Remaining work: add stronger object-specific summaries to some confirmation dialogs, especially restore and recipe archive.

- Several section tabs are too broad and too flat.
  - Meals has 8 tabs; Fitness has 9; Settings has 20; Housework has 7; Finance has 8.
  - The user has to know the app architecture to pick the right tab.
  - Add short tab descriptions, group advanced tabs, and place primary next actions at the top of each section.

- `Search` as a route was a placeholder.
  - Fixed in this pass with a standalone search page that groups results by module and links into matching records.

- Long-running imports and syncs still need better progress history.
  - Recipe site imports improved previously, but there are still flows where the user sees a spinner without knowing whether work is queued, blocked, or done.
  - The site import flow should show run ID, current step, elapsed time, and a safe `Refresh run status` action.

### Medium Priority UX Problems

- Several dashboard cards use counts without enough context.
  - Example: Tasks/Open/Inbox/Habits header cards are useful only if the user already knows what each means.
  - Add click behavior and short subtitles.

- Too many buttons use generic labels like `Run`, `Open`, `Seed Defaults`, `Sync`, `Approve`, `Reject`, `Import`.
  - The labels are technically accurate but require module knowledge.
  - Prefer object-specific labels: `Import selected recipes`, `Approve selected rows`, `Run Garmin sync`, `Open import run`.

- Empty states are mostly present, but some are passive.
  - Good empty states should answer: what is missing, why it matters, and what to do next.
  - Several list panels still say only `No X yet`.

- Settings is comprehensive but reads like an index, not a setup control room.
  - Good for coverage, poor for daily use.
  - Needs grouped left navigation, a `Needs attention` group, and clearer `safe/dangerous` separation.

- Mobile views are usable but still dense in list-heavy sections.
  - Finance import review rows, recipe import candidates, settings tabs, and calendar settings need stronger mobile-friendly cards.

## Page And Surface Inventory

### Today Dashboard

Reviewed surfaces:
- top app status banner
- page header metrics
- quick capture
- assistant/command panel
- setup progress
- Today Insights
- Daily Check-In
- Today Schedule
- Top Priorities
- Needs Review
- Due Now
- Overdue Reminders
- Snoozed
- Habits summary
- System Check
- End-of-Day Closeout

Findings:
- The first viewport can feel like system diagnostics instead of a personal landing page.
- Multiple alert surfaces can stack: backend banner, global action error, setup warning, insights, review warnings.
- Fixed partially by replacing separate setup and insights panels with a single `Today Brief`.
- Schedule/action errors were too red and too generic.
- Quick capture is useful, but `Capture type` could use visible helper text for `Schedule request` vs `Action`.
- Added visible Quick Capture labels and helper text explaining that schedule requests wait for Planner while actions go to the task list.
- Header metric cards are now clickable and include short helper labels.
- Common actions now show short success feedback instead of only mutating the list silently.

Recommended next fixes:
- Expand `Today Brief` into the eventual compact status strip with optional details.
- Add clearer next/current block hero card.
- Add one action menu for `Sync`, `Run Insights`, `Process Requests` instead of many scattered alerts.

### Planner

Reviewed surfaces:
- FullCalendar week/day/month/agenda
- toolbar
- Requests drawer
- Conflicts drawer
- Planner Settings drawer
- Schedule Request drawer
- Time Block detail drawer
- Time Block edit drawer
- legend
- drag/drop and resize

Findings:
- Calendar readability has improved, but dense imported calendar blocks can still overwhelm the grid.
- Overlap failures now have friendlier language.
- Legend location was previously intrusive; keep it out of the calendar body.
- Drag/drop constraints need in-context recovery choices, not only an error.
- Fixed partially in this pass: overlap failures from drag/resize now offer a schedule-request recovery and conflict drawer shortcut.
- Settings drawer exposes advanced scheduling concepts but does not explain when to use Energy Profiles vs Load Limits.

Recommended next fixes:
- Add conflict-aware reschedule suggestions when an overlap happens.
- Add calendar density controls near the calendar, not buried in settings.
- Add calendar source filters directly to Planner.
- Add clearer all-day/overnight treatment and continuation labels.

### Review Queue

Reviewed surfaces:
- summary cards
- filters
- grouping
- bulk actions
- snooze
- pin/unpin
- action creation

Findings:
- Powerful, but still intimidating because every item gets equal visual weight inside groups.
- Native prompt for dismiss/resolve reason is jarring.
- Fixed in this pass: dismiss/resolve/bulk reasons now use the shared app-native prompt dialog.
- Triage actions now show a short success message after completion.
- Bulk actions are useful, but need a confirmation summary for destructive/large dismisses.

Recommended next fixes:
- Replace prompt reason with a small reason popover/modal.
- Add `Handle this first` guided triage mode.
- Collapse low-priority groups by default when critical/important items exist.

### Insights

Reviewed surfaces:
- active insights
- high priority
- missing data
- trends
- runs
- rules

Findings:
- Deterministic insights are explainable, but the page still feels like a rules dashboard.
- `Run Today`, `Run Weekly`, and `Run All` need clearer descriptions.
- Rule toggles are useful but should be considered advanced.

Recommended next fixes:
- Split into `What needs attention`, `Wins`, `Trends`, and `Rules`.
- Move rule controls behind `Advanced`.
- Add one-line explanation on every insight card: `Why this appeared`.

### Reminders

Reviewed surfaces:
- today/upcoming/overdue lists
- rules
- settings
- trigger job button
- snooze/dismiss/complete

Findings:

### Fitness / Garmin Follow-Up

Reviewed surfaces:
- Fitness dashboard cards
- Running and lifting schedule request actions
- Garmin connection controls
- Garmin sync history
- imported Garmin activity list

Findings:
- Optional Garmin endpoint failures were surfacing as a red page-level Fitness error even when the core Fitness data loaded.
- Changed partial Garmin load failures into a compact amber warning with dismiss support.
- Renamed workout list `Schedule` buttons to `Request Planner Time` so the action is clearer: Fitness creates a ScheduleRequest, then Planner places it when `Process Pending` runs.
- Tightened success copy for run/lift scheduling so it explicitly points the user to Planner and `Process Pending`.
- Renamed `Save & Connect` to `Save Garmin Login` to make it clearer why the Garmin email/password fields can stay blank after a saved login.

Recommended next fixes:
- Add a small Garmin connection explainer that distinguishes `Save Garmin Login`, `Sync Garmin`, `Disconnect`, and `Clear Saved Login`.
- Add a `last imported day` tooltip on steps/VO2 cards so stale Garmin data is obvious without feeling like an error.

### Calendar Settings Follow-Up

Reviewed surfaces:
- Google connect/reconnect controls
- Planner-to-Google sync
- Google-to-Planner pull
- read-only busy cache refresh
- import filters
- saved Google error display

Findings:
- Calendar actions changed data but often relied on result panels or reloads instead of a short success confirmation.
- Added action feedback for disconnect, sync, busy-cache refresh, event pull, single-event import, app-calendar repair, and import-filter changes.
- Reframed persisted Google error details as historical diagnostics instead of a red current-crisis panel.

Recommended next fixes:
- Add an explicit `already imported blocks affected by filters` maintenance action so calendar filter changes can clean up old noisy imports without requiring manual Planner deletion.
- Show calendar source names directly on Planner block detail cards for imported Google events.

### Recipe Import Follow-Up

Reviewed surfaces:
- single URL import progress
- site discovery progress
- max-pages/auto-count helper text
- bulk preview step labels

Findings:
- Site discovery progress said `Load candidates and previews` before previews were actually parsed, which made the workflow feel like it had skipped or failed a hidden step.
- Changed the discovery step to `Load candidate list` and clarified that preview parsing is the next step.
- Reworded the auto-count helper so it no longer tells the user to guess 50 or 100 pages when auto-count is enabled.
- Replaced generic Meals list actions like `Open` / `Plan` with object-specific labels such as `Open recipe`, `Open meal plan`, `Open import review`, and `Open site run`.

Recommended next fixes:
- Add a `Refresh import run` button directly inside the progress panel for timed-out discovery/previews.
- Split Recipe Imports into a guided source/discover/preview/import stepper once the current mechanics settle.
- Core actions are clear.
- Rules/settings are dense and not always connected to what the user sees today.
- `Trigger due reminders` sounds operational rather than user-facing.

Recommended next fixes:
- Rename `Trigger due reminders` to `Check for due reminders`.
- Put rules behind an Advanced section.
- Add quick snooze chips directly on overdue cards.

### Assistant And Command Palette

Reviewed surfaces:
- Assistant conversations
- proposal cards
- suggested prompts
- command search
- global search results
- parameter prompts

Findings:
- Assistant page is understandable.
- Proposal approval guardrails are good.
- Command Palette now uses an in-app parameter panel for its common parameterized commands.
- The `/search` route now renders a real search page; Command Palette remains available for command-driven search.

Recommended next fixes:
- Continue replacing remaining native prompts/confirmations with app-native dialogs.
- Keep improving `/search` result ranking and source-specific previews.
- Add command success/failure toasts.

### Meals

Reviewed surfaces:
- dashboard
- recipes
- recipe detail
- meal plan
- grocery list
- pantry
- shopping
- recipe imports
- bulk recipe preview
- import review
- meal prep

Findings:
- Recipe import progress is much better than before, but still has too many panels competing for attention.
- Single URL import and site import live on the same tab but behave very differently.
- Import failures are understandable, but the page needs a `What should I try next?` section.
- Recipe forms are large and can feel like editing a database record.
- Grocery list is one of the clearer mobile-friendly flows.

Recommended next fixes:
- Split Recipe Imports into a guided flow: `1. Source`, `2. Discover`, `3. Preview`, `4. Import`.
- Add `Try these recipe catalogues` helper links/settings.
- Add clearer distinction between candidate recipes, saved recipes, and planned meals.

### Finance

Reviewed surfaces:
- overview
- accounts
- transactions
- budgets
- bills
- debts
- goals
- imports
- upload file
- import run detail
- account mapping
- raw row review
- statement review
- import rules

Findings:
- Finance imports are functionally rich but visually the densest area of the app.
- Account and transaction forms are clearer now, but the remaining budget/bill/debt/goal forms still need the same full label/helper sweep.
- Account-aware upload is good, but the next step after upload is not always obvious.
- Fixed partially in this pass: upload success now says which run was created and reminds the user to review the import before approving rows.
- Raw parsed rows use aria labels but still look like a spreadsheet with controls.
- `Open Finance Inbox` should stay hidden/disabled in production.

Recommended next fixes:
- Turn import run detail into a stepper: `Uploaded`, `Account mapped`, `Rows parsed`, `Review`, `Imported`.
- Add clearer row-level bulk approve/exclude guidance.
- Keep raw parser controls behind `Advanced review`.

### Housework

Reviewed surfaces:
- dashboard
- rooms/zones
- photos
- jobs
- schedule
- supplies
- review

Findings:
- Housework dashboard has useful panels, but the flow from room -> job -> chunks -> schedule is not obvious.
- Photo upload privacy warning exists, but should be closer to the file picker if not already visible on mobile.
- `Split`, `Approve`, `Complete`, `Skip` are clear but need status feedback after action.

Recommended next fixes:
- Add a simple `How housework flows` explanation in the empty state.
- Add success notices for job split/schedule request creation.
- Fixed in this pass for the common Housework actions; remaining work is mostly explanatory flow, not silent-button feedback.
- Add room-level quick actions.

### Fitness And Garmin

Reviewed surfaces:
- dashboard
- running
- lifting
- templates
- activity logs
- plans
- progress
- Garmin
- review

Findings:
- Garmin summary is useful but can become metrics-heavy quickly.
- Sync button is now simpler, but failures still need better next steps.
- Fixed partially in this pass: Garmin connect/sync/disconnect and fitness scheduling/logging actions now show explicit completion feedback.
- Fitness tabs mix planning, logging, templates, Garmin, and review in one flat row.

Recommended next fixes:
- Group tabs into `Plan`, `Log`, `Progress`, `Garmin`, `Review`.
- Add `Last sync`, `What changed`, and `What needs review` after Garmin sync.
- Add direct `Schedule this workout` feedback when a schedule request is created.

### Calendar Settings

Reviewed surfaces:
- connect/reconnect
- sync
- pull external Google events
- import filters
- sync log
- imported busy events

Findings:
- The page contains the right controls, but too much operational detail appears at once.
- Google event pull results are much clearer than before.
- Import filters are powerful but need examples and preview.

Recommended next fixes:
- Add a top `Calendar connection health` card with one primary action.
- Move logs and raw errors into Advanced.
- Add `Preview matching events` for filters before applying.

### Settings And Onboarding

Reviewed surfaces:
- dashboard
- onboarding
- profile
- modules
- anchors
- planner
- energy
- load
- calendar
- finance
- meals
- housework
- fitness
- reminders
- assistant
- security
- backups
- privacy
- system
- flags

Findings:
- Coverage is excellent; navigation clarity is not.
- 20 tabs is too many for a single horizontal tab row.
- Several tabs are landing cards that link elsewhere; users may wonder whether they changed anything.
- Security/backups/privacy need stronger visual separation from ordinary preferences.

Recommended next fixes:
- Convert Settings to grouped sidebar navigation.
- Add `Needs attention`, `Daily use`, `Modules`, `System`, and `Advanced`.
- Add disabled/coming-soon states to landing-only tabs.

### System, Backups, Restore, Smoke Tests

Reviewed surfaces:
- health
- production deployment
- smoke tests
- demo data
- review items
- logs
- backups
- exports
- restore
- migrations
- calendar/reminder admin
- feature flags

Findings:
- System is necessarily dense, but it currently mixes daily safety checks with developer controls.
- Restore flow is confirmation-gated, which is good.
- Demo data controls are guarded, but should remain advanced-only.
- Some copy is long and operational.

Recommended next fixes:
- Split System into `Health`, `Data Safety`, `Integrations`, `Developer`.
- Keep restore, demo data, migration, and feature flags behind Advanced.
- Add one `Run smoke test` primary action at top with a concise result card.

### Auth And Security

Reviewed surfaces:
- login
- first setup
- lock
- sessions
- local network settings
- allowed origins

Findings:
- Login is straightforward.
- Local network and CORS concepts are necessary but technical.
- Security settings should use safer dialogs instead of native confirms for major changes.

Recommended next fixes:
- Add friendlier `Phone access setup` checklist.
- Hide raw CORS/origin concepts behind advanced details after setup.

## App-Wide Follow-Up Backlog

1. Promote the new local success/error notice pattern into a shared `Notice` component with variants:
   - `info`
   - `success`
   - `warning`
   - `constraint`
   - `system-error`
2. Add a global status tray so Today does not become a stack of banners.
3. Add a command/action result toast system for module-level actions that do not live in the main shell.
4. Add richer contextual recovery actions for scheduling overlaps.
5. Group large tab sets into sidebar or segmented sections.
6. Move logs/raw JSON/parser details behind Advanced panels.
7. Add page-specific `What do I do next?` empty states.

## Validation Notes

- Frontend production build passed after the shared error-message changes.
- Frontend production build passed after the success-feedback changes.
- Backend test behavior was tightened; backend business logic was not changed in this pass.
- No API contracts were changed.
- Frontend route/state/planner/form/data checks passed.
- Full backend test suite passed: 285 tests.

## Follow-Up Sweep Notes - Calendar, Reminders, Recipe Imports

Changes applied:
- Calendar Settings now distinguishes the two main directions: pulling Google events into Planner versus pushing Planner blocks to Google.
- Calendar Settings has an action guide explaining filters and clarifying that reconnecting should not be part of normal sync/import use.
- Google Calendar raw error payloads are summarized first, with technical details moved behind an expandable section.
- Reminder actions now show success feedback for checking due reminders, completing, dismissing, snoozing, rule changes, and setting changes.
- The reminder maintenance action was renamed from `Trigger Due` to `Check due reminders`.
- Reminder settings now explain that in-app reminders do not send push, email, or SMS.
- Recipe import progress now includes contextual next-step guidance for running, successful, blocked/restricted, missing-metadata, timeout, and backend-reachability states.

Remaining friction:
- Calendar filtering is much clearer, but existing imported blocks still need a user-facing cleanup flow for stale external Google events.
- Recipe imports still depend on public structured metadata; the UI now explains that limitation, but finding high-quality accessible catalogues remains a content/source problem.
- Reminders would benefit from quick snooze chips beyond the default 60-minute action.

## Follow-Up Sweep Notes - Fitness, Housework, Finance Forms

Changes applied:
- Fitness planning and logging forms now use visible labels and helper text for run title/date/distance/type/intensity, lift title/date/focus/template, run logs, and lift set logs.
- Housework room and zone creation now explains room type, priority, zones, and optional room notes.
- Housework photo review and manual job fields now use clearer labels for zones, job type, and manual review summaries.
- Finance budget, bill, debt, and savings goal forms now label every major numeric field instead of relying on positional inputs.

Remaining friction:
- Some older low-traffic settings and import-rule forms still use compact inline inputs.
- Finance would benefit from a dedicated edit drawer for bills/debts/goals instead of dense side-by-side CRUD panels.
- Fitness could use a clearer distinction between planned workouts and completed logs in the tab labels.

## Follow-Up Sweep Notes - Settings Navigation

Changes applied:
- Settings navigation is now grouped into Setup, Planning, Life modules, and Safety/System instead of one long undifferentiated tab row.
- Schedule Anchor creation now has visible labels and helper text for title, type, day, and start/end time.

Remaining friction:
- Settings still contains several landing-only pages that should eventually become real focused settings pages or route directly to their owning modules.
- Security and local-network setup are clearer than before, but still need a checklist-style phone-access flow.

## Follow-Up Sweep Notes - System Wording

Changes applied:
- System Calendar Sync action now says `Sync Planner to Google`, matching Calendar Settings.
- System Reminder Scheduler action now says `Check due reminders`, matching Reminders.
- Raw Google Calendar error payloads in System are summarized first, with technical details tucked behind an expandable panel.

Remaining friction:
- System still needs a larger information architecture pass to separate daily health checks from advanced/developer tooling.

## Follow-Up Sweep Notes - Cross-Page Vocabulary

Changes applied:
- Replaced remaining `Sync Now`, `Import Busy Events`, and `Trigger Due` wording in user-facing Calendar/System/Weekly Review surfaces with the clearer action names used elsewhere.

Remaining friction:
- Some backend/API fallback errors still contain generic `Request failed` text, but most frontend surfaces now translate common failures into friendlier messages.

## Follow-Up Sweep Notes - Remaining Form Labels

Changes applied:
- Housework supply category and room controls now have visible labels and helper text instead of aria-only labels.
- Automated no-op/dead-button and vocabulary search did not find obvious inert controls in the main frontend source.

## Follow-Up Sweep Notes - Assistant Console

Changes applied:
- Assistant conversation deletion now asks for confirmation and explains that only conversation history is removed.
- Assistant proposals now explicitly say that nothing changes until approval.
- Approving or rejecting a proposal now shows a clear success notice.
- Assistant message/proposal failures now use more specific recovery text instead of generic failure wording.

Remaining friction:
- Assistant proposal action JSON is still technical on desktop, though it remains hidden behind a disclosure on mobile.
- The assistant would benefit from source links on every summary item in a later pass.

## Follow-Up Sweep Notes - Today Feedback Tone

Changes applied:
- Today action notices now distinguish time conflicts, backend connection problems, and ordinary failed actions.
- Time conflict notices now explain the recovery path: open Planner, move an existing block, or create a flexible Schedule Request.
- Backend connection notices now use a quieter neutral style and explain that the app shell loaded but the API request did not complete.
- Quick Capture now has a visible heading and helper text instead of appearing as an unlabeled top-of-page input.
- Daily Check-In now explains that mood, energy, and sleep scores are planning context rather than judgment.

Remaining friction:
- Today still contains a lot of sections. A later layout pass should prioritize a true landing hierarchy with collapsible system/module sections.

## Follow-Up Sweep Notes - Review Queue Guards

Changes applied:
- Bulk resolving or dismissing selected critical/important ReviewItems now requires an explicit confirmation.
- The confirmation explains whether source records are changed and clarifies that dismissing does not fix the source issue.

Remaining friction:
- Individual item actions are clearer than before, but the Review Queue still needs source-specific recommended actions for common issue types.

## Follow-Up Sweep Notes - Meal Scheduling Feedback

Changes applied:
- Shopping and meal prep schedule-request buttons now show a success message explaining that a Schedule Request was created.
- The success message tells the user to open Planner and run Process Pending when they want the request placed.
- Meal plan, shopping trip, and meal prep forms now use visible labels and helper text instead of placeholder-only notes/date/time fields.

Remaining friction:
- Meal scheduling still depends on the Planner queue, so future UI should link directly to the relevant pending request after creation.

## Follow-Up Sweep Notes - Finance Mapping Clarity

Changes applied:
- Unmapped finance import rows now label the account mapping control as `Final account`.
- Helper text clarifies that the chosen account is used before importing rows from that file.

Remaining friction:
- Finance import review rows are still dense inline editors; a drawer-based row editor would be clearer for larger statements.

## Follow-Up Sweep Notes - Upload Error Consistency

Changes applied:
- Housework photo uploads and finance file uploads now use the shared API error parser.
- Upload failures now get the same session/backend/validation handling as the rest of the app instead of falling back to raw request text.

Remaining friction:
- File upload screens could still benefit from per-file progress if uploads become large.

## Follow-Up Sweep Notes - System Action Feedback

Changes applied:
- System maintenance actions now show quiet success feedback after they complete, including backups, exports, restore validation, pre-migration backups, smoke checks, demo data tools, calendar sync, reminder checks, feature flag changes, and ReviewItem actions.
- Restore success copy now reminds the user that a pre-restore backup was created and that a restart may be needed.
- Cleanup success copy clarifies that retention rules decide what gets deleted.

Remaining friction:
- The System page still mixes everyday status, production deployment, developer tooling, backups, and logs in one long page. A later information architecture pass should split it into focused sections or tabs.

## Follow-Up Sweep Notes - Today Landing Order

Changes applied:
- Today now opens with the Today Brief instead of utility forms and action/error notices.
- Quick Capture, Assistant, and command access remain available, but they now sit below the summary so the first read is "what matters today" instead of "tools and warnings."
- Today-specific error notices now appear after the brief, keeping warnings visible without making them the first thing on the page.

Remaining friction:
- Today still has many module cards below the fold. A later pass should add stronger section grouping or collapsible lower-priority panels.

## Follow-Up Sweep Notes - Command Palette Confirmation

Changes applied:
- Command Palette write confirmations now show the specific command description and explicitly say that nothing changes until confirmation.
- Route navigation from the palette was checked while sweeping; navigation uses the central route metadata and avoids duplicate route pushes.

Remaining friction:
- Command parameter forms are intentionally minimal. Some commands still need richer parameter pickers later, such as choosing a meal plan by name instead of ID.

## Follow-Up Sweep Notes - Settings Safety

Changes applied:
- Enabling local network access now requires an explicit confirmation with the trusted-network warning.
- Resetting onboarding now confirms that only setup progress changes and app data is not deleted.
- Removing allowed origins and revoking sessions now use confirmation dialogs and success feedback.
- Module toggles and feature flag changes now show clear success messages, including that disabling a module hides it from navigation without deleting data.

Remaining friction:
- Settings still has many tabs. The grouped navigation helps, but future work should split advanced security/developer controls into a less prominent advanced area.

## Follow-Up Sweep Notes - Reminder Wording

Changes applied:
- Reminder snooze buttons now say `Snooze 15 min` and `Snooze 1 hour` instead of terse time-only labels.
- Manual reminder source helper text now matches the actual default `core` source module instead of saying `general`.

Remaining friction:
- Reminder creation still exposes source module/category fields. Later work could tuck those under advanced options for casual manual reminders.

## Follow-Up Sweep Notes - Housework Scheduling Feedback

Changes applied:
- Housework chunk `Request today` feedback now explains that it creates a ScheduleRequest and that Planner `Process Pending` places it on the calendar.

Remaining friction:
- Housework schedule generation still depends on the Planner queue. A future improvement should link directly from the success notice to the new pending request.

## Follow-Up Sweep Notes - Finance Import Safeguards

Changes applied:
- Finance archive cleanup now confirms that retention rules decide what gets cleaned and that transactions are not deleted.
- Bulk excluding import rows now asks for confirmation and states that excluded rows will not become transactions.
- Rejecting a statement import now confirms the scope of the action.

Remaining friction:
- Import row editing remains dense. A future pass should use a detail drawer for row review so account/category/currency decisions are easier to see.

## Follow-Up Sweep Notes - Google Calendar Import Cleanup

Changes applied:
- Planner-side Google import now retires existing imported Planner blocks when an event is later skipped because it is private, filtered, cancelled, or otherwise not importable.
- This prevents stale imported blocks like old school `Private event` placeholders from lingering after the source calendar event changes or import rules exclude it.

Validation:
- `backend/.venv/bin/pytest tests/test_calendar_integration.py -q`

Remaining friction:
- The Google import result panel still lists every skipped item inline. For noisy calendars, a grouped "why skipped" summary would be easier to scan.

## Follow-Up Sweep Notes - Calendar Import Result Noise

Changes applied:
- Google Calendar sync/import errors are now grouped by reason instead of rendering a long wall of repeated skipped-item notices.
- Each grouped notice shows example event titles and keeps the detailed per-event messages inside an expandable section.

Validation:
- `npm run build` from `frontend/`

## Follow-Up Sweep Notes - Calendar Cleanup Also Cleans Review Noise

Changes applied:
- Calendar cleanup now resolves open ScheduleConflicts and linked ReviewItems for imported Google blocks it hides.
- Today dashboard data now excludes inactive TimeBlocks directly in the backend, instead of relying only on frontend filtering.

Validation:
- `.venv/bin/pytest tests/test_calendar_integration.py tests/test_dashboard.py tests/test_scheduling.py -q` from `backend/`
- `npm run build` from `frontend/`

Remaining friction:
- Busy-cache import calendar summaries still show only the first per-calendar error. A later pass could add the same grouped message treatment inside each calendar row.

## Follow-Up Sweep Notes - Calendar Filter Deletion Consistency

Changes applied:
- Deleting a Google Calendar import filter now rechecks existing imported Planner blocks, matching the behavior of creating or toggling a filter.
- This keeps filter behavior predictable: disable/delete restores matching imported blocks, while create/enable hides non-matching imported blocks.

Validation:
- `backend/.venv/bin/pytest tests/test_calendar_integration.py -q`

## Follow-Up Sweep Notes - Recurring Action Capture

Changes applied:
- Today Quick Capture now exposes a simple Repeat field for actions: none, daily, weekdays, weekly, or monthly.
- Completing or skipping a recurring action now creates the next suggested action instance automatically, using the next due date.
- The recurrence behavior uses the existing `recurrence_rule` field instead of adding new schema.

Validation:
- `backend/.venv/bin/pytest tests/test_review_queue.py -q`
- `npm run build` from `frontend/`

Remaining friction:
- Recurring ScheduleRequests still need a fuller design. For now, this pass only makes recurring ActionItems usable without pretending every Planner request can recur indefinitely.

## Follow-Up Sweep Notes - Import Feedback Tone

Changes applied:
- Per-calendar Google import notices are now collapsed and grouped by reason inside each calendar summary row.
- Recipe site import timeout copy now tells the user to refresh the import runs list before retrying, instead of pointing back at the backend health banner.
- Recipe importer backend-reachability guidance no longer references a missing Retry button.

Validation:
- `npm run build` from `frontend/`

## Follow-Up Sweep Notes - Scheduling Overlap Failures

Changes applied:
- Planner processing no longer aborts the whole action when the final TimeBlock write discovers an overlap.
- The request stays pending and the app creates a ScheduleConflict/ReviewItem with the overlap reason, so the user gets a triage item instead of a dead-end request failure.

Validation:
- `.venv/bin/pytest tests/test_scheduling.py -q` from `backend/`

## Follow-Up Sweep Notes - Today Landing Order

Changes applied:
- Quick Capture moved below the Today schedule/check-in area. It remains available, but no longer consumes attention before the user sees what is happening today.
- This keeps the landing page oriented around the day first, then capture/input utilities.

Validation:
- `npm run build` from `frontend/`

## Follow-Up Sweep Notes - Calendar Filter Usability

Changes applied:
- Calendar import filters now show known Google calendar names from recent busy/import results.
- The calendar name input has autocomplete options and clickable known-calendar chips, so exact filter names are easier to enter.

Validation:
- `npm run build` from `frontend/`

## Follow-Up Sweep Notes - Private Google Placeholder Cleanup

Changes applied:
- Schedule and Today reads now conservatively retire imported Google `Private event` placeholder blocks, even if they were stale/orphaned from an earlier import.
- Skipping/completing an existing TimeBlock no longer re-runs overlap validation unless the time/date is actually changing or a cancelled/skipped block is being reactivated.
- This means stale unwanted blocks can be skipped or hidden without the user being blocked by a confusing overlap error.

Validation:
- `.venv/bin/pytest tests/test_tasks.py tests/test_calendar_integration.py -q` from `backend/`
- `.venv/bin/pytest tests/test_scheduling.py -q` from `backend/`

## Follow-Up Sweep Notes - Today Calm Mode and Calendar Cleanup

Changes applied:
- Today now bases the "next block" and visible schedule list on active blocks only, so completed/skipped/cancelled items stop lingering in the landing page after the user acts on them.
- The System Signals diagnostics area no longer opens just because there were recent non-critical import/sync logs. It stays collapsed unless there is a critical system item.
- Calendar Settings now includes a safe "Clean up imported blocks" action that reapplies Google import filters and private-placeholder cleanup without pulling Google again. It cancels imported blocks that current rules say should be hidden; it does not delete user data.
- Schedule reads now also reconcile stale default sleep/routine blocks, so old Sunday sleep blocks using the pre-work-night schedule are corrected when Planner loads instead of waiting for a backend restart.

Validation:
- `.venv/bin/pytest tests/test_calendar_integration.py tests/test_tasks.py -q` from `backend/`
- `npm run build` from `frontend/`
- `.venv/bin/pytest tests/test_tasks.py tests/test_scheduling.py -q` from `backend/`

## Follow-Up Sweep Notes - Hidden Calendar Blocks and Today Flow

Changes applied:
- Imported Google Calendar blocks now act like external calendar commitments in the UI, not chores. Today shows a `Hide` action instead of `Complete`/`Skip` for imported Google blocks.
- Planner block details now show `Hide from Planner` and `Calendar import settings` for imported Google blocks. It no longer offers `Complete`, `Skip`, `Sync to Google`, or `Remove Google event` for external imported events.
- Hiding an imported Google block marks it as `hidden`, and later Google imports do not resurrect it. This keeps stale/private external blocks from reappearing after the user removes them from Life Assistant.
- Backend/network errors now use calmer user-facing copy; technical API/CORS details remain available in backend-status details instead of appearing as the primary page message.
- Today Quick Capture is collapsed by default, and on mobile the schedule appears before the Daily Check-In form. This keeps the landing page centered on the user's day instead of utility forms.

Validation:
- `.venv/bin/pytest tests/test_calendar_integration.py tests/test_tasks.py -q` from `backend/`
- `npm run test:planner && npm run build` from `frontend/`

## Follow-Up Sweep Notes - Calendar Hide Cleanup

Changes applied:
- Hiding/skipping/cancelling a TimeBlock now resolves open ScheduleConflicts that point at that block and resolves the linked ReviewItem through the existing conflict workflow.
- This is specifically meant to prevent stale imported Google blocks from continuing to generate conflict/review noise after the user has hidden them from Planner.
- Generic backend/API failure messages are less implementation-heavy. The UI no longer leads with endpoint paths for ordinary failed actions.

Validation:
- `.venv/bin/pytest tests/test_tasks.py tests/test_calendar_integration.py -q` from `backend/`
- `npm run test:states && npm run test:planner` from `frontend/`

## Follow-Up Sweep Notes - Inactive Blocks Stop Blocking Time

Changes applied:
- Schedule placement and conflict detection now ignore inactive TimeBlocks with statuses `cancelled`, `skipped`, `completed`, or `archived`.
- This prevents old hidden/skipped calendar blocks from still occupying time and causing confusing "already taken" errors later.

Validation:
- `.venv/bin/pytest tests/test_scheduling.py -q` from `backend/`

## Follow-Up Sweep Notes - Small Friction Fixes

Changes applied:
- Fixed: Settings now keeps technical/admin tabs behind a persisted `Show advanced settings` toggle, while Profile, Modules, Calendar, Reminders, and other primary settings stay visible.
- Fixed: Reminder creation keeps `source_module` and `category` in a default-collapsed `Advanced options` area so casual nudges stay simple.
- Fixed: Calendar Settings per-calendar busy-cache summaries now group skipped event reasons instead of leaving skipped counts unexplained.

Validation:
- `npm run build`, `npm run test:routes`, `npm run test:states`, `npm run test:forms`, and `npm run test:smoke` from `frontend/`

## Mobile follow-up 2026-05-20

Changes applied:
- Added local-only demo finance review rows so the mobile finance row-review flow can be verified without real statements.
- Added a local-only demo planned workout so the mobile fitness workout flow can be verified from a fresh database.
- Collapsed secondary Planner toolbar actions into the existing more menu on mobile; the visible mobile toolbar now keeps Today, Day/Week, New, and More within reach.

Validation:
- `.venv/bin/pytest -q tests/test_finance_imports.py tests/test_fitness.py` from `backend/`
- `npm run build`, `npm run test:planner`, and `npm run test:smoke` from `frontend/`
