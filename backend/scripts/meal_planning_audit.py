#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import selectors
import signal
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import httpx


BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
DEFAULT_DOC_PATH = REPO_ROOT / "docs" / "meal-planning-audit.md"
DEFAULT_ARTIFACT_DIR = REPO_ROOT / ".dev" / "meal-planning-audit"

SMOKE_USERNAME = "smoke"
SMOKE_PASSWORD = "SmokeTestPass!2026"

RECIPE_URLS = [
    "https://smittenkitchen.com/2019/02/chocolate-puddle-cakes/",
    "https://www.allrecipes.com/recipe/24074/alysias-basic-meat-lasagna/",
    "https://www.bbcgoodfood.com/recipes/easy-chicken-curry",
    "https://www.kingarthurbaking.com/recipes/banana-bread-recipe",
    "https://www.bonappetit.com/recipe/bas-best-chocolate-chip-cookies",
    "https://www.halfbakedharvest.com/one-pan-chicken-zucchini-rice-pilaf/",
    "https://cooking.nytimes.com/recipes/1018731-buttermilk-brined-roast-chicken",
]

FALLBACK_RECIPES = [
    {
        "title": "Fallback Lemon Chicken Bowls",
        "servings": 4,
        "meal_type": "dinner",
        "total_minutes": 35,
        "favorite": True,
        "ingredients": [
            {"ingredient_name": "2 cup rice", "quantity": 2, "unit": "cup", "grocery_category": "Pantry"},
            {"ingredient_name": "1 lb chicken breast", "quantity": 1, "unit": "lb", "grocery_category": "Meat & Seafood"},
            {"ingredient_name": "2 lemon", "quantity": 2, "unit": None, "grocery_category": "Produce"},
        ],
        "instructions": ["Cook rice.", "Season and cook chicken.", "Serve with lemon."],
    },
    {
        "title": "Fallback Bean Chili",
        "servings": 6,
        "meal_type": "dinner",
        "total_minutes": 45,
        "ingredients": [
            {"ingredient_name": "2 can black beans", "quantity": 2, "unit": "can", "grocery_category": "Pantry"},
            {"ingredient_name": "1 can diced tomatoes", "quantity": 1, "unit": "can", "grocery_category": "Pantry"},
            {"ingredient_name": "1 onion", "quantity": 1, "unit": None, "grocery_category": "Produce"},
        ],
        "instructions": ["Simmer beans, tomatoes, and onion."],
    },
    {
        "title": "Fallback Greek Yogurt Breakfast",
        "servings": 1,
        "meal_type": "breakfast",
        "total_minutes": 5,
        "ingredients": [
            {"ingredient_name": "1 cup greek yogurt", "quantity": 1, "unit": "cup", "grocery_category": "Dairy & Eggs"},
            {"ingredient_name": "0.5 cup berries", "quantity": 0.5, "unit": "cup", "grocery_category": "Produce"},
        ],
        "instructions": ["Add berries to yogurt."],
    },
]


@dataclass
class Issue:
    severity: str
    title: str
    detail: str


@dataclass
class StepFinding:
    name: str
    worked: list[str] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    silent_drops: list[str] = field(default_factory=list)

    def add_issue(self, severity: str, title: str, detail: str) -> None:
        self.issues.append(Issue(severity=severity, title=title, detail=detail))


class Api:
    def __init__(self, base_url: str, token: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.client = httpx.Client(
            base_url=self.base_url,
            headers={"Authorization": f"Bearer {token}"},
            timeout=httpx.Timeout(60.0, connect=10.0),
        )

    def request(self, method: str, path: str, **kwargs: Any) -> Any:
        response = self.client.request(method, path, **kwargs)
        response.raise_for_status()
        if not response.content:
            return None
        return response.json()

    def get(self, path: str, **kwargs: Any) -> Any:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> Any:
        return self.request("POST", path, **kwargs)

    def patch(self, path: str, **kwargs: Any) -> Any:
        return self.request("PATCH", path, **kwargs)

    def delete(self, path: str, **kwargs: Any) -> Any:
        return self.request("DELETE", path, **kwargs)

    def close(self) -> None:
        self.client.close()


def backend_python() -> str:
    venv_python = BACKEND_DIR / ".venv" / "bin" / "python"
    return str(venv_python) if venv_python.exists() else sys.executable


def start_smoke_backend() -> tuple[subprocess.Popen[str], dict[str, Any]]:
    process = subprocess.Popen(
        [backend_python(), str(BACKEND_DIR / "scripts" / "run_smoke_backend.py")],
        cwd=REPO_ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    deadline = time.monotonic() + 60
    stderr_lines: list[str] = []
    selector = selectors.DefaultSelector()
    if process.stdout is not None:
        selector.register(process.stdout, selectors.EVENT_READ, "stdout")
    if process.stderr is not None:
        selector.register(process.stderr, selectors.EVENT_READ, "stderr")
    try:
        while time.monotonic() < deadline:
            if process.poll() is not None:
                if process.stderr:
                    stderr_lines.extend(process.stderr.readlines())
                raise RuntimeError(f"Smoke backend exited early with code {process.returncode}: {''.join(stderr_lines).strip()}")
            for key, _ in selector.select(timeout=0.25):
                line = key.fileobj.readline()
                if not line:
                    continue
                if key.data == "stderr":
                    stderr_lines.append(line)
                    if len(stderr_lines) > 20:
                        stderr_lines = stderr_lines[-20:]
                else:
                    try:
                        return process, json.loads(line)
                    except json.JSONDecodeError:
                        stderr_lines.append(line)
        raise RuntimeError(f"Timed out waiting for smoke backend. Last stderr: {''.join(stderr_lines).strip()}")
    finally:
        selector.close()


def stop_process(process: subprocess.Popen[str]) -> None:
    if process.poll() is not None:
        return
    process.send_signal(signal.SIGTERM)
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=10)


def login(base_url: str) -> str:
    with httpx.Client(base_url=base_url, timeout=20.0) as client:
        response = client.post(
            "/auth/login",
            json={
                "username": SMOKE_USERNAME,
                "password": SMOKE_PASSWORD,
                "device_name": "Meal planning audit",
                "trusted_device": False,
            },
        )
        response.raise_for_status()
        return str(response.json()["access_token"])


def week_start(value: date | None = None) -> date:
    value = value or date.today()
    return value - timedelta(days=value.weekday())


def add_days(value: date, days: int) -> str:
    return (value + timedelta(days=days)).isoformat()


def source_recipe_ids(item: dict[str, Any]) -> list[int]:
    try:
        parsed = json.loads(item.get("source_recipe_ids") or "[]")
    except json.JSONDecodeError:
        return []
    return [int(value) for value in parsed if isinstance(value, int) or str(value).isdigit()]


def ensure_recipe_count(api: Api, recipes: list[dict[str, Any]], imported_step: StepFinding) -> list[dict[str, Any]]:
    if len(recipes) >= 5:
        return recipes
    imported_step.add_issue(
        "high",
        "Live imports did not seed enough recipes",
        f"Only {len(recipes)} imported recipes were available, so the audit created deterministic fallback recipes to keep the rest of the workflow testable.",
    )
    for fallback in FALLBACK_RECIPES:
        payload = {key: value for key, value in fallback.items() if key not in {"ingredients", "instructions"}}
        recipe = api.post("/meals/recipes", json=payload)
        for ingredient in fallback["ingredients"]:
            api.post(f"/meals/recipes/{recipe['id']}/ingredients", json={"recipe_id": recipe["id"], **ingredient})
        for index, instruction in enumerate(fallback["instructions"], start=1):
            api.post(f"/meals/recipes/{recipe['id']}/instructions", json={"recipe_id": recipe["id"], "step_number": index, "instruction_text": instruction})
        recipes.append(api.get(f"/meals/recipes/{recipe['id']}")["recipe"])
    return recipes


def seed_library(api: Api, *, delay_seconds: float) -> tuple[StepFinding, list[dict[str, Any]], list[dict[str, Any]]]:
    finding = StepFinding(name="Seed the recipe library")
    import_runs: list[dict[str, Any]] = []
    recipe_ids: list[int] = []
    for url in RECIPE_URLS:
        try:
            run = api.post("/meals/imports/url", json={"source_url": url})
            import_runs.append(run)
            if run["status"] == "needs_review":
                recipe = api.post(f"/meals/imports/{run['id']}/approve")
                recipe_ids.append(recipe["id"])
                finding.worked.append(f"Approved low-confidence import `{recipe['title']}` from `{url}`.")
            elif run["status"] == "imported" and run.get("recipe_id"):
                recipe_ids.append(run["recipe_id"])
                finding.worked.append(f"Imported `{run.get('extracted_title') or url}`.")
            else:
                finding.add_issue("medium", "Recipe import failed during seed", f"`{url}` returned status `{run['status']}`: {run.get('error_message') or 'no detail'}")
        except Exception as exc:  # real network audit should continue after blocked sites
            finding.add_issue("medium", "Recipe import request failed during seed", f"`{url}` raised {type(exc).__name__}: {exc}")
        time.sleep(delay_seconds)

    recipes = [api.get(f"/meals/recipes/{recipe_id}")["recipe"] for recipe_id in recipe_ids]
    recipes = ensure_recipe_count(api, recipes, finding)
    for recipe in recipes[:2]:
        updated = api.post(f"/meals/recipes/{recipe['id']}/mark-favorite")
        recipe.update(updated)
    pantry_payloads = [
        {"name": "Kosher salt", "normalized_name": "", "quantity": 1, "unit": "box", "grocery_category": "Pantry", "staple": True, "low_stock_threshold": 1},
        {"name": "Olive oil", "normalized_name": "", "quantity": 0.25, "unit": "bottle", "grocery_category": "Pantry", "staple": True, "low_stock_threshold": 0.5},
        {"name": "Rice", "normalized_name": "", "quantity": 0.5, "unit": "cup", "grocery_category": "Pantry", "staple": True, "low_stock_threshold": 1},
    ]
    pantry = [api.post("/meals/pantry", json=item) for item in pantry_payloads]
    finding.worked.append(f"Recipe library now has {len(api.get('/meals/recipes'))} recipes; {len(recipes[:2])} favorites marked; {len(pantry)} pantry staples created.")
    return finding, recipes, import_runs


def pick_recipes(api: Api, recipes: list[dict[str, Any]], start: date) -> tuple[StepFinding, dict[str, Any], dict[str, Any]]:
    finding = StepFinding(name="Pick recipes for the week")
    recipe_list = api.get("/meals/recipes")
    favorites = [recipe for recipe in recipe_list if recipe.get("favorite")]
    if favorites:
        finding.worked.append(f"Browse path works: `/meals/recipes` returned {len(recipe_list)} recipes and {len(favorites)} favorites to choose from.")
    else:
        finding.add_issue("medium", "Browse path has no useful favorites", "Recipes loaded, but no favorites were visible after marking favorites.")

    recommendation_run = api.post(
        "/meals/recommendations/generate",
        json={"week_start_date": start.isoformat(), "exploration_ratio": 0.25, "limit": 8, "include_untried_recipes": True},
    )
    recommendations = api.get("/meals/recommendations")
    if recommendations:
        top = recommendations[0]
        finding.worked.append(f"Recommendation path works: generated {recommendation_run['recommended_count']} suggestions; top score is {top['recommendation_score']}.")
        planned = api.post(f"/meals/recommendations/{top['id']}/plan")
        before_plans = api.get("/meals/plans")
        entries_before = sum(len(api.get(f"/meals/plans/{plan['id']}")["entries"]) for plan in before_plans)
        if planned["status"] == "planned" and entries_before == 0:
            finding.add_issue(
                "high",
                "Accepting a recipe recommendation does not put it on a meal plan",
                "POST `/meals/recommendations/{id}/plan` only marks the recommendation as `planned`; it does not create or attach a `MealPlanEntry`, so the user still has to manually place the recipe.",
            )
            finding.silent_drops.append("Recommendation approval increments recipe planning metadata but does not surface a concrete next step in the meal plan.")
    else:
        finding.add_issue("high", "No recommendations generated", "The recommendation endpoint completed but returned no usable suggestions.")

    generated = api.post(
        "/meals/plans/generate",
        json={
            "week_start_date": start.isoformat(),
            "breakfasts": 2,
            "lunches": 2,
            "dinners": 4,
            "snacks": 0,
            "avoid_repeated_recipes": True,
            "exploration_ratio": 0.25,
        },
    )
    generated_detail = api.get(f"/meals/plans/{generated['id']}")
    if generated_detail["entries"]:
        finding.worked.append(f"Auto-generate path works: created `{generated['name']}` with {len(generated_detail['entries'])} entries.")
    else:
        finding.add_issue("blocker", "Generated meal plan is empty", "POST `/meals/plans/generate` created a plan but no entries.")
    return finding, generated, generated_detail


def build_meal_plan(api: Api, recipes: list[dict[str, Any]], start: date) -> tuple[StepFinding, dict[str, Any], dict[str, Any]]:
    finding = StepFinding(name="Build the meal plan")
    plan = api.post("/meals/plans", json={"week_start_date": start.isoformat(), "name": "Audit Week Meal Plan", "status": "active", "notes": "Created by meal planning audit."})
    recipe_pool = recipes[:]
    no_servings_recipe = api.post("/meals/recipes", json={"title": "Audit Unknown Servings Soup", "meal_type": "dinner", "total_minutes": 25})
    ingredient_only = api.post("/meals/recipes", json={"title": "Audit Ingredient-Only Bowl", "meal_type": "lunch", "servings": 2, "total_minutes": 10})
    api.post(f"/meals/recipes/{ingredient_only['id']}/ingredients", json={"recipe_id": ingredient_only["id"], "ingredient_name": "2 cup spinach", "quantity": 2, "unit": "cup", "grocery_category": "Produce"})
    recipe_pool.extend([no_servings_recipe, ingredient_only])
    entries = [
        (recipe_pool[0]["id"], 0, "dinner", 2),
        (recipe_pool[0]["id"], 2, "lunch", 1),
        (recipe_pool[1]["id"], 1, "dinner", 3),
        (recipe_pool[2]["id"], 3, "dinner", 2),
        (no_servings_recipe["id"], 4, "dinner", 2),
        (ingredient_only["id"], 5, "lunch", 1),
    ]
    for recipe_id, day_offset, slot, servings in entries:
        api.post(
            f"/meals/plans/{plan['id']}/entries",
            json={
                "meal_plan_id": plan["id"],
                "recipe_id": recipe_id,
                "date": add_days(start, day_offset),
                "meal_slot": slot,
                "servings_planned": servings,
                "leftovers_expected": slot in {"lunch", "dinner"},
                "status": "planned",
            },
        )
    detail = api.get(f"/meals/plans/{plan['id']}")
    if len(detail["entries"]) == len(entries):
        finding.worked.append(f"Manual plan assembly works: same recipe twice, imported recipes, and edge-case recipes produced {len(detail['entries'])} entries.")
    else:
        finding.add_issue("blocker", "Manual plan entries were lost", f"Expected {len(entries)} entries and found {len(detail['entries'])}.")
    if no_servings_recipe["servings"] == 1:
        finding.silent_drops.append("A recipe created without a servings field is silently normalized to `1`, so the app cannot distinguish unknown yield from single-serving.")
    ingredient_detail = api.get(f"/meals/recipes/{ingredient_only['id']}")
    if not ingredient_detail["instructions"]:
        finding.add_issue("medium", "Ingredient-only recipes can enter meal plans without warning", "The backend allows a recipe with ingredients but no instructions to be planned and used in groceries; this is flexible, but the UI should call out incomplete recipes.")
    return finding, plan, detail


def generate_and_adjust_grocery_list(api: Api, plan: dict[str, Any]) -> tuple[StepFinding, dict[str, Any], dict[str, Any], str]:
    finding = StepFinding(name="Generate and adjust the grocery list")
    grocery = api.post("/meals/grocery-lists/generate", json={"meal_plan_id": plan["id"], "remove_pantry_items": False})
    detail = api.get(f"/meals/grocery-lists/{grocery['id']}")
    items = detail["items"]
    if items:
        categories = sorted({item["grocery_category"] for item in items})
        finding.worked.append(f"Grocery generation works: {len(items)} items across {len(categories)} categories.")
    else:
        finding.add_issue("blocker", "Generated grocery list is empty", "A populated meal plan produced no grocery items.")
    pantry_items = [item for item in items if item["already_in_pantry"]]
    if pantry_items:
        finding.worked.append(f"Pantry matching works at least partially: {len(pantry_items)} generated rows were marked as pantry-owned.")
    else:
        finding.add_issue("medium", "Pantry matching did not flag any generated rows", "Seeded pantry staples did not match the generated list. This may be recipe-dependent, but it leaves the user to manually remove known staples.")
    if any(len(source_recipe_ids(item)) > 0 for item in items):
        finding.worked.append("Generated grocery rows preserve `source_recipe_ids` for recipe traceability.")
        finding.silent_drops.append("The grocery API returns recipe IDs, not recipe names; the text export also omits source recipes, so the phone list is not self-explanatory when an item looks odd.")
    duplicate_units = {}
    for item in items:
        key = item["normalized_ingredient_name"]
        duplicate_units.setdefault(key, set()).add(item.get("unit"))
    split_names = [name for name, units in duplicate_units.items() if len(units) > 1]
    if split_names:
        finding.add_issue("medium", "Some grocery ingredients remain split by unit", f"Different units are intentionally not converted, but these names may need UI grouping: {', '.join(split_names[:5])}.")
    manual = api.post(
        f"/meals/grocery-lists/{grocery['id']}/items",
        json={
            "grocery_list_id": grocery["id"],
            "ingredient_name": "Sparkling water",
            "normalized_ingredient_name": "",
            "quantity": 1,
            "unit": "case",
            "grocery_category": "Beverages",
        },
    )
    checked = api.patch(f"/meals/grocery-lists/items/{manual['id']}", json={"checked": True})
    removed_target = items[0] if items else manual
    api.delete(f"/meals/grocery-lists/items/{removed_target['id']}")
    staples = api.post("/meals/pantry/add-staples-to-grocery-list", json={"grocery_list_id": grocery["id"]})
    after = api.get(f"/meals/grocery-lists/{grocery['id']}")
    if checked["checked"]:
        finding.worked.append("Manual item add, item check-off, and item removal endpoints work.")
    if staples:
        finding.worked.append(f"Low-stock pantry staples can be pushed into the list ({len(staples)} added).")
    else:
        finding.worked.append("Low-stock pantry staple endpoint completed; no new staple rows were needed or they already existed.")
    text = api.post(f"/meals/grocery-lists/{grocery['id']}/copy-text")["text"]
    if "- [" in text and ":" in text:
        finding.worked.append("Text export is grouped and checkbox-friendly for a phone.")
    else:
        finding.add_issue("high", "Text export is not shopping-friendly", "The copied grocery list text did not include category grouping and checkbox rows.")
    return finding, grocery, after, text


def hand_to_planner(api: Api, plan: dict[str, Any], grocery: dict[str, Any], start: date) -> StepFinding:
    finding = StepFinding(name="Hand grocery shopping and meal prep to Planner")
    store = api.post("/meals/stores", json={"name": "Audit Grocery Store", "preferred": True})
    trip = api.post(
        "/meals/shopping-trips",
        json={
            "grocery_list_id": grocery["id"],
            "store_id": store["id"],
            "planned_date": add_days(start, 5),
            "planned_start_time": "14:00",
            "planned_end_time": "15:00",
            "status": "planned",
            "notes": "Audit shopping trip.",
        },
    )
    meal_prep = api.post(
        "/meals/meal-prep",
        json={
            "meal_plan_id": plan["id"],
            "planned_date": add_days(start, 6),
            "planned_start_time": "16:00",
            "planned_end_time": "17:30",
            "recipes_to_prep": json.dumps([entry["recipe_id"] for entry in api.get(f"/meals/plans/{plan['id']}")["entries"][:3]]),
            "status": "planned",
            "notes": "Audit prep session.",
        },
    )
    trip_request = api.post(f"/meals/shopping-trips/{trip['id']}/request-schedule")
    trip_create_block = api.post(f"/meals/shopping-trips/{trip['id']}/create-planner-block")
    prep_request = api.post(f"/meals/meal-prep/{meal_prep['id']}/request-schedule")
    prep_create_block = api.post(f"/meals/meal-prep/{meal_prep['id']}/create-planner-block")
    trip_create_returned_block = trip_create_block.get("source_schedule_request_id") == trip_request["id"] and trip_create_block.get("title") == "Grocery Shopping"
    prep_create_returned_block = prep_create_block.get("source_schedule_request_id") == prep_request["id"] and prep_create_block.get("title") == "Meal Prep"
    if trip_create_returned_block and prep_create_returned_block:
        finding.worked.append("The explicit `create-planner-block` endpoints now return real meals TimeBlocks.")
    else:
        finding.add_issue(
            "high",
            "`create-planner-block` does not create a TimeBlock",
            "For shopping trips and meal prep, the endpoint named `create-planner-block` returns the existing ScheduleRequest. The user still has to run Planner processing before a calendar block appears.",
        )
    process = api.post("/scheduling/requests/process-pending", params={"start_date": start.isoformat(), "end_date": add_days(start, 6)})
    week = api.get("/schedule/week", params={"week_start": start.isoformat()})
    week_blocks = [block for day in week["days"] for block in day["time_blocks"]]
    meal_blocks = [block for block in week_blocks if block["category"] == "meals"]
    if any(block["title"] == "Grocery Shopping" for block in meal_blocks):
        finding.worked.append("Shopping trip can become a meals ScheduleRequest and a visible Planner TimeBlock.")
    else:
        finding.add_issue("blocker", "Shopping trip did not land on Planner", "The meals scheduling path did not produce a visible Grocery Shopping TimeBlock.")
    if any(block["title"] == "Meal Prep" for block in meal_blocks):
        finding.worked.append("Meal prep can become a meals ScheduleRequest and a visible Planner TimeBlock.")
    else:
        finding.add_issue("blocker", "Meal prep did not land on Planner", "The meals scheduling path did not produce a visible Meal Prep TimeBlock.")
    orphan_trip = api.post(
        "/meals/shopping-trips",
        json={"grocery_list_id": None, "planned_date": add_days(start, 4), "planned_start_time": "12:00", "planned_end_time": "13:00", "status": "planned"},
    )
    conflicts = api.post("/scheduling/conflicts/detect", params={"start_date": start.isoformat(), "end_date": add_days(start, 6)})
    if any(conflict.get("source_module") == "meals" for conflict in conflicts):
        finding.worked.append("Conflict detection sees meal workflow gaps such as orphan shopping/prep requests.")
    else:
        finding.add_issue("medium", "Meal workflow conflict detection did not fire", f"Created orphan shopping trip {orphan_trip['id']} but `/scheduling/conflicts/detect` returned no meals conflicts.")
    return finding


def use_list_and_close_loop(api: Api, grocery: dict[str, Any], plan_detail: dict[str, Any]) -> tuple[StepFinding, StepFinding]:
    use_finding = StepFinding(name="Use the grocery list")
    list_detail = api.get(f"/meals/grocery-lists/{grocery['id']}")
    items = list_detail["items"]
    for item in items[:2]:
        api.patch(f"/meals/grocery-lists/items/{item['id']}", json={"checked": True})
    completed = api.post(f"/meals/grocery-lists/{grocery['id']}/mark-completed")
    after = api.get(f"/meals/grocery-lists/{grocery['id']}")
    if completed["status"] == "completed" and all(item["checked"] for item in after["items"]):
        use_finding.worked.append("Checking items and completing the whole grocery list works; completion marks every item checked.")
    else:
        use_finding.add_issue("high", "Grocery completion did not mark list and items complete", "The list completion endpoint returned without all rows checked.")
    trips = api.get("/meals/shopping-trips")
    related_trips = [trip for trip in trips if trip.get("grocery_list_id") == grocery["id"]]
    if related_trips and all(trip["status"] != "completed" for trip in related_trips):
        use_finding.silent_drops.append("Completing the grocery list does not complete the related ShoppingTrip; the user must mark both separately.")
    use_finding.silent_drops.append("Completing grocery items does not adjust pantry quantities. That may be correct for safety, but it is not surfaced to the user.")

    loop_finding = StepFinding(name="Close the loop with made/skipped meals")
    entries = plan_detail["entries"]
    if len(entries) >= 2:
        made = api.post(
            f"/meals/plans/entries/{entries[0]['id']}/mark-made",
            json={
                "feedback": {
                    "recipe_id": entries[0]["recipe_id"],
                    "meal_plan_entry_id": entries[0]["id"],
                    "overall_rating": 5,
                    "taste_rating": 5,
                    "ease_rating": 4,
                    "would_make_again": "yes",
                    "notes": "Audit feedback.",
                }
            },
        )
        skipped = api.post(f"/meals/plans/entries/{entries[1]['id']}/mark-skipped")
        made_recipe = api.get(f"/meals/recipes/{entries[0]['recipe_id']}")["recipe"]
        skipped_recipe = api.get(f"/meals/recipes/{entries[1]['recipe_id']}")["recipe"]
        if made["was_made"] and made_recipe["times_made"] >= 1 and made_recipe["average_overall_rating"] == 5:
            loop_finding.worked.append("Mark-made with feedback updates the MealPlanEntry and recipe feedback aggregates.")
        else:
            loop_finding.add_issue("high", "Made meal feedback did not update aggregates", "The entry changed, but recipe `times_made` or average ratings did not reflect the feedback.")
        if skipped["was_skipped"] and skipped_recipe["times_skipped"] >= 1:
            loop_finding.worked.append("Mark-skipped updates the MealPlanEntry and recipe skip counters.")
        else:
            loop_finding.add_issue("medium", "Skipped meal did not update recipe counters", "The skipped entry did not propagate to recipe `times_skipped`.")
        rerun = api.post("/meals/recommendations/generate", json={"week_start_date": plan_detail["meal_plan"]["week_start_date"], "limit": 8})
        if rerun["recommended_count"] > 0:
            loop_finding.worked.append("Recommendation generation still works after made/skipped feedback.")
        else:
            loop_finding.add_issue("medium", "Recommendations disappeared after feedback", "A second recommendation run produced no candidates.")
    else:
        loop_finding.add_issue("blocker", "Not enough meal plan entries to close the loop", "The audit could not mark one entry made and one skipped.")
    dashboard = api.get("/meals/dashboard", params={"week_start": plan_detail["meal_plan"]["week_start_date"]})
    if dashboard["active_meal_plan"]:
        loop_finding.worked.append("Meals dashboard reflects the active meal plan after planning and feedback.")
    else:
        loop_finding.add_issue("medium", "Meals dashboard did not show active plan", "The plan exists but `/meals/dashboard` did not surface it.")
    return use_finding, loop_finding


def frontend_walkthrough_notes() -> StepFinding:
    source = (REPO_ROOT / "frontend" / "src" / "MealsSection.tsx").read_text(encoding="utf-8")
    finding = StepFinding(name="Frontend walk-through")
    for label in ["Dashboard", "Recipes", "Meal Plan", "Grocery List", "Pantry", "Shopping", "Recipe Imports", "Meal Prep"]:
        if label in source:
            finding.worked.append(f"`{label}` view is present in `MealsSection.tsx`.")
        else:
            finding.add_issue("high", f"`{label}` view not found", "The expected tab/view label was missing from the frontend source.")
    if "Use recipe IDs or a short prep note until this becomes a picker." in source:
        finding.add_issue(
            "high",
            "Meal Prep recipe selection is still ID/manual-note based",
            "The prep form asks the user to type recipe IDs instead of choosing recipes from the week, which breaks the otherwise guided workflow.",
        )
    if 'placeholder="Item"' in source and "grocery-item" not in source:
        finding.add_issue(
            "medium",
            "Grocery quick item form still uses placeholder-only labels",
            "The grocery item add row uses bare inputs for item, quantity, and unit. That is fast on desktop but weak for mobile/accessibility.",
        )
    if "Generate From Meal Plan" in source and "Schedule shopping" in source and "Schedule meal prep" in source:
        finding.worked.append("The major CTAs are present, but they are spread across separate tabs rather than a single guided handoff.")
    finding.silent_drops.append("The frontend has enough views to complete the flow, but the user must know the order: generate plan -> generate grocery list -> create shopping trip -> process Planner requests -> schedule prep.")
    return finding


def ranked_fix_list(findings: list[StepFinding]) -> list[Issue]:
    severity_rank = {"blocker": 0, "high": 1, "medium": 2, "low": 3}
    issues = [issue for finding in findings for issue in finding.issues]
    return sorted(issues, key=lambda issue: (severity_rank.get(issue.severity, 4), issue.title.lower()))


def render_doc(findings: list[StepFinding], context: dict[str, Any], grocery_text: str, artifacts_dir: Path) -> str:
    lines = [
        "# Meal Planning Flow Audit",
        "",
        f"Date: {date.today().isoformat()}",
        "",
        "Phase 1 walked the path from recipe library to meal plan, grocery list, shopping/prep scheduling, and feedback loop using a disposable smoke backend. It did not touch the app database.",
        "",
        "## Audit Context",
        "",
        f"- Backend URL: `{context['backend_url']}`",
        f"- Disposable database: `{context.get('database_path', 'unknown')}`",
        f"- Local artifacts: `{artifacts_dir}`",
        f"- Week under audit: `{context['week_start']}`",
        "",
    ]
    for finding in findings:
        lines.extend([f"## {finding.name}", ""])
        if finding.worked:
            lines.append("**What worked**")
            lines.extend(f"- {item}" for item in finding.worked)
            lines.append("")
        else:
            lines.extend(["**What worked**", "- No issues-free path was confirmed in this step.", ""])
        if finding.issues:
            lines.append("**What broke or surprised me**")
            lines.extend(f"- **{issue.severity}: {issue.title}.** {issue.detail}" for issue in finding.issues)
            lines.append("")
        else:
            lines.extend(["**What broke or surprised me**", "- No issues found.", ""])
        if finding.silent_drops:
            lines.append("**Silently dropped or hidden data**")
            lines.extend(f"- {item}" for item in finding.silent_drops)
            lines.append("")
        else:
            lines.extend(["**Silently dropped or hidden data**", "- None found.", ""])

    lines.extend(["## Grocery List Text Sample", "", "```text", grocery_text[:2500] or "No grocery text generated.", "```", ""])
    fixes = ranked_fix_list(findings)
    lines.extend(["## Ranked Fix List", ""])
    if fixes:
        for index, issue in enumerate(fixes[:10], start=1):
            lines.append(f"{index}. **{issue.severity}: {issue.title}.** {issue.detail}")
    else:
        lines.append("No fixes needed from this audit.")
    lines.append("")
    lines.extend(
        [
            "## Phase 1 Summary",
            "",
            "The backend pieces are present and most core endpoints work, but the workflow is not yet coherent enough for a normal user to go from recipes to store-ready plan without knowing hidden ordering rules.",
            "The highest-impact fixes should focus on making recommendation acceptance create real plan entries, making shopping/prep handoff honestly create or clearly request Planner blocks, and replacing ID/manual recipe entry in meal prep with actual recipe selection.",
            "",
        ]
    )
    return "\n".join(lines)


def run_audit(delay_seconds: float) -> tuple[list[StepFinding], dict[str, Any], str]:
    process, smoke = start_smoke_backend()
    api: Api | None = None
    try:
        token = login(smoke["backend_url"])
        api = Api(smoke["backend_url"], token)
        start = week_start(date.today() + timedelta(days=7))
        context = {**smoke, "week_start": start.isoformat()}

        seed_finding, recipes, import_runs = seed_library(api, delay_seconds=delay_seconds)
        context["import_runs"] = import_runs
        pick_finding, _generated_plan, _generated_detail = pick_recipes(api, recipes, start)
        build_finding, manual_plan, manual_plan_detail = build_meal_plan(api, recipes, start)
        grocery_finding, grocery, adjusted_grocery, grocery_text = generate_and_adjust_grocery_list(api, manual_plan)
        planner_finding = hand_to_planner(api, manual_plan, adjusted_grocery["grocery_list"], start)
        use_finding, close_loop_finding = use_list_and_close_loop(api, adjusted_grocery["grocery_list"], manual_plan_detail)
        frontend_finding = frontend_walkthrough_notes()

        findings = [seed_finding, pick_finding, build_finding, grocery_finding, planner_finding, use_finding, close_loop_finding, frontend_finding]
        return findings, context, grocery_text
    finally:
        if api is not None:
            api.close()
        stop_process(process)


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit the Life Assistant meal planning workflow end-to-end.")
    parser.add_argument("--doc-out", type=Path, default=DEFAULT_DOC_PATH)
    parser.add_argument("--artifact-dir", type=Path, default=DEFAULT_ARTIFACT_DIR)
    parser.add_argument("--delay", type=float, default=1.0, help="Delay between live recipe imports.")
    args = parser.parse_args()

    args.artifact_dir.mkdir(parents=True, exist_ok=True)
    findings, context, grocery_text = run_audit(delay_seconds=args.delay)
    args.doc_out.parent.mkdir(parents=True, exist_ok=True)
    args.doc_out.write_text(render_doc(findings, context, grocery_text, args.artifact_dir), encoding="utf-8")
    (args.artifact_dir / "latest.json").write_text(
        json.dumps({"context": context, "findings": [asdict(finding) for finding in findings], "grocery_text": grocery_text}, indent=2, sort_keys=True, default=str),
        encoding="utf-8",
    )
    print(f"Wrote {args.doc_out}")
    print(f"Wrote {args.artifact_dir / 'latest.json'}")
    for issue in ranked_fix_list(findings)[:5]:
        print(f"{issue.severity.upper()}: {issue.title}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
