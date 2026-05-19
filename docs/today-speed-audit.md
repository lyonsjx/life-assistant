# Today Speed Audit

Date: 2026-05-19

Environment: smoke backend, temporary SQLite database, temporary storage directory, and synthetic Today-speed seed data. Each measurement used five cold `/today` loads with `?measureTodayLoad=1`; the slowest run was treated as warmup noise before calculating medians.

## Summary

| Metric | Before | After |
| --- | ---: | ---: |
| Initial `loadData` wall-clock median | 147.5 ms | 49.6 ms |
| First-load endpoint count | 12 | 6 |
| Deferred endpoint count | 0 | 6 |

The initial load now keeps only the data needed for the first visible Today surface: task/inbox/habit counters, Today Dashboard, and module settings. Weekly review support data, schedule-week data, technical review lists, and system logs load during idle time after Today is usable.

## Endpoint Timings

| Endpoint | Before median | After median | Phase after change | Recommendation |
| --- | ---: | ---: | --- | --- |
| `getTodayDashboard` | 145.4 ms | 49.0 ms | initial | Keep on first load. It powers the main Today content and became faster once it stopped competing with non-critical requests. |
| `getModuleSettings` | 50.9 ms | 23.8 ms | initial | Keep on first load. Navigation and enabled-module state depend on it. |
| `getCurrentWeekHabitLogs` | 23.6 ms | 19.4 ms | initial | Keep on first load for header habit progress. |
| `getTasks` | 21.7 ms | 20.0 ms | initial | Keep on first load for top-level task counts. |
| `getHabits` | 23.7 ms | 17.7 ms | initial | Keep on first load for habit counts. |
| `getInboxItems` | 26.1 ms | 17.3 ms | initial | Keep on first load for inbox count. |
| `getScheduleWeek` | 136.6 ms | 92.7 ms | deferred | Defer to idle/visibility. It feeds lower-priority schedule support data and Planner context, not the first visible Today summary. |
| `getDashboardWeeklyReview` | 132.7 ms | 86.0 ms | deferred | Defer to idle/visibility. It is Weekly Review support data. |
| `getCoreReviewItems` | 43.3 ms | 20.0 ms | deferred | Defer to idle/visibility. Today already gets user-facing review summaries from `getTodayDashboard`. |
| `getWeeklyReview` | 39.3 ms | 31.6 ms | deferred | Defer to idle/visibility. It is not needed above the fold. |
| `getSystemLog` | 43.6 ms | 12.7 ms | deferred | Defer to idle/visibility. Technical errors should not block Today’s landing surface. |
| `getCoreActions` | 35.2 ms | 13.4 ms | deferred | Defer to idle/visibility. Suggested core actions are lower-priority backstage content. |

## Backend Follow-Up

`getTodayDashboard` remains the most important endpoint for perceived speed. It is now acceptable in the smoke dataset, but it should be the first backend endpoint to profile if real production data makes Today slow again. `getScheduleWeek` and `getDashboardWeeklyReview` are also relatively expensive, but they are no longer first-load blockers.

No endpoint was removed from Today in this pass.
