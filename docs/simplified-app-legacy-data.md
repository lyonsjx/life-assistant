# Simplified App: Legacy Data Retention

The app is now simplified around Planner, task planning, and gym/workout tracking. Several older modules are disabled in navigation and startup/runtime paths, but their database models and tables are intentionally retained.

## Active Core Data

Keep these models and tables active:

- Planner and schedule: `TimeBlock`, `ScheduleRequest`, `ScheduleConflict`, `WeeklyPlan`, `DailyPlan`, `EnergyProfile`, `CategoryLoadLimit`.
- Task planning: `Task`, `InboxItem`, `ActionItem`.
- Fitness and lifting: `FitnessPlan`, `RunningWorkout`, `RunLog`, `LiftingWorkoutTemplate`, `LiftingExerciseTemplate`, `LiftingWorkout`, `LiftingSetLog`, `LiftingPlanPrescription`, `FitnessSettings`.
- Safe operation: auth, security, settings, module settings, feature flags, audit/system logs.

## Retained But Inactive Legacy Data

These module tables remain in the schema for now but are no longer part of the simplified product surface:

- Finance: accounts, transactions, budgets, bills, statements, import runs, raw import rows, aliases, import rules.
- Meals: recipes, ingredients, instructions, meal plans, grocery lists, pantry, shopping trips, meal prep, import runs, recipe duplicates, nutrition review artifacts.
- Housework: rooms, zones, photos, assessments, cleaning jobs, chunks, supplies, sessions.
- Habits: habits and habit logs.
- Insights: insights, rules, trends, runs.
- Standalone reminders and review queue surfaces, except where action items or planner support still use shared core tables.
- Google Calendar/Garmin integration tables, except where existing Planner/Fitness code still reads them defensively.

## Why Tables Are Not Dropped

- The current SQLModel metadata lives in a single `models.py`, and many historical migrations assume these tables exist.
- Local and production databases may contain user data that should not be deleted without an explicit export/backup step.
- Some tests and helper scripts still import legacy schemas even though the simplified UI no longer routes to them.

## Future Destructive Cleanup Checklist

Before dropping any legacy table:

1. Export or back up the production database.
2. Confirm no active route, service, seed, test, or smoke helper imports the model.
3. Remove the model from `backend/app/models.py`.
4. Add an Alembic migration that archives or drops the table intentionally.
5. Run the full backend suite and frontend smoke checks.

Until that checklist is complete, legacy data stays retained and inactive rather than deleted.
