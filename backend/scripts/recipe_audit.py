#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from sqlmodel import Session, SQLModel, create_engine, select


BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.meals.grocery import generate_grocery_list_from_meal_plan  # noqa: E402
from app.meals.importer import JsonLdParser, extract_recipe_json_ld, import_recipe_url, parse_recipe_json  # noqa: E402
from app.meals.robots_checker import fetch_robots, fetch_text, path_is_allowed  # noqa: E402
from app.models import (  # noqa: E402
    GroceryListItem,
    MealPlan,
    MealPlanEntry,
    PantryItem,
    Recipe,
    RecipeImportRaw,
    RecipeImportRun,
    RecipeIngredient,
    RecipeInstruction,
)


DEFAULT_URLS = [
    {
        "site": "NYT Cooking",
        "url": "https://cooking.nytimes.com/recipes/1018731-buttermilk-brined-roast-chicken",
        "note": "Login/paywall pattern; substitute candidate if blocked.",
    },
    {
        "site": "Bon Appetit",
        "url": "https://www.bonappetit.com/recipe/bas-best-chocolate-chip-cookies",
        "note": "Conde Nast JSON-LD pattern.",
    },
    {
        "site": "Serious Eats",
        "url": "https://www.seriouseats.com/the-best-chili-recipe",
        "note": "Dotdash/Meredith recipe page.",
    },
    {
        "site": "Smitten Kitchen",
        "url": "https://smittenkitchen.com/2019/02/chocolate-puddle-cakes/",
        "note": "WordPress recipe blog pattern.",
    },
    {
        "site": "Allrecipes",
        "url": "https://www.allrecipes.com/recipe/24074/alysias-basic-meat-lasagna/",
        "note": "Large mainstream recipe site.",
    },
    {
        "site": "BBC Good Food",
        "url": "https://www.bbcgoodfood.com/recipes/easy-chicken-curry",
        "note": "UK publisher with possible regional behavior.",
    },
    {
        "site": "King Arthur Baking",
        "url": "https://www.kingarthurbaking.com/recipes/banana-bread-recipe",
        "note": "Baking recipe and rich metadata.",
    },
    {
        "site": "Half Baked Harvest",
        "url": "https://www.halfbakedharvest.com/one-pan-chicken-zucchini-rice-pilaf/",
        "note": "Food blog recipe card plugin pattern.",
    },
    {
        "site": "America's Test Kitchen",
        "url": "https://www.americastestkitchen.com/recipes/14550-pan-seared-thick-cut-bone-in-pork-chops",
        "note": "Often paywalled/login-gated; substitute candidate if blocked.",
    },
    {
        "site": "Substack recipe blog",
        "url": "https://anewsletter.alisoneroman.com/p/dilly-bean-stew-with-cabbage-and-frizzled-onions",
        "note": "Substack-hosted cooking post.",
    },
]

SUBSTITUTES = [
    {
        "site": "Food52 substitute",
        "url": "https://food52.com/recipes/13722-marcella-hazan-s-tomato-sauce-with-onion-butter",
        "note": "Fallback for blocked NYT/ATK-style gated pages.",
    },
    {
        "site": "Simply Recipes substitute",
        "url": "https://www.simplyrecipes.com/recipes/banana_bread/",
        "note": "Fallback mainstream recipe site.",
    },
]


@dataclass
class UrlAuditResult:
    site: str
    url: str
    final_url: str | None = None
    note: str | None = None
    robots_checked: bool = False
    robots_allowed: bool = True
    path_allowed: bool = True
    skipped_for_robots: bool = False
    content_type: str | None = None
    json_ld_script_count: int = 0
    recipe_json_ld_present: bool = False
    recipe_json_ld_shape: str | None = None
    confidence_score: float | None = None
    status: str = "not_run"
    import_run_status: str | None = None
    recipe_id: int | None = None
    parsed_title: str | None = None
    ingredient_count: int = 0
    instruction_count: int = 0
    parsed_ingredient_count: int = 0
    parsed_instruction_count: int = 0
    error: str | None = None
    html_excerpt_path: str | None = None
    json_ld_path: str | None = None
    problems: list[str] = field(default_factory=list)


def compact_excerpt(html: str, *, max_chars: int = 900) -> str:
    lower = html.lower()
    anchor = lower.find("application/ld+json")
    if anchor < 0:
        anchor = lower.find("<main")
    if anchor < 0:
        anchor = lower.find("<body")
    if anchor < 0:
        anchor = 0
    start = max(0, anchor - 250)
    excerpt = html[start : start + max_chars]
    return re.sub(r"\s+", " ", excerpt).strip()


def stable_name(site: str, url: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", site.lower()).strip("-") or "site"
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:8]
    return f"{slug}-{digest}"


def json_ld_shape(value: Any) -> str:
    if isinstance(value, dict):
        keys = sorted(str(key) for key in value.keys())
        recipe_type = value.get("@type")
        return f"dict type={recipe_type!r} keys={keys[:12]}"
    if isinstance(value, list):
        return f"list len={len(value)}"
    return type(value).__name__


def count_json_ld_scripts(html: str) -> int:
    parser = JsonLdParser()
    parser.feed(html)
    return len(parser.scripts)


def fetch_and_parse(url_info: dict[str, str], session: Session, artifacts_dir: Path) -> UrlAuditResult:
    result = UrlAuditResult(site=url_info["site"], url=url_info["url"], note=url_info.get("note"))
    artifact_stem = stable_name(result.site, result.url)
    try:
        robots = fetch_robots(result.url)
        result.robots_checked = robots.checked
        result.robots_allowed = robots.allowed
        result.path_allowed = path_is_allowed(result.url, robots)
        if not result.robots_allowed or not result.path_allowed:
            result.skipped_for_robots = True
            result.status = "skipped"
            result.error = "robots.txt or blocked path does not allow this URL for the importer user agent."
            result.problems.append("blocked_by_robots")
            return result

        html, final_url, content_type = fetch_text(result.url, timeout=20)
        result.final_url = final_url
        result.content_type = content_type
        result.json_ld_script_count = count_json_ld_scripts(html)
        excerpt_path = artifacts_dir / f"{artifact_stem}.html-excerpt.txt"
        excerpt_path.write_text(compact_excerpt(html), encoding="utf-8")
        result.html_excerpt_path = str(excerpt_path)

        recipe_json = extract_recipe_json_ld(html)
        if recipe_json is not None:
            result.recipe_json_ld_present = True
            result.recipe_json_ld_shape = json_ld_shape(recipe_json)
            json_path = artifacts_dir / f"{artifact_stem}.recipe-jsonld.json"
            json_path.write_text(json.dumps(recipe_json, indent=2, sort_keys=True, default=str), encoding="utf-8")
            result.json_ld_path = str(json_path)
            parsed = parse_recipe_json(recipe_json, final_url)
            result.confidence_score = parsed["confidence_score"]
            result.parsed_title = parsed["title"]
            result.ingredient_count = len(parsed.get("ingredients") or [])
            result.instruction_count = len(parsed.get("instructions") or [])
            if result.confidence_score < 0.75:
                result.problems.append("below_confidence_threshold")
            if not result.instruction_count:
                result.problems.append("no_instructions_from_json_ld")
            if not result.ingredient_count:
                result.problems.append("no_ingredients_from_json_ld")
        else:
            result.recipe_json_ld_present = False
            result.problems.append("no_recipe_json_ld")

        run = import_recipe_url(session, result.url)
        result.import_run_status = run.status
        result.status = run.status
        result.recipe_id = run.recipe_id
        result.error = run.error_message
        if run.status == "needs_review":
            result.problems.append("routed_to_needs_review")
        if run.status == "failed":
            result.problems.append("import_failed")
        if run.recipe_id is not None:
            recipe = session.get(Recipe, run.recipe_id)
            if recipe is not None:
                result.parsed_title = recipe.title
                result.parsed_ingredient_count = len(session.exec(select(RecipeIngredient).where(RecipeIngredient.recipe_id == recipe.id)).all())
                result.parsed_instruction_count = len(session.exec(select(RecipeInstruction).where(RecipeInstruction.recipe_id == recipe.id)).all())
        else:
            raw = session.exec(select(RecipeImportRaw).where(RecipeImportRaw.import_run_id == run.id)).first()
            if raw is not None:
                try:
                    result.parsed_ingredient_count = len(json.loads(raw.parsed_ingredients_json or "[]"))
                    result.parsed_instruction_count = len(json.loads(raw.parsed_instructions_json or "[]"))
                except json.JSONDecodeError:
                    pass
    except Exception as exc:
        result.status = "error"
        result.error = str(exc)
        result.problems.append("audit_exception")
    return result


def substitute_blocked(results: list[UrlAuditResult], session: Session, artifacts_dir: Path, delay: float) -> list[UrlAuditResult]:
    final_results = list(results)
    blocked_indexes = [
        index
        for index, result in enumerate(final_results)
        if result.skipped_for_robots
        or "login" in (result.error or "").lower()
        or "not found" in (result.error or "").lower()
        or result.status == "failed"
        and "restricted" in (result.error or "").lower()
    ]
    substitutes_used = 0
    for index in blocked_indexes:
        if substitutes_used >= len(SUBSTITUTES):
            break
        substitute = SUBSTITUTES[substitutes_used]
        substitutes_used += 1
        time.sleep(delay)
        replacement = fetch_and_parse(substitute, session, artifacts_dir)
        replacement.note = f"Substituted for {final_results[index].site}: {replacement.note}"
        final_results[index] = replacement
    return final_results


def grocery_eval(session: Session, recipe_ids: list[int]) -> dict[str, Any]:
    usable_ids = [recipe_id for recipe_id in recipe_ids if session.get(Recipe, recipe_id) is not None][:3]
    if len(usable_ids) < 3:
        return {"status": "skipped", "reason": "Fewer than three imported recipes were available."}

    session.add(PantryItem(name="Kosher salt", normalized_name="kosher salt", unit=None, grocery_category="Spices & Seasonings", staple=True, active=True))
    plan = MealPlan(week_start_date=date.today() + timedelta(days=7), name="Recipe Import Audit Meal Plan", status="draft")
    session.add(plan)
    session.flush()
    for offset, recipe_id in enumerate(usable_ids):
        recipe = session.get(Recipe, recipe_id)
        servings = recipe.servings if recipe and recipe.servings else 1
        session.add(
            MealPlanEntry(
                meal_plan_id=plan.id,
                recipe_id=recipe_id,
                date=plan.week_start_date + timedelta(days=offset),
                meal_slot="dinner",
                servings_planned=servings,
            )
        )
    session.commit()
    grocery_list = generate_grocery_list_from_meal_plan(session, plan.id, remove_pantry_items=True)
    items = list(session.exec(select(GroceryListItem).where(GroceryListItem.grocery_list_id == grocery_list.id)).all())
    unit_groups: dict[str, set[str | None]] = {}
    duplicates: dict[str, list[str | None]] = {}
    for item in items:
        unit_groups.setdefault(item.normalized_ingredient_name, set()).add(item.unit)
    for name, units in unit_groups.items():
        if len(units) > 1:
            duplicates[name] = sorted(unit or "(none)" for unit in units)
    sample = [
        {
            "name": item.ingredient_name,
            "normalized_name": item.normalized_ingredient_name,
            "quantity": item.quantity,
            "unit": item.unit,
            "category": item.grocery_category,
            "pantry": item.already_in_pantry,
        }
        for item in items[:20]
    ]
    return {
        "status": "completed",
        "meal_plan_id": plan.id,
        "recipe_ids": usable_ids,
        "item_count": len(items),
        "multi_unit_normalized_names": duplicates,
        "sample_items": sample,
    }


def run_audit(args: argparse.Namespace) -> dict[str, Any]:
    output_dir = Path(args.output_dir).resolve()
    artifacts_dir = output_dir / "artifacts"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="life-assistant-recipe-audit-") as tmp:
        engine = create_engine(f"sqlite:///{Path(tmp) / 'audit.db'}", connect_args={"check_same_thread": False})
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            results = []
            for url_info in DEFAULT_URLS:
                results.append(fetch_and_parse(url_info, session, artifacts_dir))
                time.sleep(args.delay)
            if args.substitute_blocked:
                results = substitute_blocked(results, session, artifacts_dir, args.delay)
            imported_ids = [result.recipe_id for result in results if result.recipe_id is not None]
            eval_result = grocery_eval(session, imported_ids)
    payload = {
        "urls": [asdict(result) for result in results],
        "grocery_eval": eval_result,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    Path(args.json_out).write_text(json.dumps(payload, indent=2, sort_keys=True, default=str), encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit real-world recipe imports against the local deterministic importer.")
    parser.add_argument("--output-dir", default=".dev/recipe-audit")
    parser.add_argument("--json-out", default=".dev/recipe-audit/latest.json")
    parser.add_argument("--delay", type=float, default=1.5)
    parser.add_argument("--no-substitute-blocked", dest="substitute_blocked", action="store_false")
    parser.set_defaults(substitute_blocked=True)
    args = parser.parse_args()
    payload = run_audit(args)
    print(json.dumps(payload, indent=2, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
