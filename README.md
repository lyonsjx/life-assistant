# Fitness Planner

Fitness Planner is focused on two jobs:

- Planning the day: schedule, agenda, time blocks, task planning, and schedule requests.
- Training: lifting/workout templates, workout logging, history, progress, and workout-plan imports.

The interface is dark-only by design, including the PWA shell, Planner, workout logger, and settings. There is no light/dark mode switch to maintain.

The app keeps basic auth, settings, security, and command-palette support where they help those flows. Older broad life-management modules are retained as legacy data but hidden from the main product surface.

## Stack

- Backend: FastAPI, SQLModel, Alembic, SQLite locally, Postgres in production.
- Frontend: React, Vite, TypeScript, Tailwind CSS.
- Local backend: `http://localhost:8000`
- Local frontend: `http://localhost:5173`

## Active Product Surface

Keep these areas healthy:

- Today: a small planner/workout home screen. It reads only schedule, workout, and planning-request data.
- Planner: day/week calendar, agenda, schedule requests, time blocks, conflict handling.
- Fitness: lifting templates, planned workouts, logger, set logs, progress, workout-plan import.
- Garmin: optional Garmin Connect sync, activities, steps, sleep, recovery, and VO2 max inside Fitness.
- Google Calendar: optional Planner context and one-way sync, configured from Settings.
- Workout Logger: focused mobile-first set logging and workout completion.
- Tasks/action items: lightweight support for planning.
- Settings/auth/security: only the basics required to run the app safely.
- Command Palette: planner/task/workout commands only.

## Disabled Legacy Modules

These modules are hidden from navigation and disabled at startup/module-seed time:

- Finance
- Meals, recipes, grocery, pantry, nutrition autopilot
- Housework
- Habits
- Insights on Today
- Standalone reminders
- Review Queue as a primary surface
- Garmin as a dashboard widget outside the Fitness area
- Backup/System pages as primary navigation

Their database tables and model classes are intentionally retained for now. See `docs/simplified-app-legacy-data.md` before considering any destructive cleanup.

## Running Locally

The repo-root Makefile is the easiest path:

```bash
make setup
make dev
```

`make setup` creates `backend/.venv`, installs backend/frontend dependencies, and writes a local `frontend/.env.local`.

`make dev` starts:

- Frontend: `http://localhost:5173`
- Backend: `http://localhost:8000`

Useful commands:

```bash
make stop        # stop processes started by make dev
make status      # show backend/frontend process and health
make health      # check backend, frontend, auth, and storage folders
make doctor      # run dependency, port, import, build, health, and mobile URL checks
make mobile-url  # print the phone URL for trusted local-network testing
make test        # run backend tests
make build       # run frontend production build
```

Manual backend startup:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Manual frontend startup:

```bash
cd frontend
npm install
npm run dev
```

The backend creates `backend/life_assistant.db` automatically for local SQLite runs.

## Phone Access

Use only on a trusted local network.

1. Put your Mac and phone on the same Wi-Fi.
2. Run `make setup`.
3. Run `make dev`.
4. Run `make mobile-url`.
5. Open the printed frontend URL on your phone.
6. Log in with the app username/password.

If the phone UI loads but API calls fail, check `frontend/.env.local`:

```env
VITE_API_BASE_URL=http://YOUR_MAC_IP:8000
```

Re-run `make setup` if your Mac changes Wi-Fi networks or gets a new local IP.

## Core Backend Endpoints

Useful core endpoints include:

- `GET /health`
- `GET /dashboard/today`
- `GET /schedule/week`
- `POST /schedule/generate-week`
- `GET /schedule/day`
- `POST /schedule/generate-day`
- `GET /scheduling/requests`
- `POST /scheduling/requests`
- `POST /scheduling/process-pending`
- `GET /tasks`
- `POST /tasks`
- `PATCH /tasks/{task_id}`
- `GET /fitness/dashboard`
- `GET /fitness/lifting/templates`
- `POST /fitness/lifting/templates`
- `GET /fitness/lifting/workouts`
- `GET /fitness/lifting/workouts/{id}`
- `POST /fitness/lifting/workouts/{id}/complete`
- `POST /fitness/lifting/workouts/{id}/reschedule`
- `POST /fitness/lifting/workouts/from-template`
- `POST /fitness/lifting/logs`
- `PATCH /fitness/lifting/logs/{set_log_id}`
- `GET /fitness/lifting/workouts/{id}/summary`
- `GET /fitness/lifting/exercises`
- `GET /fitness/lifting/exercises/{name}/history`
- `GET /fitness/lifting/exercises/{name}/weekly`
- `POST /fitness/lifting/plan-imports/upload`
- `GET /settings/modules`
- `PATCH /settings/modules/{module_key}`
- `GET /auth/status`
- `POST /auth/login`

Legacy endpoints may still exist while their data is retained, but they are not part of the simplified app contract and are not loaded by the normal frontend.

## Verification

Backend:

```bash
cd backend
source .venv/bin/activate
pytest -q tests
```

Frontend:

```bash
cd frontend
npm run build
npm run test:routes
npm run test:states
npm run test:data
npm run test:forms
npm run test:planner
npm run test:smoke
```

The expected backend result after simplification includes a small number of explicit skips for legacy modules that no longer appear on Today.
