# Simplified App: Legacy Data Retention

The app is now simplified around Planner, task planning, and gym/workout tracking. Several older modules are disabled in navigation and startup/runtime paths, but their database models and tables are intentionally retained.

## Active Core Data

Keep these models and tables active:

- Planner and schedule: `TimeBlock`, `ScheduleRequest`, `ScheduleConflict`, `WeeklyPlan`, `DailyPlan`, `EnergyProfile`, `CategoryLoadLimit`.
- Task planning: `Task`, `InboxItem`, `ActionItem`.
- Fitness and lifting: `FitnessPlan`, `RunningWorkout`, `RunLog`, `LiftingWorkoutTemplate`, `LiftingExerciseTemplate`, `LiftingWorkout`, `LiftingSetLog`, `LiftingPlanPrescription`, `FitnessSettings`, and Garmin integration/activity/metric tables.
- Google Calendar integration: connected-account settings, selected external-event context, and Planner sync mappings.
- Safe operation: auth, security, settings, module settings, feature flags, audit/system logs.

## Retained But Inactive Legacy Data

These module tables remain in the schema for now but are no longer part of the simplified product surface:

- Finance: accounts, transactions, budgets, bills, statements, import runs, raw import rows, aliases, import rules.
- Meals: recipes, ingredients, instructions, meal plans, grocery lists, pantry, shopping trips, meal prep, import runs, recipe duplicates, nutrition review artifacts.
- Housework: rooms, zones, photos, assessments, cleaning jobs, chunks, supplies, sessions.
- Habits: habits and habit logs.
- Insights: insights, rules, trends, runs.
- Standalone reminders and review queue surfaces, except where action items or planner support still use shared core tables.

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

## Seed Behaviour

New installations no longer receive generic 3x8 lifting templates, a canned hybrid training week, finance-review routines, or default sleep/routine blocks. Import a workout plan or create Planner blocks deliberately. Existing records are never changed by this seed policy.

When a real workout plan is imported, the exact canned training routines from older installs are archived and their current/future routine-generated Planner blocks are cancelled. Historical blocks remain retained, and manually-created training routines are not affected.

## Default Visibility

The finance, meals, housework, habits, reminders, and insights defaults are disabled for new installations. Existing database settings and retained data are not forcibly changed; they simply no longer have a normal navigation surface. Google Calendar and Garmin remain optional Planner/Fitness integrations.

## Test Boundary

Core test runs cover Planner, lifting, workout-plan import, workout logging, Garmin, authentication, and the focused Today response. Cross-module Insights tests are explicitly quarantined because that surface is disabled; finance and housework search assertions are skipped for the same reason. Compatibility tests for retained schemas remain until a future destructive-cleanup round has an export and migration plan.
