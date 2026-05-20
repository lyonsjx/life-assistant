# Life Assistant

A local-first personal life assistant with tasks, inbox, habits, planner, finances, weekly review, meals, housework, fitness, deterministic insights, and calendar sync. It uses a FastAPI backend, SQLite local database, and React + Vite + TypeScript frontend styled with Tailwind.

## Stack

- Backend: FastAPI, SQLModel, SQLite
- Frontend: React, Vite, TypeScript, Tailwind CSS
- Local API URL: `http://localhost:8000`
- Local frontend URL: `http://localhost:5173`

## UI Form Accessibility

Forms should use visible labels for every input, select, textarea, checkbox, toggle, file upload, date/time field, and number field. Placeholders are examples, not labels. Helper text should explain fields that affect scheduling, imports, privacy, backups, or security. Dangerous actions should explain what will happen, whether data is replaced or removed, and whether a safety backup is created.

## Project Structure

```text
life-assistant/
  backend/
    app/
      core/
      dashboard/
      finance_imports/
      fitness/
      housework/
      insights/
      meals/
      scheduling/
      database.py
      main.py
      models.py
    tests/
    requirements.txt
  frontend/
    src/
    package.json
    tailwind.config.js
    vite.config.ts
```

## Running Locally

The easiest development path is the repo-root Makefile:

```bash
make setup
make dev
```

`make setup` creates `backend/.venv`, installs backend and frontend dependencies, and creates `frontend/.env.local` with a LAN-aware `VITE_API_BASE_URL`. Existing `frontend/.env.local` files are backed up before the script changes them.

`make dev` starts both servers:

- frontend: `http://localhost:5173`
- backend: `http://localhost:8000`

It binds both servers to `0.0.0.0` for trusted local-network testing, writes process IDs under `.dev/pids/`, and writes logs under `.dev/logs/`. It does not create public internet URLs and it does not disable authentication.

Useful commands:

```bash
make stop        # stop only processes started by make dev
make status      # show backend/frontend process, port, health, and LAN URL status
make health      # check backend, frontend, auth, dev health, and local storage folders
make doctor      # run dependency, port, import, build, health, and mobile URL checks
make mobile-url  # print the phone URL and optional QR code
make test        # run backend tests
make build       # run the frontend production build
```

Manual startup still works:

```bash
make backend
make frontend
```

If ports are already in use, run:

```bash
./scripts/check-ports.sh
```

The script shows the process name and PID. It will not kill anything unless you explicitly pass `--kill`.

## Accessing From Phone

Use this only on a trusted local network.

1. Make sure your Mac and phone are on the same Wi-Fi.
2. Run `make setup` once.
3. Run `make dev`.
4. Run `make mobile-url`.
5. Open the printed frontend URL on your phone, usually `http://YOUR_MAC_IP:5173`.
6. Log in with the app password.
7. Add it to your home screen from Safari or Chrome if you want the PWA feel.

If the frontend loads on the phone but API calls fail, check `frontend/.env.local`. It should contain:

```env
VITE_API_BASE_URL=http://YOUR_MAC_IP:8000
```

Re-run `make setup` after your Mac changes Wi-Fi networks or gets a new local IP. You can also run `make mobile-url` to confirm the current URL.

Phone access notes:

- `localhost` on your phone means the phone itself, not your Mac.
- The local backend must be running for the phone UI to work.
- Authentication should stay enabled.
- Do not expose the backend publicly.
- Do not configure router port forwarding for this app.
- If nothing loads from the phone, check that Vite and FastAPI were started with `make dev`, confirm your phone is on the same Wi-Fi, and check macOS firewall prompts.

## Backend Setup

From the project root:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

The backend will create `backend/life_assistant.db` automatically on startup.

Useful endpoints:

- `GET /health`
- `GET /tasks`
- `POST /tasks`
- `PATCH /tasks/{task_id}`
- `DELETE /tasks/{task_id}`
- `GET /inbox`
- `POST /inbox`
- `PATCH /inbox/{item_id}`
- `DELETE /inbox/{item_id}`
- `GET /habits`
- `POST /habits`
- `POST /habits/{habit_id}/logs`
- `GET /habit-logs/week`
- `GET /weekly-review`
- `POST /weekly-reviews`
- `GET /schedule/week?week_start=YYYY-MM-DD`
- `POST /schedule/generate-week`
- `GET /schedule/day?date=YYYY-MM-DD`
- `POST /schedule/generate-day`
- `POST /routines`
- `GET /routines`
- `PATCH /routines/{routine_id}`
- `DELETE /routines/{routine_id}`
- `POST /schedule-templates`
- `GET /schedule-templates`
- `PATCH /time-blocks/{block_id}`
- `GET /calendar/google/connect`
- `GET /calendar/google/callback`
- `POST /calendar/google/disconnect`
- `GET /calendar/google/status`
- `POST /calendar/google/sync`
- `POST /calendar/google/sync/time-block/{time_block_id}`
- `DELETE /calendar/google/event/{time_block_id}`
- `GET /calendar/google/sync-log`
- `GET /finance/dashboard?month=YYYY-MM`
- `GET /finance/accounts`
- `POST /finance/accounts`
- `GET /finance/accounts/{account_id}`
- `PATCH /finance/accounts/{account_id}`
- `DELETE /finance/accounts/{account_id}`
- `GET /finance/transactions`
- `POST /finance/transactions`
- `GET /finance/transactions/{transaction_id}`
- `PATCH /finance/transactions/{transaction_id}`
- `POST /finance/transactions/{transaction_id}/mark-reviewed`
- `DELETE /finance/transactions/{transaction_id}`
- `GET /finance/categories`
- `POST /finance/categories`
- `PATCH /finance/categories/{category_id}`
- `DELETE /finance/categories/{category_id}`
- `GET /finance/budgets`
- `POST /finance/budgets`
- `PATCH /finance/budgets/{budget_id}`
- `DELETE /finance/budgets/{budget_id}`
- `GET /finance/bills`
- `POST /finance/bills`
- `PATCH /finance/bills/{bill_id}`
- `DELETE /finance/bills/{bill_id}`
- `GET /finance/debts`
- `POST /finance/debts`
- `PATCH /finance/debts/{debt_id}`
- `DELETE /finance/debts/{debt_id}`
- `GET /finance/goals`
- `POST /finance/goals`
- `PATCH /finance/goals/{goal_id}`
- `DELETE /finance/goals/{goal_id}`
- `GET /finance/import-settings`
- `PATCH /finance/import-settings`
- `GET /finance/import-sources`
- `POST /finance/import-sources`
- `PATCH /finance/import-sources/{source_id}`
- `DELETE /finance/import-sources/{source_id}`
- `GET /finance/imports/status`
- `POST /finance/imports/scan-now`
- `POST /finance/imports/process-file`
- `POST /finance/imports/retry/{run_id}`
- `POST /finance/imports/cleanup`
- `POST /finance/imports/open-inbox`
- `GET /finance/import-runs`
- `GET /finance/import-runs/{run_id}`
- `POST /finance/import-runs/{run_id}/map-account`
- `GET /finance/import-runs/{run_id}/raw-transactions`
- `GET /finance/imports/review`
- `PATCH /finance/imports/raw/{raw_id}`
- `POST /finance/imports/raw/{raw_id}/approve`
- `POST /finance/imports/raw/{raw_id}/exclude`
- `POST /finance/imports/raw/bulk-approve`
- `POST /finance/imports/raw/bulk-exclude`
- `GET /finance/statements`
- `GET /finance/statements/{statement_id}`
- `GET /finance/statements/{statement_id}/transactions`
- `PATCH /finance/statements/raw-transactions/{raw_id}`
- `POST /finance/statements/raw-transactions/{raw_id}/approve`
- `POST /finance/statements/raw-transactions/{raw_id}/exclude`
- `POST /finance/statements/{statement_id}/approve`
- `POST /finance/statements/{statement_id}/reject`
- `GET /finance/import-rules`
- `POST /finance/import-rules`
- `PATCH /finance/import-rules/{rule_id}`
- `POST /finance/import-rules/{rule_id}/apply`
- `POST /finance/import-rules/{rule_id}/apply-retroactively`
- `DELETE /finance/import-rules/{rule_id}`
- `GET /finance/account-aliases`
- `POST /finance/account-aliases`
- `PATCH /finance/account-aliases/{alias_id}`
- `DELETE /finance/account-aliases/{alias_id}`
- `GET /meals/dashboard?week_start=YYYY-MM-DD`
- `GET /meals/recipes`
- `POST /meals/recipes`
- `GET /meals/recipes/{recipe_id}`
- `PATCH /meals/recipes/{recipe_id}`
- `DELETE /meals/recipes/{recipe_id}`
- `POST /meals/recipes/{recipe_id}/favorite`
- `GET /meals/recipes/{recipe_id}/ingredients`
- `POST /meals/recipes/{recipe_id}/ingredients`
- `PATCH /meals/recipes/ingredients/{ingredient_id}`
- `DELETE /meals/recipes/ingredients/{ingredient_id}`
- `POST /meals/recipes/{recipe_id}/instructions`
- `PATCH /meals/recipes/instructions/{instruction_id}`
- `DELETE /meals/recipes/instructions/{instruction_id}`
- `GET /meals/tags`
- `POST /meals/tags`
- `POST /meals/recipes/{recipe_id}/tags/{tag_id}`
- `DELETE /meals/recipes/{recipe_id}/tags/{tag_id}`
- `POST /meals/imports/url`
- `GET /meals/imports`
- `GET /meals/imports/{import_run_id}`
- `POST /meals/imports/{import_run_id}/approve`
- `POST /meals/imports/{import_run_id}/reject`
- `GET /meals/plans`
- `POST /meals/plans`
- `GET /meals/plans/{meal_plan_id}`
- `PATCH /meals/plans/{meal_plan_id}`
- `DELETE /meals/plans/{meal_plan_id}`
- `POST /meals/plans/{meal_plan_id}/entries`
- `PATCH /meals/plans/entries/{entry_id}`
- `DELETE /meals/plans/entries/{entry_id}`
- `POST /meals/plans/generate`
- `POST /meals/plans/{meal_plan_id}/duplicate`
- `GET /meals/grocery-lists`
- `POST /meals/grocery-lists/generate`
- `GET /meals/grocery-lists/{grocery_list_id}`
- `PATCH /meals/grocery-lists/{grocery_list_id}`
- `POST /meals/grocery-lists/{grocery_list_id}/items`
- `PATCH /meals/grocery-lists/items/{item_id}`
- `DELETE /meals/grocery-lists/items/{item_id}`
- `POST /meals/grocery-lists/{grocery_list_id}/copy-text`
- `POST /meals/grocery-lists/{grocery_list_id}/mark-completed`
- `GET /meals/pantry`
- `POST /meals/pantry`
- `PATCH /meals/pantry/{pantry_item_id}`
- `DELETE /meals/pantry/{pantry_item_id}`
- `GET /meals/pantry/low-stock`
- `POST /meals/pantry/add-staples-to-grocery-list`
- `GET /meals/shopping-trips`
- `POST /meals/shopping-trips`
- `PATCH /meals/shopping-trips/{trip_id}`
- `DELETE /meals/shopping-trips/{trip_id}`
- `POST /meals/shopping-trips/{trip_id}/request-schedule`
- `POST /meals/shopping-trips/{trip_id}/complete`
- `GET /meals/meal-prep`
- `POST /meals/meal-prep`
- `PATCH /meals/meal-prep/{session_id}`
- `DELETE /meals/meal-prep/{session_id}`
- `POST /meals/meal-prep/{session_id}/request-schedule`
- `POST /meals/meal-prep/{session_id}/complete`
- `GET /housework/dashboard`
- `GET /housework/rooms`
- `POST /housework/rooms`
- `PATCH /housework/rooms/{room_id}`
- `DELETE /housework/rooms/{room_id}`
- `GET /housework/zones`
- `POST /housework/rooms/{room_id}/zones`
- `PATCH /housework/zones/{zone_id}`
- `DELETE /housework/zones/{zone_id}`
- `GET /housework/photos`
- `POST /housework/photos/upload`
- `PATCH /housework/photos/{photo_id}`
- `DELETE /housework/photos/{photo_id}`
- `POST /housework/photos/{photo_id}/analyze`
- `POST /housework/photos/{photo_id}/archive`
- `GET /housework/assessments`
- `POST /housework/assessments/{assessment_id}/generate-jobs`
- `POST /housework/assessments/{assessment_id}/approve-jobs`
- `POST /housework/assessments/{assessment_id}/reject`
- `GET /housework/jobs`
- `POST /housework/jobs`
- `PATCH /housework/jobs/{job_id}`
- `POST /housework/jobs/{job_id}/approve`
- `POST /housework/jobs/{job_id}/complete`
- `POST /housework/jobs/{job_id}/skip`
- `POST /housework/jobs/{job_id}/split`
- `POST /housework/jobs/{job_id}/request-schedule`
- `GET /housework/chunks`
- `PATCH /housework/chunks/{chunk_id}`
- `POST /housework/chunks/{chunk_id}/complete`
- `POST /housework/chunks/{chunk_id}/skip`
- `POST /housework/chunks/{chunk_id}/request-schedule`
- `GET /housework/templates`
- `POST /housework/templates/seed-defaults`
- `GET /housework/supplies`
- `POST /housework/supplies`
- `PATCH /housework/supplies/{supply_id}`
- `DELETE /housework/supplies/{supply_id}`
- `GET /housework/supplies/low-stock`
- `POST /housework/schedule/generate-week`
- `POST /housework/schedule/generate-day`
- `GET /housework/schedule/week?week_start=YYYY-MM-DD`
- `GET /housework/schedule/today`
- `POST /housework/schedule/reschedule-skipped`
- `GET /housework/settings`
- `PATCH /housework/settings`
- `GET /fitness/dashboard?week_start=YYYY-MM-DD`
- `GET /fitness/plans`
- `POST /fitness/plans`
- `GET /fitness/plans/{plan_id}`
- `PATCH /fitness/plans/{plan_id}`
- `DELETE /fitness/plans/{plan_id}`
- `POST /fitness/plans/{plan_id}/activate`
- `POST /fitness/plans/{plan_id}/archive`
- `POST /fitness/plans/generate-default-hybrid`
- `GET /fitness/running/workouts`
- `POST /fitness/running/workouts`
- `GET /fitness/running/workouts/{workout_id}`
- `PATCH /fitness/running/workouts/{workout_id}`
- `DELETE /fitness/running/workouts/{workout_id}`
- `POST /fitness/running/workouts/{workout_id}/request-schedule`
- `POST /fitness/running/workouts/{workout_id}/complete`
- `POST /fitness/running/workouts/{workout_id}/skip`
- `GET /fitness/running/logs`
- `POST /fitness/running/logs`
- `GET /fitness/running/logs/{log_id}`
- `PATCH /fitness/running/logs/{log_id}`
- `DELETE /fitness/running/logs/{log_id}`
- `GET /fitness/lifting/templates`
- `POST /fitness/lifting/templates`
- `GET /fitness/lifting/templates/{template_id}`
- `PATCH /fitness/lifting/templates/{template_id}`
- `DELETE /fitness/lifting/templates/{template_id}`
- `POST /fitness/lifting/templates/seed-defaults`
- `POST /fitness/lifting/templates/{template_id}/exercises`
- `PATCH /fitness/lifting/templates/exercises/{exercise_id}`
- `DELETE /fitness/lifting/templates/exercises/{exercise_id}`
- `GET /fitness/lifting/workouts`
- `POST /fitness/lifting/workouts`
- `GET /fitness/lifting/workouts/{workout_id}`
- `PATCH /fitness/lifting/workouts/{workout_id}`
- `DELETE /fitness/lifting/workouts/{workout_id}`
- `POST /fitness/lifting/workouts/{workout_id}/request-schedule`
- `POST /fitness/lifting/workouts/{workout_id}/complete`
- `POST /fitness/lifting/workouts/{workout_id}/skip`
- `GET /fitness/lifting/logs`
- `POST /fitness/lifting/logs`
- `PATCH /fitness/lifting/logs/{set_log_id}`
- `DELETE /fitness/lifting/logs/{set_log_id}`
- `GET /fitness/metrics/week?week_start=YYYY-MM-DD`
- `POST /fitness/metrics/recalculate`
- `GET /fitness/settings`
- `PATCH /fitness/settings`
- `GET /reminders/settings`
- `PATCH /reminders/settings`
- `GET /reminders`
- `POST /reminders`
- `GET /reminders/today`
- `GET /reminders/upcoming`
- `GET /reminders/overdue`
- `GET /reminders/{reminder_id}`
- `PATCH /reminders/{reminder_id}`
- `POST /reminders/{reminder_id}/snooze`
- `POST /reminders/{reminder_id}/dismiss`
- `POST /reminders/{reminder_id}/complete`
- `GET /reminders/rules`
- `POST /reminders/rules`
- `PATCH /reminders/rules/{rule_id}`
- `DELETE /reminders/rules/{rule_id}`
- `POST /reminders/rules/seed-defaults`
- `GET /reminders/events`
- `POST /reminders/trigger-due`
- `GET /reminders/daily-digest?date=YYYY-MM-DD`
- `GET /reminders/weekly-digest?week_start=YYYY-MM-DD`

## Meals

The Meals section is local-first and manual-friendly. It supports recipes, single URL imports, conservative site-wide recipe discovery, bulk recipe import, weekly meal plans, grocery list generation, pantry tracking, grocery shopping scheduling, meal prep scheduling, recipe feedback, deterministic recommendations, and weekly review checks.

Manual recipes:

1. Open **Meals > Recipes**.
2. Fill in the title, servings, meal type, time, nutrition metadata, ingredients, instructions, tags, notes, and favorite flag.
3. Ingredients and instructions can be edited after creation from the recipe detail panel.

Recipe URL imports:

1. Open **Meals > Recipe Imports** or use the import field at the top of the Meals section.
2. Paste one recipe URL and submit it.
3. The backend fetches that single URL only and looks for schema.org Recipe JSON-LD metadata.
4. High-confidence imports create a recipe. Low-confidence or failed parses create an import run for review.
5. The app stores source attribution and the original source URL.

Site-wide recipe imports:

1. Open **Meals > Recipe Imports**.
2. Paste a recipe site, recipe index, category URL, homepage, or sitemap URL.
3. The app checks `robots.txt`, prefers sitemap URLs, stays on the same domain, and discovers likely recipe URLs up to the configured page limit.
4. The app parses previews only for pages that clearly expose schema.org `Recipe` JSON-LD metadata.
5. Review the preview list, select the recipes you want, and import selected recipes in bulk.
6. Imported site recipes start as `candidate` recipes and are immediately available in the recipe library, meal plan generator, and grocery list generation.

The importer is intentionally conservative. It does not build a general-purpose scraper, crawl endlessly, bypass paywalls, bypass login-only pages, bypass CAPTCHAs or anti-bot systems, send cookies, call AI services, or store full blog/article body text. It stores recipe metadata, source URL, canonical URL when available, source domain/site attribution, ingredients, instructions, and nutrition metadata when the page provides it. Not every recipe site will work; sites without structured recipe metadata may show `not_recipe`, `needs_review`, or failed import items.

Site import limits and safety:

- Default max pages is 50, with a hard cap of 250.
- Default crawl delay is 1.5 seconds.
- Production blocks localhost/private/internal network targets to avoid SSRF-style imports.
- Discovery is same-domain only.
- Duplicate detection checks canonical URL, source URL, and normalized title plus source domain.
- Failed, robots-blocked, uncertain, duplicate-heavy, or ingredient-empty imports surface as Review Queue items or Insights where useful.

Meal plans:

- Create a weekly meal plan manually from **Meals > Meal Plan**.
- Add recipes to breakfast, lunch, dinner, snack, or meal prep slots.
- Mark planned meals as made, skipped, or moved.
- Duplicate a previous plan or generate a simple plan from stored recipes and filters such as high protein, quick meals, vegetarian, meal prep friendly, and max cooking time.
- Generated plans use deterministic recommendation scores. Highly rated, favorite, repeat-worthy, easy, and not-recently-made recipes move up; `do not suggest`, low-rated, repeated-skip, too-much-effort, recently-made, and too-long recipes move down.
- The exploration ratio defaults to 25%, so generated plans can include a small number of untried candidate recipes while mostly preferring repeat-worthy recipes.

Recipe feedback and recommendations:

- When a meal is marked made, you can add quick feedback on the recipe detail page.
- Feedback can track overall, taste, ease, satiety, meal prep suitability, cost, whether you would make it again, leftovers, effort, modifications, and notes.
- Aggregate ratings are stored on the recipe and improve future suggestions.
- Poorly rated recipes are not deleted. You can mark a recipe **do not suggest** to keep it out of future generated plans.
- Recommendation reasons are stored as explainable JSON with positive and negative factors such as high rating, favorite, good leftovers, made recently, or longer than requested.

Grocery lists:

- Generate a grocery list from a meal plan with **Generate Grocery List**.
- The backend multiplies recipe ingredients by planned servings, combines duplicate ingredients only when units match, and groups items by grocery category.
- If units differ, items stay separate for now.
- Pantry matching uses normalized ingredient names and marks items already in the pantry. You can remove pantry items manually or generate the list with pantry items removed.
- Use **Copy as Text** for a plain-text shopping list.

Pantry:

- Add pantry staples with approximate quantity, unit, grocery category, expiration date, and low-stock threshold.
- The pantry page can filter staples, low-stock items, and items expiring soon.
- Low-stock staples can be added to the active grocery list.

Shopping and meal prep scheduling:

- A generated grocery list can be connected to a shopping trip.
- Creating a shopping trip or meal prep session creates a `ScheduleRequest`; Planner remains the only system that turns requests into scheduled `TimeBlock` records.
- Use **Request schedule** if a trip or prep session needs a new request.
- Default seeded routines include Grocery Planning, Grocery Shopping, and Meal Prep on Sunday.
- Grocery shopping requests without a grocery list, empty grocery lists, and meal prep without a meal plan are surfaced as scheduling conflicts and Review Queue items.

Today shows today's meals, grocery status, meal-related Review Queue items, and meal schedule requests. Weekly Review includes meal checks for next week's meal plan, grocery list, shopping trip, meal prep session, low-stock pantry staples, meals that worked, and meals skipped.

Troubleshooting recipe imports:

- If a site import finds no candidates, try a sitemap URL or a recipe index/category URL.
- If previews fail, the site may not expose schema.org Recipe metadata or may block automated requests.
- If many duplicates appear, the recipes are probably already in your library under matching source/canonical URLs.
- If imported recipes have missing ingredients, open the recipe and add ingredients manually before generating grocery lists.
- AI recipe generation is not implemented.

## Housework

The Housework section is local-first and works without AI. It supports rooms, zones, local apartment photos, manual cleaning jobs, review-first photo suggestions, manageable job chunks, supplies, and Planner scheduling.

Rooms and zones:

1. Open **Housework > Rooms & Zones**.
2. Use the seeded rooms or add your own rooms such as kitchen, bathroom, bedroom, workspace, laundry, or general.
3. Add zones inside rooms for smaller areas like counters, sink, closet, desk, floor, or entry shelf.

Photos:

1. Open **Housework > Photos**.
2. Upload `jpg`, `jpeg`, `png`, or `webp` images. Photos are stored locally by default under `~/Documents/LifeAssistant/housework/photos/`.
3. Assign each photo to a room and optional zone.
4. Add notes if useful, but avoid uploading photos that contain visible IDs, mail, bank documents, passwords, screens, or private documents.
5. The backend computes a file hash and skips duplicate photo imports.

Photo analysis and privacy:

- Photo analysis is disabled by default and uses a manual provider in this version.
- Photos are not sent to external AI or APIs unless a future provider is explicitly enabled in settings.
- Sensitive photos should be marked sensitive and are blocked from external analysis.
- The app does not identify people or extract private information from photos.
- If a filename or note looks sensitive, the upload returns a warning so you can crop, remove, or mark the photo.

Cleaning jobs and chunks:

- Create jobs manually from **Housework > Cleaning Jobs**.
- Photo-derived jobs go to **Housework > Review** first and must be approved before scheduling.
- Large jobs are split into smaller chunks. For example, `Clean kitchen` becomes counter, stove, sweep, and mop-style chunks instead of one overwhelming task.
- Jobs track room, zone, job type, priority, effort, estimated minutes, due date, recurrence, and status.

Scheduling:

- Open **Housework > Schedule** to generate today or the week.
- The scheduler only uses approved chunks and respects `max_housework_minutes_per_day`, which defaults to 30 minutes.
- It spreads work across preferred days, leaves jobs unscheduled when the load limit would be exceeded, and avoids piling skipped jobs onto the next day.
- Housework creates `ScheduleRequest` records. The Planner remains the source of truth and converts accepted requests into `TimeBlock` records with category `housework`.
- Housework blocks of 15 minutes or longer default to Google Calendar sync eligibility after the Planner creates the block. Tiny reset tasks stay local unless changed.

Supplies:

- Use **Housework > Supplies** to track cleaners, tools, paper goods, laundry supplies, garbage supplies, and other staples.
- Mark staple supplies and set low-stock thresholds.
- The dashboard highlights low-stock supplies.

Weekly Review now includes housework progress: rooms cleaned, skipped jobs, rooms building up, overdue recurring jobs, and a suggested next-week load.

## Fitness

The Fitness section is local-first and manual-first. It supports running plans, lifting workout templates, planned runs and lifts, manual activity logs, weekly mileage and lifting-volume tracking, and Planner scheduling through `ScheduleRequest` records.

Plans:

1. Open **Fitness > Plans**.
2. Create a running, lifting, or hybrid plan with a start date, optional end date, weekly mileage target, lifting days, and running days.
3. Use **Generate Default Hybrid Plan** for the seeded weekly structure: Monday Lower A, Tuesday Upper A plus quality run, Wednesday easy run, Thursday Lower B, Friday Upper B plus easy run, Saturday long run, and Sunday off or optional recovery.

Running:

- Create planned runs from **Fitness > Running** with distance, duration, intensity, planned date, and notes.
- Use **Request schedule** to create a fitness `ScheduleRequest`. Planner decides whether and where that request becomes a `TimeBlock`.
- Log completed runs manually with distance, duration, pace, heart rate, perceived effort, route, weather, and notes.
- Logging a run linked to a planned workout marks that `RunningWorkout` completed.
- Weekly mileage converts kilometers to miles when the default snapshot is shown in miles.

Lifting:

- Seed or edit lifting templates from **Fitness > Workout Templates**.
- Default templates include Lower A / Squat, Upper A, Lower B / Deadlift, and Upper B.
- Create planned lifts from **Fitness > Lifting**, then request schedule just like runs.
- Log set-level work manually with exercise, set number, reps, weight, duration, distance, perceived effort, completion, and notes.
- Lifting volume is calculated only where reps and weight exist: `reps * weight`. Bodyweight, carries, time-based, and distance-based movements are preserved without forcing a volume guess.

Progress and review:

- **Fitness > Dashboard** shows the active plan, mileage target progress, planned/completed/skipped workouts, next run, next lift, fitness conflicts, and fitness Review Queue items.
- **Fitness > Progress** shows weekly mileage, lifting sessions, lifting volume, planned vs completed work, and skipped workout counts.
- **Fitness > Review** highlights missed workouts, training-load warnings, mileage progress, lifting consistency, and notes for next week.

Scheduling and conflicts:

- Fitness creates `ScheduleRequest` records instead of directly creating Planner blocks.
- Runs and lifts use category `fitness`, anchored rigidity, and dates from the planned workout.
- Conflict detection can flag too many hard workouts, hard runs combined with lower-body lifts on the same day, long runs too close to lower-body lifts, mileage targets that look unrealistic with the remaining plan, and skipped workouts piling up.
- Review Queue items are created for important missed or conflicting training work.

Today and Weekly Review:

- Today shows today's run or lift, the next fitness block, fitness conflicts, and quick links to log or skip workouts.
- Weekly Review includes planned runs, completed runs, total mileage, mileage target, planned lifts, completed lifts, skipped workouts, hard workout count, and lifting volume.
- `setup-next-week` creates schedule requests for next week's planned fitness work, then lets the shared scheduling engine process them.
- Fitness placement smoke checks verify the chain `planned workout -> ScheduleRequest -> Planner TimeBlock`:
  - `GET /fitness/smoke/placement`
  - `POST /fitness/smoke/placement/run`
  - System smoke checks include this status.
  - Production checks are non-duplicating; they report gaps and can create a Review Queue item when run with review creation enabled.

Google Calendar:

- When Planner creates `TimeBlock` records from fitness requests, runs and lifts default to Google Calendar sync eligibility.
- Typical synced titles are clear mobile-friendly labels such as `Easy Run`, `Long Run`, `Lower A - Squat`, and `Upper B`.

Garmin Connect imports:

- Garmin import is optional and disabled by default behind `garmin_connect_import_enabled`.
- The integration uses the `garminconnect` Python package from python-garminconnect directly. It does not use the `santoshyadavdev/garmin-api` repo.
- Garmin Connect access is unofficial and can break when Garmin changes login or private endpoints. Manual run and lifting logs remain the reliable fallback.
- Sync is user-triggered from **Fitness > Garmin** by default. The app does not sync on every page load and does not constantly poll Garmin.
- Optional scheduled daily sync can be added later, but it is not enabled by default.
- Garmin credentials are never logged. Passwords are not stored in plain text. When you use **Save & Connect**, the backend stores the Garmin password encrypted in the local SQLite database so future **Sync Garmin** runs can work with blank fields. You can also use `GARMIN_EMAIL` and `GARMIN_PASSWORD` in local environment variables instead.
- Use **Disconnect** to disconnect the integration. Use **Clear Saved Login** to remove stored Garmin session and credential data.

Garmin can attempt to import:

- activities
- running performance fields
- VO2 max
- daily steps
- daily health
- sleep
- recovery/readiness
- HRV
- Body Battery
- stress
- resting heart rate where Garmin returns it
- body metrics
- device summaries

VO2 max and daily steps are treated as first-class metrics. The sync explicitly attempts both, stores historical records, deduplicates by Garmin activity ID or date/value/source, and surfaces them in Fitness Dashboard, Today Dashboard, Weekly Review, and Progress. If Garmin does not return VO2 max or daily steps, the app logs a warning and creates a low-priority Review Queue item without failing the entire sync.

Garmin activity imports preserve raw JSON for troubleshooting. Running activities create `RunLog` records and are matched to planned `RunningWorkout` records by date, similar distance, and similar duration. Non-running activities are stored as `GarminActivityImport` records. Strength activity data is not forced into lifting workouts unless a later parser can do that confidently.

Recovery metrics feed scheduling conflict detection when enabled. The app can warn when an intense run is planned after low sleep, low training readiness, low morning Body Battery, elevated stress, very high steps, or repeated low-step days. These warnings are planning aids only, not medical advice.

Troubleshooting:

- If `/fitness/garmin/status` says the package is missing, install backend requirements again.
- If authentication fails, reconnect from **Fitness > Garmin** and check whether Garmin is requiring MFA or changed login behavior.
- If a metric is missing, Garmin may not expose it for your device/account/date range. The sync records a SystemLog warning and continues with other categories.
- If imports look stale, use the single **Sync Garmin** button. It attempts all enabled Garmin categories and records partial success if Garmin skips or withholds a metric.

Strava API integration, CSV import automation, and AI coaching are intentionally not implemented yet.

## Insights

The Insights Engine is deterministic and rule-based. It does not call OpenAI, AI models, or external APIs. It reads local app data and creates explainable `Insight` records that help adjust plans, notice stale data, and spot patterns without scolding or making medical claims.

Insights are different from other shared objects:

- `Insight`: a pattern, trend, missing-data signal, warning, suggestion, or achievement generated by a rule.
- `ReviewItem`: a decision or problem that needs attention.
- `Reminder`: a time-based nudge.
- `ScheduleConflict`: a concrete schedule problem Planner should surface.

Rules live in `InsightRule` records and can be enabled, disabled, and cooldown-limited from the Insights page. The engine avoids duplicate active insights and automatically resolves an insight when the underlying condition is gone. Important or critical insights can create linked Review Queue items; an insight action button can create an Action Item when the user wants to follow up.

The current rules cover:

- Garmin and Fitness: low sleep plus hard workouts, low training readiness, low Body Battery with high schedule load, elevated stress plus intense training, VO2 max trend, low daily steps trend, high weekly steps, skipped workouts, and mileage jumps.
- Meals: missing next-week meal plan, meal plan without a grocery list, low pantry staples, and empty grocery lists.
- Finance: stale imports for expected accounts, failed imports, and aging transaction review rows.
- Housework: overdue jobs and skipped chunks building up.
- Planner: overpacked days, pending requests near their date, and open critical conflicts.
- System: stale backups, stale Google Calendar sync, stale Garmin sync, and weekly reset readiness.
- Cross-module: recovery metrics combined with schedule load, and next-week setup gaps across meals, finance, and housework.

Trend metrics are stored as `TrendMetric` rows for daily and weekly snapshots such as VO2 max, daily steps, weekly step totals, running mileage, sleep average, resting heart rate, stress, Body Battery, training readiness, workout completion, housework minutes, finance review count, meal plan completion, and schedule load.

Useful endpoints:

- `GET /insights`
- `GET /insights/active`
- `POST /insights/run`
- `POST /insights/run-today`
- `POST /insights/run-weekly`
- `POST /insights/{insight_id}/dismiss`
- `POST /insights/{insight_id}/resolve`
- `POST /insights/{insight_id}/create-action`
- `POST /insights/{insight_id}/create-review-item`
- `GET /insights/rules`
- `PATCH /insights/rules/{rule_id}`
- `POST /insights/rules/seed-defaults`
- `GET /insights/trends`
- `POST /insights/trends/recalculate`
- `GET /insights/runs`

Insights appear in:

- Today Dashboard as the top active insights for the day.
- Weekly Review as weekly trends, achievements, overload warnings, and setup gaps.
- Fitness Dashboard through Garmin/VO2 max/steps/recovery signals.
- Meals, Finance, and Housework dashboards through module-specific missing-data and review signals.
- System page through stale backup, stale sync, and critical health signals.

Garmin-based insights use VO2 max, daily steps, sleep, recovery/readiness, HRV, Body Battery, stress, and training data where Garmin provides it. These are planning aids only, not medical advice.

## Reminders

Reminders are local in-app nudges for time-based or due-date items. They are different from Review Queue items: a `Reminder` says "notice this at a time," while a `ReviewItem` says "this problem needs a decision." Problems such as failed imports, unresolved conflicts, or parser uncertainty should still become Review Queue items first.

What creates reminders:

- Planner `TimeBlock` records create reminders from `ReminderRule` offsets, such as 15 minutes before a scheduled block.
- Fitness TimeBlocks can create 60-minute and 15-minute workout/run reminders.
- Grocery shopping, meal prep, weekly finance review, weekly review, and housework blocks use category-specific defaults.
- Bills, including Amex payment reminders when statement due dates are parsed, create due-date reminders.
- Important Review Queue items create review reminders.
- Action Items with due dates create due reminders.

How reminder actions work:

- **Snooze** moves a reminder to `snoozed` until the configured time, defaulting to 30 minutes.
- **Dismiss** closes the reminder without marking the source work done.
- **Complete** marks the reminder completed. Completing a linked source item, such as a TimeBlock or ActionItem, also completes related reminders.
- Overdue reminders are reminders with `due_at` in the past that are still pending, triggered, or snoozed.

Reminder Hygiene keeps old/generated/system reminders from becoming an intimidating backlog:

- `GET /reminders/hygiene/summary`
- `POST /reminders/hygiene/run`
- `POST /reminders/hygiene/archive-stale-generated`
- `POST /reminders/hygiene/snooze-old`
- `POST /reminders/hygiene/complete-resolved-source`
- `POST /reminders/hygiene/dedupe`

Generated or technical reminders older than the configured threshold can be archived or snoozed locally. Technical reminders are suppressed from Today unless they are critical; they remain visible through Reminders/System maintenance. Hygiene does not delete reminders by default.

Reminder rules:

- Rules live in **Reminders > Reminder Rules**.
- A rule can match source module, source object type, and category.
- Rules use an offset before or after the source time.
- Defaults are seeded for TimeBlocks, workouts, grocery shopping, meal prep, finance review, bills, housework, weekly review, important ReviewItems, and critical ScheduleConflicts.

Today and Weekly Review:

- Today shows due reminders, overdue reminders, snoozed reminders, and important reminder counts next to other module cards.
- The Reminders page shows Today, Upcoming, Overdue, Snoozed, Dismissed/Completed, Rules, Settings, and recent in-app NotificationEvents.
- Weekly Review summarizes reminders completed this week, dismissed this week, triggered this week, overdue reminders, and repeated snoozes.
- Daily and weekly digest endpoints generate deterministic local summaries from schedules, reminders, review items, conflicts, meals, finance, housework, and fitness data.

Notification boundaries:

- This version only supports in-app reminders and `NotificationEvent` records.
- Push notifications, email, SMS, external notification providers, and AI-generated digests are intentionally not implemented yet.
- App reminders work even when Google Calendar sync is disabled. Google Calendar remains a display layer, not the reminder source of truth.

## Google Calendar Sync

Google Calendar sync is one-way from Life Assistant to Google Calendar. Life Assistant remains the source of truth. Google Calendar is only used as a mobile-friendly display of selected scheduled Planner time blocks.

The app does not store Google usernames or passwords. It uses OAuth 2.0 on the backend, keeps Google client secrets out of frontend code, and encrypts stored access and refresh tokens in SQLite.

Setup:

1. Create a Google Cloud project.
2. Enable the Google Calendar API.
3. Configure the OAuth consent screen.
4. Create OAuth client credentials for a web application.
5. Add an authorized redirect URI that matches the backend callback, for example `http://localhost:8000/calendar/google/callback`.
6. Add backend environment variables before starting `uvicorn`:

```bash
export GOOGLE_CLIENT_ID="your-client-id"
export GOOGLE_CLIENT_SECRET="your-client-secret"
export GOOGLE_REDIRECT_URI="http://localhost:8000/calendar/google/callback"
export GOOGLE_CALENDAR_SCOPES="https://www.googleapis.com/auth/calendar"
export GOOGLE_CALENDAR_NAME="Life Assistant"
```

Optional but recommended:

```bash
export CALENDAR_TOKEN_ENCRYPTION_KEY="a-long-random-local-secret"
```

Use a stable token encryption key and do not rotate it after connecting Google Calendar. If `CALENDAR_TOKEN_ENCRYPTION_KEY` is not set, the backend uses `ENCRYPTION_KEY`, then legacy fallbacks for existing installs. Changing or removing every key that was used to encrypt stored Google tokens will make those tokens unreadable and require reconnecting Google Calendar.

Usage:

1. Start the backend and frontend.
2. Open **Calendar** in the app.
3. Click **Connect Google Calendar** and complete Google's OAuth flow.
4. The backend creates or finds a dedicated Google Calendar named `Life Assistant`.
5. Generate a Planner week locally.
6. In Planner, toggle **Google on** for selected TimeBlocks, or use blocks that default to sync such as workouts, runs, meal planning, grocery shopping, meal prep, finance review, weekly review, study, and coding blocks.
7. Click **Sync Now** on the Calendar page or **Sync** on a single Planner block.
8. Click **Import Busy Events** to import read-only busy blocks from your other Google calendars for conflict detection.

Sync behavior:

- Only scheduled `TimeBlock` records with `sync_to_google_calendar = true` are synced.
- Events are synced to the dedicated `Life Assistant` Google Calendar by default, not your primary calendar.
- Tasks are not synced directly unless the Planner generated a concrete scheduled TimeBlock for them and the block is selected for sync.
- Habits are not synced unless they produce concrete TimeBlocks.
- Notes, raw import review rows, tiny tasks under 10 minutes, and optional reminders are local by default.
- The backend tracks each local TimeBlock to its Google event with `CalendarSyncMapping`.
- Google event private extended properties include the Life Assistant object type, object id, category, and source module.
- Local hashes avoid unnecessary Google event updates.
- If a mapped Google event is missing, Life Assistant recreates it and updates the mapping.
- One failed event does not stop the rest of a sync run.
- Sync errors are kept on the TimeBlock, Calendar settings page, System Log, and Review Queue when repeated or critical.
- Full two-way sync, Google recurring-event ownership, attendees, Google Meet creation, Gmail integration, and AI scheduling are intentionally not implemented yet.

Busy-event conflict detection:

- **Import Busy Events** reads opaque/busy events from your Google calendars.
- Events from the dedicated `Life Assistant` calendar are ignored so the app does not conflict with itself.
- Imported busy events are stored as `GoogleBusyEvent` records.
- They are not converted into local Planner `TimeBlock` records.
- Transparent Google events are treated as available/reference and do not create busy conflicts.
- If an imported busy event overlaps a local TimeBlock, conflict detection creates a `ScheduleConflict`; fixed or anchored overlaps are critical.
- Deleted or cancelled remote busy events are marked cancelled locally. They do not delete Planner blocks.

Calendar Cleanup hides stale private or placeholder Google events that were imported before filters were corrected:

- `GET /calendar/google/cleanup/summary`
- `POST /calendar/google/cleanup/archive-stale-private`
- `POST /calendar/google/cleanup/ignore-event/{event_id}`
- `POST /calendar/google/cleanup/unignore-event/{event_id}`
- `POST /calendar/google/cleanup/run`

Cleanup is local-only. It marks stale imported busy events as ignored or archived, excludes them from Planner/conflict views, and cancels matching local imported blocks. It never deletes remote Google Calendar events.

Common Google Calendar errors:

- `invalid_client`: the client secret does not match the OAuth client ID. Create a new secret in Google Cloud and restart the backend with it.
- `redirect_uri_mismatch`: the authorized redirect URI in Google Cloud must exactly match `GOOGLE_REDIRECT_URI`.
- `access_denied`: add your Google account as a test user while the OAuth app is in testing mode.
- `insufficient permissions`: reconnect after confirming `GOOGLE_CALENDAR_SCOPES` includes calendar access.
- Missing `Life Assistant` calendar: use **Fix Calendar** on the Calendar page to recreate or relink the dedicated calendar.

Security notes:

- Google OAuth tokens are encrypted before being stored in SQLite.
- Google client secrets stay on the backend through environment variables or local `.env` files.
- The frontend never receives access tokens, refresh tokens, client secrets, or stored OAuth credentials.

## Local Finance Imports

The finance import pipeline is local-first. It does not log into banks, scrape banking websites, automate TD EasyWeb or American Express, store credentials, store MFA codes, store browser cookies, or use Plaid, Flinks, or external financial APIs. It only processes files you manually download into the local Finance Inbox.

Default folder:

```text
~/Documents/LifeAssistant/finance-imports/
  inbox/
  processing/
  archive/
  archive/duplicates/
  failed/
```

The backend creates these folders automatically. Download TD chequing, TD Visa, TD USD Visa, or American Express files into `inbox/`, then either leave the watcher running or click **Scan Now** on the Finance Imports page.

Supported file types:

- `.csv`
- `.ofx`
- `.qfx`
- `.pdf`

Ignored files include hidden files, `.DS_Store`, incomplete downloads such as `.part`, `.crdownload`, `.download`, `.tmp`, and unsupported extensions.

Default accounts are seeded for TD Chequing, TD Infinite Visa, TD USD Visa, and American Express. Use **Account Mapping** to edit account names, currencies, institutions, and import aliases. Filename detection is helpful but unreliable for generic TD and Amex downloads, so the production upload form lets you choose the account before upload. A selected account is the strongest signal and becomes the final account unless the file contains strong contradictory account or currency evidence. If an import cannot be mapped confidently, it is marked `needs_mapping`, a Review Queue item is created, and no account is guessed silently.

File lifecycle:

1. The app watches `inbox/` and waits until each supported file is stable for at least 10 seconds.
2. It moves the file to `processing/`.
3. It computes a SHA-256 hash and skips duplicate files already imported successfully.
4. It detects the institution/account with aliases and parser hints.
5. It saves raw parsed rows for troubleshooting.
6. It imports high-confidence non-PDF rows automatically.
7. It sends uncertain rows and PDF-derived rows to review.
8. Successful files move to `archive/YYYY/MM/`.
9. Duplicate files move to `archive/duplicates/YYYY/MM/`.
10. Failed files move to `failed/YYYY/MM/` and are never auto-deleted by default.

Use **Transaction Review** inside Finance Imports to approve, edit, exclude, bulk approve, bulk exclude, or create rules from parsed rows. Unknown files appear as unmapped import runs; add aliases on the Account Mapping section to map filename text, PDF text, account last 4, or manual hints to a financial account. Import run detail shows selected account, detected account, final account, and account resolution status. If the selected account conflicts with strong file evidence, the run is marked `mismatch`/`needs_review`; confirm the selected account or change the final account before approving rows. Currency mismatches also require review, and TD USD Visa imports remain USD without automatic currency conversion.

Import rules can match merchant text, description text, amount ranges, and account. Rules can suggest categories and transaction types for future imports, and the **Apply** action can apply a rule to uncategorized imported transactions and pending review rows.

Amex PDFs are parsed with `pdfplumber` only, without OCR. PDF-derived transactions stay in review by default. If an Amex due date is found, the app creates or updates the `Pay Amex` bill and creates a finance `ScheduleRequest` for the reminder date. TD USD Visa imports keep USD amounts separate and do not convert currency automatically.

Archive cleanup only deletes files from archived folders, never from `inbox/`, `processing/`, or `failed/`. Defaults are 90 days for successful CSV/OFX/QFX files, 365 days for PDFs, 30 days for duplicates, and no automatic deletion for failed files.

Finance integrates with the rest of Life Assistant through shared infrastructure: failed imports, unmapped files, and review rows create `ReviewItem` records; uncategorized transactions and payment reminders create `ScheduleRequest` records; the Today page shows finance review reminders, failed imports, upcoming bills, latest import status, and Amex due dates; Weekly Review shows import freshness for each seeded account, unresolved import work, spending summaries, budgets, savings goals, and upcoming bills. When Planner turns finance requests into TimeBlocks, weekly finance review and payment reminders are eligible for Google Calendar sync.

## Core System Tools

The System page provides shared infrastructure used by the app modules:

- Review Queue for finance import failures, recipe imports needing review, housework suggestions, and calendar sync errors.
- Action Items for module-generated suggested actions that can later be approved, scheduled, completed, skipped, or archived.
- System Logs for recent warnings and errors.
- Audit Logs for before/after records on core updates.
- Feature Flags for enabling or disabling local module features.
- Backup, restore, export, migration safety, and storage health checks.

Backups default to:

```text
~/Documents/LifeAssistant/backups/
```

Backup types:

- **Full backup**: SQLite database plus local app storage folders such as finance import archives, failed finance files if enabled, Amex PDFs kept in local storage, recipe import storage, housework photos, thumbnails, and safe app-generated local data.
- **Database backup**: SQLite database and a human-readable `manifest.json`.
- **Files backup**: local storage folders and a `manifest.json`, without the database.
- **Pre-migration backup**: a full backup created before schema migration work.
- **JSON export**: user-readable records for core, scheduling, reminders, meals, housework, fitness, finance summaries, daily check-ins, and weekly reviews.

Backups are local zip files named like:

```text
life-assistant-full-YYYY-MM-DD-HHMMSS.zip
life-assistant-db-YYYY-MM-DD-HHMMSS.zip
life-assistant-files-YYYY-MM-DD-HHMMSS.zip
life-assistant-export-YYYY-MM-DD-HHMMSS.zip
```

Backups intentionally exclude `.env` files, OAuth client secrets, encrypted token fields from JSON export, raw encryption keys, `node_modules`, Python virtual environments, and other generated dependency folders. Do not commit backup files or `.env` files to git.

Backup and recovery endpoints:

- `GET /core/health`
- `GET /core/health/details`
- `GET /core/backups`
- `POST /core/backups/run`
- `POST /core/backups/run-database`
- `POST /core/backups/run-files`
- `POST /core/backups/run-full`
- `GET /core/backups/{backup_id}`
- `DELETE /core/backups/{backup_id}`
- `POST /core/backups/cleanup`
- `GET /core/backups/download/{backup_id}`
- `GET /core/exports`
- `POST /core/exports/json`
- `GET /core/exports/{export_id}`
- `GET /core/exports/download/{export_id}`
- `GET /core/restores`
- `POST /core/restores/validate`
- `POST /core/restores/restore`
- `GET /core/restores/{restore_id}`
- `GET /core/migrations/status`
- `POST /core/migrations/pre-migration-backup`
- `GET /core/migrations/runs`

Restore is intentionally cautious:

1. Validate the zip and `manifest.json`.
2. Show the validation summary in the System page.
3. Require explicit confirmation in the UI.
4. Create a full pre-restore backup before replacing local data.
5. Restore only the selected scope: database, files, or full.
6. Record `RestoreRun`, `AuditLog`, and `SystemLog` entries.

If restore fails, the pre-restore backup is preserved and the failure is surfaced through System Log and Review Queue. OAuth/calendar integrations may need reconnecting after a restore.

JSON export is for inspection and portability, not a full restore format. It excludes secret-like fields such as tokens, secrets, encryption keys, passwords, cookies, and MFA-related values.

Database migrations use Alembic for future schema evolution. Before applying a migration:

```bash
cd backend
source .venv/bin/activate
curl -X POST http://localhost:8000/core/migrations/pre-migration-backup
alembic revision --autogenerate -m "describe change"
# inspect the generated migration before running it
alembic upgrade head
```

If a migration fails, do not auto-restore blindly. Check `GET /core/migrations/runs`, inspect the error, keep the pre-migration backup, and use the Restore panel only after validating the backup and confirming the restore.

The System page shows database reachability, backup folder status, latest successful backup, failed backup count, storage folder availability, disk space, restore history, migration history, JSON exports, and open critical review items.

## Today Dashboard and Weekly Review

The **Today** page is the main daily control surface. It combines the day's Planner `TimeBlock` records, top `ActionItem` priorities, open `ReviewItem` records, in-app `Reminder` records, rule-based insights, scheduling conflicts, module reminders, and system health into one local-first view.

Daily check-in records capture mood, energy, sleep quality, focus, and notes for a date. Daily closeout records capture what went well, blockers, and carry-forward notes. These are stored locally as `DailyCheckIn` and `DailyCloseout` rows and can be updated from the Today page.

The dashboard endpoints are:

- `GET /dashboard/today?date=YYYY-MM-DD`
- `POST /dashboard/daily-check-in`
- `PATCH /dashboard/daily-check-in/{checkin_id}`
- `POST /dashboard/daily-closeout`
- `PATCH /dashboard/daily-closeout/{closeout_id}`

The **Weekly Review** page aggregates completed and skipped schedule blocks, open review items, rule-based weekly insights, scheduling conflicts, stale schedule requests, completed/skipped action items, reminder activity, and module summaries for Finance, Meals, Housework, Fitness, and Calendar sync. It also writes durable `WeeklyReview` and `WeeklyReviewMetric` records so each week has a review history.

Weekly Review endpoints are:

- `GET /dashboard/weekly-review?week_start=YYYY-MM-DD`
- `POST /dashboard/weekly-review`
- `PATCH /dashboard/weekly-review/{review_id}`
- `POST /dashboard/weekly-review/{review_id}/complete`
- `POST /dashboard/weekly-review/generate-summary`
- `POST /dashboard/weekly-review/setup-next-week`

`generate-summary` does not use AI. It creates a deterministic summary from local schedule data, conflicts, completed blocks, skipped blocks, and category load.

`setup-next-week` processes pending `ScheduleRequest` records for the following week, creates requests for planned fitness work, runs conflict detection, creates Review Queue items for critical unresolved conflicts, verifies default weekly routines such as Weekly Review, Grocery Planning, Meal Prep, Weekly Finance Review, and Weekly Apartment Reset, and logs the setup run to the audit and system logs.

Modules feed Today and Weekly Review through shared infrastructure rather than custom clones: module suggestions become `ActionItem` records, module issues become `ReviewItem` records, and schedule needs become `ScheduleRequest` records. Planner remains the only system that turns those requests into scheduled `TimeBlock` records.

System health summaries include failed imports, open important review items, calendar sync errors, latest backup status, stale pending schedule requests, and open critical schedule conflicts.

### Daily Autopilot

Today includes a **Daily Autopilot** card so the landing page explains what the app is doing for you instead of listing every technical chore.

The autopilot summary is deterministic and local. It groups items into:

- **Already handled**: schedule requests placed today, recent sync/import/check runs, backups, and other routine work that already landed.
- **Queued up**: schedule requests, housework chunks, meal/fitness planning work, and review routines waiting for the Planner or Weekly Review.
- **Needs you**: the small set of personal decisions that should not be hidden.
- **System quiet items**: backend, deployment, sync, parser, storage, and other maintenance notes tucked behind details.

Technical items only rise into the main Today flow when they are critical enough to block normal use. Otherwise they live in System Maintenance.

## Review Queue

`ReviewItem` records are decision points. They are different from `Reminder` records, which are time-based nudges; `Insight` records, which explain deterministic patterns; and `ScheduleConflict` records, which describe planner constraints. A Review Queue item means something needs triage, confirmation, follow-up, or dismissal.

The Review Queue separates personal life triage from app maintenance. The default view is **Personal Today**. Other presets include **Personal This Week**, **System Maintenance**, **All Open**, and **Snoozed / Parked**. System Maintenance is for things like CORS, OAuth, backup, parser, sync, scheduler, and deployment warnings; those are app upkeep items, not personal tasks.

The Review Queue supports grouping by source module, severity, date, or no grouping. Filters include source module, severity, status, pinned items, snoozed items, action-link availability, and text search. Sorting can use priority score, newest, oldest, severity, or source module.

Snoozing keeps a ReviewItem open but hides it from active triage until `snoozed_until`. This is useful for low-priority or weekly-review items without pretending the issue is resolved. Important and critical items are never automatically dismissed.

Bulk actions are available for selected visible items:

- bulk resolve
- bulk dismiss
- bulk snooze
- select all visible
- clear selection

Resolving and dismissing can store an optional reason. The queue also supports pin/unpin, opening the source link, creating an ActionItem, and creating a ScheduleRequest when an item needs time on the Planner. Review Queue actions are logged through AuditLog, and item-level action history is stored in `ReviewItemAction`.

Today shows personal review items by default and keeps technical maintenance as a compact system status. Weekly Review separates personal review from system maintenance.

## Shared Scheduling

Modules should request time by creating `ScheduleRequest` records instead of directly owning the calendar. The Planner remains the source of truth for scheduled `TimeBlock` records. The scheduling engine processes pending requests into TimeBlocks when it can find a valid slot.

The Planner page is organized around a FullCalendar-powered calendar surface:

- **Day**, **Week**, **Month**, and **Agenda** views are available from the top toolbar.
- The default desktop view is a Google Calendar-style weekly time grid with hours down the side, days as columns, empty slots visible, a current-time indicator, and TimeBlocks positioned by their actual start and end times.
- Mobile starts from the day-oriented calendar view so blocks remain readable on phone screens.
- Clicking or selecting an empty calendar slot opens a ScheduleRequest drawer with date, preferred time, and estimated minutes prefilled. Direct TimeBlock creation is avoided unless the scheduling service creates the block.
- Clicking a TimeBlock opens a detail drawer with complete/skip/edit, Google sync controls, source navigation, and visible conflict context.
- Dragging or resizing a block uses the existing TimeBlock update endpoint. Fixed or anchored blocks ask for confirmation before moving, and failed updates revert the calendar event.
- Requests live in the **Requests** drawer, with pending/scheduled filters, New Request, and Process Pending actions.
- Conflicts live in the **Conflicts** drawer and are also shown as toolbar counts plus warning styling on affected calendar events.
- Energy Profiles and Category Load Limits live in **Planner Settings** instead of the main Planner page.
- Google Calendar sync status is shown on each block and in the block detail drawer.

ScheduleRequests include:

- source module and source object metadata
- requested category
- estimated duration
- priority and rigidity
- earliest/latest dates
- preferred days and time of day
- recurrence notes for future expansion

Conflict detection checks for explainable schedule problems:

- overlapping TimeBlocks
- overbooked days
- category load limits exceeded
- required requests that were not scheduled in time
- stale pending requests
- unrealistic request durations
- missing module dependencies, such as shopping without a grocery list
- Google Calendar sync errors

Warning and critical conflicts are added to the Review Queue. Resolving or dismissing a scheduling conflict also resolves or dismisses its linked Review Queue item where one exists.

Energy Profiles describe when a day tends to support low, medium, or high energy work. The deterministic planner uses these windows to prefer high-energy periods for coding, school, study, and fitness, and medium/low-energy periods for finance review, meal planning, admin, and light housework.

Category Load Limits cap how much time a category can take per day or week. Defaults include housework, finance, meals, fitness, and admin limits. The planner respects these limits where possible and surfaces conflicts when existing blocks exceed them.

## Settings and First-Run Setup

Life Assistant includes a unified Settings area and optional first-run setup wizard. The wizard is meant to make the first launch calmer, not to block the app. You can skip optional steps, keep using the app, and return later from **Settings > First-Run Setup**.

The minimal required setup is:

- profile and timezone
- module selection
- backup folder confirmation

Optional setup covers Google Calendar, finance imports, meals, housework, fitness, reminders, energy windows, category load limits, and schedule anchors. Skipped important items create low-priority Review Queue items; missing required items create important setup warnings.

Settings pages include:

- Profile: display name, timezone, week start day, distance/weight units, currency
- Modules: enable or disable Planner, Tasks/Actions, Reminders, Calendar, Meals, Housework, Finance, Fitness, and Backups
- Schedule Anchors: sleep, work, class, commute, and recurring fixed commitments
- Energy Profile and Category Load Limits: the scheduling preferences used by Planner
- Calendar, Finance, Meals, Housework, Fitness, Reminders, and Backups: module-specific defaults
- Data & Privacy: local folders, database path, external integration status, settings export, onboarding reset, and confirmation-gated reset actions
- Feature Flags and System: lower-level operational controls

Schedule anchors are local recurring commitments such as sleep or work. The default anchors match the current schedule assumptions:

- Sunday to Wednesday sleep: `12:00am-9:30am`
- Thursday to Saturday sleep: `4:00am-11:30am`

Anchors can be edited any time. They can also generate fixed schedule template blocks for the Planner.

Module toggles hide disabled modules from the main navigation but do not delete module data. Re-enabling a module restores access to its existing data. Feature flags are kept in sync where appropriate so module settings and lower-level flags do not drift.

The setup checks service verifies practical readiness:

- profile and timezone exist
- backup folder exists and a successful backup has run
- Google Calendar is connected when enabled
- finance inbox exists when Finance is enabled
- meals sample data/categories exist when Meals is enabled
- housework rooms exist when Housework is enabled
- fitness settings/templates exist when Fitness is enabled
- reminder rules exist when Reminders are enabled

Google Calendar setup remains optional. If enabled, Settings shows connection status and links to the existing connect, disconnect, sync, and busy-import actions. Life Assistant remains the source of truth, and Google Calendar remains the mobile display layer.

Finance setup creates the local inbox folder and can seed the default TD and American Express accounts. The app still does not log into banks or scrape banking websites; it only processes files you manually download into the Finance Inbox.

Meals, Housework, and Fitness setup can seed sample recipes, grocery categories, rooms/templates, lifting templates, and the default hybrid fitness plan. These defaults are editable and are intended as a starting point.

Reminders setup seeds local in-app reminder rules, default snooze behavior, and digest preferences. Push, email, and SMS notifications are not implemented.

Backup setup configures the local backup folder and optional daily database or weekly full backup preferences. The backup/restore system stays local-first and excludes `.env` files, OAuth client secrets, raw encryption keys, and dependency folders.

You can reset onboarding progress without deleting app data. Dangerous module reset actions are separate, confirmation-gated, and should be used carefully.

## Command Palette and Assistant Console

The Command Palette is the fast deterministic control surface for the app. Open it with `Cmd+K` on macOS or `Ctrl+K` elsewhere. It can navigate to major sections and run registered commands such as:

- Run Insights
- Process pending ScheduleRequests
- Detect ScheduleConflicts
- Sync Google Calendar
- Run Garmin Sync
- Scan Finance Imports
- Generate a meal plan or grocery list
- Generate the housework week
- Run a full backup

Commands are grouped by module and respect feature flags. Commands that make changes require confirmation. The palette calls existing backend services rather than duplicating module logic.

## Global Search

Global search is built into the Command Palette. Open it with `Cmd+K` or `Ctrl+K`, then type at least two characters to search app data as well as commands.

Search results are grouped by module and include a title, type, status, date/context, and a route back to the relevant section. The backend searches local database records directly; it does not use AI, Elasticsearch, Algolia, or any external search service.

Current search coverage includes ActionItems, ReviewItems, Reminders, Insights, ScheduleRequests, ScheduleConflicts, TimeBlocks, Housework rooms/jobs/chunks/supplies, Finance accounts/transactions/imports/bills/debts/goals, Fitness plans/runs/lifts/templates, Garmin activities/VO2 max/steps, Assistant conversations, backups, system logs, audit logs, and key Settings shortcuts.

Sensitive fields are deliberately excluded from search results, including passwords, tokens, OAuth credentials, Garmin session JSON, encryption keys, environment values, raw finance file contents, raw Garmin JSON, and assistant debug context. Disabled modules are hidden from global search when their feature flags are disabled.

## Navigation Conventions

Frontend routes and navigation metadata live in `frontend/src/routes.ts`. New pages should add one route record with a stable path, label, module, icon, navigation group, breadcrumb label, and module key or feature flag when the page belongs to an optional module.

Desktop navigation, the mobile **More** sheet, breadcrumbs, command-palette navigation entries, and search-route validation should read from the route registry instead of hardcoded scattered labels. Disabled modules are hidden from navigation, but direct links still resolve to a clear disabled-module state rather than silently redirecting.

Use the existing route groups unless a new group is truly needed:

- Home: Today, Planner, Weekly Review, Review Queue.
- Life: Meals, Housework, Fitness, Finance.
- Intelligence: Insights, Assistant, Search.
- System: Reminders, Calendar, Settings, Backup/Restore, System.

Detail pages should preserve their existing URLs and add breadcrumb handling in the registry, for example finance import details, recipe details, housework room/job/photo details, fitness plan/workout details, backup/restore details, and assistant conversations.

## UI Conventions

Frontend screens should use the shared primitives in `frontend/src/components/ui` when practical:

- `PageHeader` for page titles, descriptions, primary actions, and secondary actions.
- `SectionCard` for white content panels with consistent padding, border, radius, and optional section actions.
- `Button` variants for primary, secondary, success, destructive, ghost, and icon-only actions.
- `StatusBadge`, `SeverityBadge`, and `CategoryBadge` for consistent status, severity, category, and sync labels.
- `EmptyState`, `LoadingState`, and `ErrorState` for predictable list and request states.
- `ConfirmDialog` for destructive or irreversible actions; the copy should state what changes, whether it can be undone, and whether a backup is created.
- `frontend/src/components/data` for list-heavy pages: `DataToolbar` for search/filter/sort controls, `DataTable` for desktop tables with mobile card fallback, `DataCardList` for scannable card lists, `PaginationControls` for bounded long lists, and `BulkActionBar` when a page supports multi-select actions.

Forms should keep visible labels above controls, use helper text for non-obvious fields, and reserve placeholders for examples. Disabled buttons should remain visibly disabled, and icon-only buttons must include an accessible label.

List-heavy pages should use consistent controls where practical:

- Put search, filters, and sort controls directly above the list they affect.
- Show status, severity, category, and source as badges rather than burying them in long text.
- Keep row actions visible and explicit, with destructive actions styled distinctly.
- Use pagination or bounded "recent" lists for long histories such as imports, logs, backups, Garmin activity, and audit events.
- On mobile, convert dense tables into cards with the title, date/status, key metadata, and actions visible without horizontal scrolling.
- Empty list states should explain what is missing and the next useful action.

Every data-loading page should show an explicit state instead of a blank card:

- `LoadingState` while backend data is still loading.
- `EmptyState` when the request succeeded but there is nothing to show, with a useful next action when available.
- `ErrorState` when a request fails, preserving the real error in friendly language.
- `RetryButton` when the user can safely retry the same request.
- `BackendUnavailableBanner` when the browser cannot reach the backend.
- `ModuleDisabledState` when a disabled module is reached through a direct link.

Frontend API errors should avoid raw stack traces or raw JSON payloads in normal user UI. Detailed backend diagnostics belong in System logs and developer views.

The Assistant Console is a guarded query and proposal surface. In its default deterministic mode, it summarizes local app data from Today, Weekly Review, Review Queue, ScheduleRequests, ScheduleConflicts, Reminders, Insights, Meals, Housework, Finance, Fitness/Garmin, Calendar, and System Health.

Assistant safety rules:

- It can read local app summaries.
- It can suggest changes as structured `AssistantProposal` records.
- It cannot write to the database unless you approve a proposal.
- Approved proposals execute through existing services.
- It cannot delete databases, backups, finance transactions, uploaded photos, disconnect integrations, restore backups, modify environment variables, run shell commands, scrape banks, send email, make payments, or transfer money.
- Proposal execution writes AuditLog entries and action logs.
- Invalid or failed proposals create SystemLog entries and ReviewItems.

Assistant proposals use structured JSON actions such as `create_action_item`, `create_schedule_request`, `create_reminder`, `generate_grocery_list`, `run_insights`, `run_garmin_sync`, and `run_backup`. The proposal validator checks allowed action types, required fields, feature flags, referenced objects, dates, and secret-like values before anything can be applied.

AI mode is optional and disabled by default. Deterministic mode and the Command Palette do not require OpenAI. To enable AI summaries/proposals later, set:

```bash
OPENAI_API_KEY=...
AI_ASSISTANT_MODEL=...
AI_ASSISTANT_ENABLED=false
```

Then enable the `ai_assistant_enabled` feature flag in the app. The Assistant context builder excludes secrets, tokens, credentials, and raw environment values. Finance and Garmin context is summarized by default rather than sending raw transaction lists or raw health JSON.

## PWA and Mobile Use

Life Assistant includes a Progressive Web App shell so the frontend can be installed from supported browsers. The PWA adds app metadata, icons, a standalone start URL at `/today`, an offline app shell, mobile navigation, and mobile layouts for the most-used surfaces: Today, Planner, Assistant, Review Queue, Reminders, Grocery List, Fitness/Garmin summaries, and System status.

To install on desktop, open the frontend in Chrome, Edge, or another PWA-capable browser and use the browser install button when it appears. On iPhone or iPad, open the site in Safari and use **Share > Add to Home Screen**. On Android, open the site in Chrome and use **Install app** or **Add to Home screen**. If the install prompt does not appear, make sure the frontend is served from `http://localhost:5173` in development or from a production build over a browser-supported origin.

Important local backend note:

- Installing the PWA installs the frontend shell, not the FastAPI backend.
- Full functionality requires the local backend to be running and reachable.
- On the same Mac, run the backend at `http://localhost:8000` and the frontend at `http://localhost:5173`.
- On a phone, the backend must be reachable on your local network or through a properly secured deployment.
- Do not expose the backend publicly without additional production hardening.

Offline behavior is intentionally conservative. The app shell and static assets can load when offline, and the UI shows an offline or backend-unavailable banner. Write actions are not silently queued; if the backend is unreachable, changes require reconnecting to the local backend. The service worker avoids broad API caching and does not intentionally cache raw finance transactions, raw Garmin JSON, OAuth tokens, secrets, or other sensitive API responses.

Mobile navigation uses bottom tabs for **Today**, **Planner**, **Assistant**, **Review**, and **More**. The **More** sheet links to Meals, Grocery List, Fitness, Garmin, Housework, Finance, Reminders, Insights, Settings, and System while respecting disabled modules. The mobile command button opens the same deterministic Command Palette used by `Cmd+K` / `Ctrl+K` on desktop.

Troubleshooting:

- If the install prompt is missing, verify the manifest is loading, the service worker is registered in a production build, and the browser supports installing PWAs from the current origin.
- If the app says the backend is unavailable, start the FastAPI server and confirm `GET http://localhost:8000/health` works.
- If you use the PWA from a phone, `localhost` refers to the phone, not the Mac. Use a local-network backend address only after you understand the security implications.
- If a new frontend build is available, the app may show an update prompt. Refresh to load the new app shell.

## Authentication and Local Network Access

Life Assistant now includes simple single-user authentication for safer phone or trusted-LAN use. Authentication stays local-first: passwords are hashed with PBKDF2-SHA256, session and refresh tokens are stored hashed on the backend, secrets are not placed in frontend code, and credentials/tokens are not intentionally logged.

How auth works:

1. On first run, the frontend shows a password setup screen before normal app data loads.
2. After setup, backend API routes require a bearer session token.
3. Access sessions are short-lived by default, and refresh sessions last longer.
4. Trusted devices can keep a longer refresh session.
5. Logout or Lock revokes the current session.
6. Sensitive actions require recent password re-entry, including restore, backup deletion, security setting changes, finance transaction deletion, deleting housework photos, clearing Garmin sessions, disconnecting Google Calendar, assistant debug/history deletion, and module resets.

Security settings live in **Settings > Security**:

- Change password
- Re-authenticate for sensitive actions
- View and revoke active sessions
- Review recent failed login attempts
- Enable or disable local network access
- Add allowed frontend origins such as `http://192.168.1.25:5173`

Local network access is disabled by default. To use the app from a phone on the same trusted network:

1. Set a local password in the setup/login flow.
2. Open **Settings > Security**.
3. Re-authenticate if asked.
4. Enable local network access.
5. Add the phone-facing frontend origin if needed.
6. Start the backend intentionally on your LAN, for example:

```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Then use the detected LAN URL shown in Settings, usually something like `http://192.168.x.x:8000`, and configure the frontend API URL for that backend when serving the frontend to the phone.

Security warnings:

- Do not expose this app to the public internet.
- Do not configure router port forwarding for it.
- Do not use wildcard CORS with authentication enabled.
- Do not commit `.env`, backups, OAuth tokens, Garmin session data, or SQLite databases.
- Local-network access assumes a trusted home network. It is not a replacement for production identity, TLS, firewall, and hosting hardening.

CORS is intentionally narrow. Default allowed origins are:

- `http://localhost:5173`
- `http://127.0.0.1:5173`

Additional local origins can be added from **Settings > Security**. Wildcard CORS is rejected while authentication is enabled.

If you get locked out, stop the backend first and make a database backup before touching anything. As a last-resort local recovery, open the SQLite database directly and disable or remove the `userauth` row, then restart the app and set a new password. Do this only on your own machine:

```bash
cd backend
cp life_assistant.db life_assistant.before-auth-reset.db
sqlite3 life_assistant.db "UPDATE userauth SET auth_enabled = 0;"
```

After recovery, immediately set a new password from the setup flow or Settings. Existing sessions can be revoked from **Settings > Security**.

## Railway Deployment

Railway deployment is supported as a production option for secure access outside your local network. Local development remains unchanged: `make setup`, `make dev`, SQLite, local folders, and LAN phone access still work.

Production architecture:

- Backend service: FastAPI
- Frontend service: React/Vite static app
- Database: Railway Postgres via `DATABASE_URL`
- Persistent files: Railway volume mounted to `/data/life-assistant`
- Optional future worker: reminders, Garmin sync, imports, and other scheduled jobs

Production must keep authentication enabled. The backend allows `/auth/setup` so you can create the first password, but protected app routes return `401` in production until auth is configured.

### Backend Service

Create a Railway project, add a Postgres service, then add a backend service from this repo.

Use `Dockerfile.backend` for the backend service. The container runs:

```bash
alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
```

Set these backend environment variables in Railway:

```env
APP_ENV=production
DATABASE_URL=${{ Postgres.DATABASE_URL }}
FRONTEND_PUBLIC_URL=https://your-frontend.up.railway.app
BACKEND_PUBLIC_URL=https://your-backend.up.railway.app
CORS_ALLOWED_ORIGINS=https://your-frontend.up.railway.app

LIFE_ASSISTANT_DATA_DIR=/data/life-assistant
FINANCE_IMPORT_DIR=/data/life-assistant/finance-imports
HOUSEWORK_PHOTO_DIR=/data/life-assistant/housework/photos
BACKUP_DIR=/data/life-assistant/backups
RECIPE_IMPORT_DIR=/data/life-assistant/recipe-imports

AUTH_TOKEN_SECRET=generate-a-long-random-secret
ENCRYPTION_KEY=generate-a-long-random-secret
CALENDAR_TOKEN_ENCRYPTION_KEY=generate-a-long-random-secret # optional if ENCRYPTION_KEY is stable, recommended for calendar tokens
AUTH_REQUIRED=true
LOCAL_FILE_WATCHER_ENABLED=false
FINANCE_FILE_WATCHER_ENABLED=false

GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
GOOGLE_REDIRECT_URI=https://your-backend.up.railway.app/calendar/google/callback

GARMIN_AUTH_STORAGE_MODE=encrypted_session
SCHEDULER_ENABLED=true
```

Mount a Railway volume to:

```text
/data/life-assistant
```

The backend creates these folders on startup:

- `/data/life-assistant/finance-imports/inbox`
- `/data/life-assistant/finance-imports/processing`
- `/data/life-assistant/finance-imports/archive`
- `/data/life-assistant/finance-imports/archive/duplicates`
- `/data/life-assistant/finance-imports/failed`
- `/data/life-assistant/housework/photos`
- `/data/life-assistant/housework/thumbnails`
- `/data/life-assistant/backups`
- `/data/life-assistant/recipe-imports`

Do not rely on Mac paths such as `~/Documents/LifeAssistant` in Railway. Production storage is env-driven and should stay under the mounted volume.

### Database and Migrations

Local development falls back to SQLite when `DATABASE_URL` is not set. Production should use Railway Postgres.

The Alembic config reads the same backend `DATABASE_URL` that the app uses. To run migrations manually from the backend container or Railway shell:

```bash
cd backend
alembic upgrade head
```

The backend Dockerfile runs migrations before starting Uvicorn. Keep a database backup before destructive migration work. The baseline Alembic migration creates the current SQLModel schema and is non-destructive on downgrade.

### Frontend Service

Create a second Railway service for the frontend and use `Dockerfile.frontend`.

Set:

```env
VITE_API_BASE_URL=https://your-backend.up.railway.app
```

Use the backend service's public Railway URL here. Do not use `*.railway.internal`; those addresses only work between Railway services and cannot be reached by a browser or phone.

The frontend build bakes this API URL into the static app. The included nginx config serves `dist/` with SPA fallback so `/today`, `/settings`, and other deep links refresh correctly.

After both services have Railway domains:

1. Set `BACKEND_PUBLIC_URL` to the backend domain.
2. Set `FRONTEND_PUBLIC_URL` to the frontend domain.
3. Set `CORS_ALLOWED_ORIGINS` to the frontend domain only.
4. Redeploy backend and frontend.
5. Open the frontend domain and create the first admin password.
6. Confirm `GET /core/health/production` on the backend returns `database_status: ok`, `storage_writable: true`, and `auth_enabled: true` after setup.

### Google Calendar on Railway

In Google Cloud Console, add the production redirect URI:

```text
https://your-backend.up.railway.app/calendar/google/callback
```

Set `GOOGLE_REDIRECT_URI` to the same value. The frontend can initiate Google connect from the deployed app; the OAuth callback lands on the backend.

### Production Finance Imports

The Mac folder watcher is local-only. Railway cannot watch your Downloads folder or open local Finder windows.

In production:

- Finance watcher is disabled by default.
- **Open Finance Inbox** is disabled.
- Use **Finance > Imports > Upload Finance File** to upload TD/Amex files.
- Choose TD Chequing, TD Infinite Visa, TD USD Visa, or American Express before uploading when the downloaded filename is generic. Use **Auto-detect / Not sure** only when you want aliases/parser hints to decide.
- Supported uploads are `.csv`, `.ofx`, `.qfx`, and `.pdf`.
- Uploaded files are stored under `FINANCE_IMPORT_DIR`, then processed through the existing import pipeline.

What does not work in production:

- Watching a local Mac folder
- Opening a local Finance Inbox folder from the web app
- Reading files directly from Mac Downloads
- Any banking website scraping or automated login

### Housework Photos and Local Files

Housework photos upload through the frontend and are stored under `HOUSEWORK_PHOTO_DIR`. Thumbnails are stored under the configured housework thumbnail folder inside the Railway volume. The app does not assume local Mac filesystem paths in production.

Backups are written under `BACKUP_DIR`. Railway volume backups are not offsite backups; they protect against app-level mistakes but not every platform/storage failure. JSON export remains downloadable. A future object-storage hook such as S3/R2/B2 can be added later, but no cloud object storage is implemented now.

### Schedulers and Workers

Start with one backend replica. Reminder checks, Garmin sync, and finance import jobs should not run in multiple replicas at the same time.

Use:

```env
SCHEDULER_ENABLED=true
```

for the single backend initially. If you later add more replicas or a worker service, disable scheduler jobs everywhere except one worker:

```env
SCHEDULER_ENABLED=false
```

The production health check warns if it can detect scheduler settings that look unsafe for multiple replicas.

### Railway Production Fix Checklist

Use this checklist when stabilizing or repairing an existing Railway deployment:

1. Add a Railway Postgres service.
2. Set backend `DATABASE_URL=${{ Postgres.DATABASE_URL }}`.
3. Add a backend Railway volume mounted at `/data/life-assistant`.
4. Set `LIFE_ASSISTANT_DATA_DIR=/data/life-assistant`.
5. Set `FINANCE_IMPORT_DIR`, `HOUSEWORK_PHOTO_DIR`, `BACKUP_DIR`, and `RECIPE_IMPORT_DIR` under `/data/life-assistant`.
6. Set `BACKEND_PUBLIC_URL` to the backend Railway domain.
7. Set `FRONTEND_PUBLIC_URL` to the frontend Railway domain.
8. Set `CORS_ALLOWED_ORIGINS` to the frontend Railway domain only.
9. Set `AUTH_REQUIRED=true` plus long random auth/encryption secrets.
10. Set `LOCAL_FILE_WATCHER_ENABLED=false` and `FINANCE_FILE_WATCHER_ENABLED=false`.
11. Set frontend `VITE_API_BASE_URL` to the backend public Railway domain, not the backend `.railway.internal` address.
12. Set `GOOGLE_REDIRECT_URI=BACKEND_PUBLIC_URL + /calendar/google/callback`.
13. Add the same Google redirect URI to the Google Cloud OAuth client.
14. Run or let the backend Dockerfile run `alembic upgrade head`.
15. Verify `GET /core/health/production`.
16. Upload a test finance file through the Finance Import Upload UI.
17. Upload a test housework photo.
18. Run a full backup and confirm it writes under the Railway volume.
19. Log in from a phone/PWA and confirm API calls use the production backend.

### Production Health and System Page

The backend exposes:

```text
GET /core/health/production
```

It returns deployment-safe status only:

- app env
- database status and database type
- storage base path and writable status
- auth enabled
- CORS configured
- scheduler enabled
- finance watcher enabled/disabled
- Google/Garmin configured flags
- Google redirect URI and redirect match status
- backup folder writable
- frontend/backend public URLs
- deployment warnings

It does not include secrets, tokens, passwords, OAuth tokens, Garmin sessions, or raw environment values.

The System page includes a **Production / Railway** card with the same status, plus warnings for missing Postgres, unwritable storage, production auth not configured, wildcard CORS, and scheduler concerns.

### Security Checklist

- Do not expose the backend without auth.
- Do not use wildcard CORS in production.
- Do not commit `.env`, Railway variables, backups, tokens, or SQLite databases.
- Do not put secrets in frontend env vars.
- Use long random values for token/encryption secrets.
- Configure Google OAuth redirect URI to the backend public URL.
- Keep Railway volume paths under `/data/life-assistant`.
- Run with one replica until scheduled work is moved to a dedicated worker.

## Frontend Setup

In a second terminal, from the project root:

```bash
cd frontend
npm install
npm run dev
```

The frontend uses `http://localhost:8000` by default. To point it somewhere else:

```bash
VITE_API_BASE_URL=http://localhost:8000 npm run dev
```

`VITE_API_URL` is still accepted as a fallback for older local env files, but new setup uses `VITE_API_BASE_URL`.

## Local Development Troubleshooting

Command not found: `uvicorn`

- Run `make setup`.
- Confirm `backend/.venv/bin/uvicorn` exists, or start through `make backend`.

Backend folder not found

- Run scripts from the repository root, not from `backend/` or `frontend/`.
- The expected folders are `backend/` and `frontend/`.

Frontend loads but API fails

- Confirm the backend is running with `make status`.
- Confirm `frontend/.env.local` has `VITE_API_BASE_URL=http://YOUR_MAC_IP:8000` for phone access.
- Restart the frontend after changing `.env.local`.
- Log in again if the session expired.

Phone says `localhost` is unavailable

- Use `make mobile-url` and open the LAN URL, not `localhost`.

Port already in use

- Run `./scripts/check-ports.sh`.
- Stop this app with `make stop`.
- Only use `./scripts/check-ports.sh --kill` if the listed PID is safe to stop.

Stale PID files

- Run `make stop`.
- If a process is already gone, the stop script removes its stale PID file.

Vite not reachable on network

- Start with `make dev`, which passes `--host 0.0.0.0`.
- Check macOS firewall and same-Wi-Fi status.

Backend auth or login loop

- Check `GET http://localhost:8000/auth/status`.
- If phone access is enabled, verify the frontend origin is allowed in Security settings.
- Do not solve CORS/login issues by enabling wildcard CORS.

macOS firewall

- Allow incoming connections for Python/uvicorn and Node/Vite when macOS prompts.
- Keep access limited to trusted networks.

## Production Smoke Checks And Demo Data

Use smoke checks after Railway deploys to verify the app is basically healthy without touching external APIs:

```text
GET /core/smoke
POST /core/smoke/run
```

The smoke run checks database reachability, production auth status, writable storage and backup folders, core tables, feature flags, Today Dashboard, Planner week data, Review Queue, reminder status, Google/Garmin configuration status, finance/housework storage paths, and the fitness placement chain. It returns safe status details only and does not include secrets.

The System page has a **Maintenance Overview** plus a **Smoke Tests** card. Maintenance Overview shows system review items, reminder hygiene, calendar cleanup, and fitness placement status so these checks do not clutter Today.

Optional demo data tools are available for testing screens with fake records:

```text
POST /core/demo-data/seed
POST /core/demo-data/clear
```

Demo data is never seeded automatically. Seeded rows are clearly marked with demo metadata or `[Demo]` titles. Clearing demo data creates a database backup first and deletes only demo-marked rows. In production, demo seed/clear requires explicit confirmation and remains hidden behind the advanced System UI.

## Development Checks

Backend tests:

```bash
cd backend
source .venv/bin/activate
pytest
```

Frontend build:

```bash
cd frontend
npm run build
```

Browser route smoke:

```bash
cd frontend
npm run test:smoke
```

The browser smoke command starts a disposable authenticated backend with a temp SQLite database and temp storage, builds the frontend against it, serves the app with Vite preview, logs in through the UI, and walks the routes declared in `frontend/src/routes.ts`. It fails on browser console errors, failed network requests, 5xx responses, or a blank app shell. Failure screenshots are saved under `.dev/smoke-failures/`.

Root shortcuts:

```bash
make smoke
make doctor
SKIP_SMOKE=1 make doctor
```
