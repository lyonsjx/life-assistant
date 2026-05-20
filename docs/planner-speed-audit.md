# Planner Speed Audit

Date: 2026-05-20

Environment: smoke backend, temporary SQLite database, temporary storage directory, browser smoke auth, and local demo seed data. Measurements used five cold `/planner?measurePlannerLoad=1` loads. The timing hook stores entries on `window.__lifeAssistantPlannerTimings` and logs `life-assistant:planner-load` rows to the console.

## Summary

| Metric | Before | After |
| --- | ---: | ---: |
| Initial Planner wall-clock median | 187.1 ms | 78.3 ms |
| First-load endpoint count inside Planner | 3 | 1 |
| Deferred endpoint count | 0 | 2 |

The Planner now keeps the initial render focused on the calendar week only. Requests and open schedule notes load during idle time and refresh immediately when the Requests or Notes drawers open. The page also skips a duplicate visible-week fetch when the parent app is already loading that same week.

## Endpoint Timings

| Endpoint | Before median | After median | Phase after change | Recommendation |
| --- | ---: | ---: | --- | --- |
| `getScheduleWeek` | 157.4 ms | 78.3 ms | initial | Keep on first load. It powers the visible calendar grid. The page now avoids refetching a parent-owned week while App is already loading it. |
| `getScheduleRequests` | 28.2 ms | 28.3 ms | deferred | Defer to idle/drawer-open. It feeds the Requests drawer and toolbar badge, not the first calendar paint. |
| `getOpenScheduleConflicts` | 29.7 ms | 28.5 ms | deferred | Defer to idle/drawer-open. It feeds the Notes drawer and event badges, but the calendar can render before the list arrives. |
| `getEnergyProfiles` | not first-load | not first-load | drawer | Keep lazy in Planner Settings. It is editor data, not calendar render data. |
| `getCategoryLoadLimits` | not first-load | not first-load | drawer | Keep lazy in Planner Settings. It is editor data, not calendar render data. |

## Recommendations

| Data | Recommendation |
| --- | --- |
| Visible schedule week / TimeBlocks | Keep on first load. The calendar is the Planner’s primary surface. |
| Requests drawer data | Defer to idle and refresh when the drawer opens. |
| Conflicts / schedule notes list | Defer to idle and refresh when the drawer opens or conflict detection runs. |
| Energy profile editor data | Keep behind Planner Settings. |
| Category load limit editor data | Keep behind Planner Settings. |
| Schedule-anchor / advanced scheduler settings | Keep behind Planner Settings advanced controls. |

## Backend Follow-Up

`getScheduleWeek` remains the main speed lever. The frontend no longer stacks request/conflict drawer calls behind it, so a future backend pass should profile schedule-week construction if production weeks become slow with months of TimeBlocks and imported Google events.

No backend endpoint was changed in this pass.
