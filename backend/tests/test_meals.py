from __future__ import annotations

import socket
from collections.abc import Generator
from datetime import date, time, timedelta
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.database import get_session
from app.main import app, seed_default_finance_import_data, seed_default_schedule_data
from app.meals.article_recipe_parser import parse_article_recipe
from app.meals.meal_type_classifier import infer_meal_type
from app.meals.robots_checker import RobotsResult, block_private_target, normalize_source_url
from app.meals.recipe_discovery import is_obvious_non_recipe_url, sitemap_is_likely_recipe_catalog
from app.meals.recipe_dedupe import find_likely_duplicate_recipe, normalize_title, record_possible_duplicate_recipe
from app.meals.importer import create_recipe_from_parsed, fetch_url
from app.meals.meal_planning import generate_simple_meal_plan, meal_entry_swap_options, pick_recipe
from app.meals.nutrition_review import generate_weekly_review
from app.meals.pantry import expiring_ingredient_names
from app.meals.recipe_recommendations import recipe_ingredient_names_by_recipe, score_recipe
from app.meals.sitemap_parser import parse_sitemap_xml
from app.meals.seed import seed_default_meals_data
from app.meals.normalization import format_grocery_quantity, parse_ingredient_line, round_grocery_quantity
from app.meals.recipe_images import GeneratedRecipeImage
from app.models import MealPlan, MealPlanEntry, MealPlanGenerateRequest, PantryItem, Recipe, RecipeImportRun, RecipeIngredient, RecipePossibleDuplicate, ReviewItem, UserProfile


FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        seed_default_schedule_data(session)
        seed_default_finance_import_data(session)
        seed_default_meals_data(session)

    def get_test_session() -> Generator[Session, None, None]:
        with Session(test_engine) as session:
            yield session

    app.dependency_overrides[get_session] = get_test_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        yield session


def add_test_recipe(
    session: Session,
    title: str,
    *,
    source_url: str | None = None,
    source_domain: str | None = None,
    meal_type: str = "dinner",
    favorite: bool = False,
) -> Recipe:
    recipe = Recipe(
        title=title,
        servings=4,
        source_type="manual",
        source_url=source_url,
        canonical_url=source_url,
        source_domain=source_domain,
        meal_type=meal_type,
        favorite=favorite,
        active=True,
    )
    session.add(recipe)
    session.commit()
    session.refresh(recipe)
    return recipe


@pytest.mark.parametrize(
    ("title", "ingredients", "tags", "expected"),
    [
        ("Overnight Oats with Berries", ["1 cup oats"], set(), "breakfast"),
        ("Banana Oatmeal", ["rolled oats"], set(), "breakfast"),
        ("Blueberry Pancakes", ["flour"], set(), "breakfast"),
        ("Whole Wheat Waffles", ["flour"], set(), "breakfast"),
        ("Greek Yogurt Bowl", ["yogurt"], set(), "breakfast"),
        ("Granola Parfait", ["granola"], set(), "breakfast"),
        ("Green Smoothie", ["spinach"], set(), "breakfast"),
        ("Spinach Omelette", ["eggs"], set(), "breakfast"),
        ("Veggie Frittata", ["eggs"], set(), "breakfast"),
        ("Everything Bagel", ["bagel"], set(), "breakfast"),
        ("Chia Pudding", ["chia seeds"], set(), "breakfast"),
        ("French Toast", ["bread"], set(), "breakfast"),
        ("Breakfast Burrito", ["tortilla"], set(), "breakfast"),
        ("Hash Brown Scramble", ["potatoes"], set(), "breakfast"),
        ("Chocolate Chip Muffins", ["flour"], set(), "breakfast"),
        ("Turkey Sandwich", ["turkey"], set(), "lunch"),
        ("Chicken Caesar Wrap", ["tortilla"], set(), "lunch"),
        ("Falafel Pita", ["chickpeas"], set(), "lunch"),
        ("Mediterranean Grain Bowl", ["quinoa"], set(), "lunch"),
        ("Tuna Pasta Salad", ["pasta"], set(), "lunch"),
        ("Mason Jar Noodle Salad", ["noodles"], set(), "lunch"),
        ("Protein Bar", ["dates"], set(), "snack"),
        ("Energy Bites", ["peanut butter"], set(), "snack"),
        ("White Bean Dip", ["beans"], set(), "snack"),
        ("Trail Mix", ["nuts"], set(), "snack"),
        ("Chicken Rice Bowl", ["chicken"], {"high protein"}, "dinner"),
        ("Eggplant Parmesan", ["eggplant"], set(), "dinner"),
        ("Breakfast Hummus Toast", ["hummus"], set(), "breakfast"),
    ],
)
def test_infer_meal_type(title: str, ingredients: list[str], tags: set[str], expected: str) -> None:
    assert infer_meal_type(title, ingredients, tags) == expected


def test_imported_recipe_default_dinner_is_reclassified(db_session: Session) -> None:
    recipe = create_recipe_from_parsed(
        db_session,
        {
            "title": "Peanut Butter Overnight Oats",
            "source_url": "https://example.com/oats",
            "canonical_url": "https://example.com/oats",
            "source_domain": "example.com",
            "source_site_name": "Example",
            "servings": 2,
            "meal_type": "dinner",
            "meal_type_source": "none",
            "ingredients": ["1 cup rolled oats", "1 cup yogurt"],
            "instructions": ["Stir together and chill."],
            "nutrition": {},
            "tags": [],
        },
        source_type="url_import",
    )

    assert recipe.meal_type == "breakfast"


def test_imported_recipe_trusts_explicit_source_meal_type(db_session: Session) -> None:
    recipe = create_recipe_from_parsed(
        db_session,
        {
            "title": "Breakfast-for-Dinner Egg Bake",
            "source_url": "https://example.com/egg-bake",
            "canonical_url": "https://example.com/egg-bake",
            "source_domain": "example.com",
            "source_site_name": "Example",
            "servings": 4,
            "meal_type": "dinner",
            "meal_type_source": "source",
            "ingredients": ["6 eggs", "1 cup spinach"],
            "instructions": ["Bake until set."],
            "nutrition": {},
            "tags": [],
        },
        source_type="url_import",
    )

    assert recipe.meal_type == "dinner"


def test_recipe_reclassification_endpoint_is_flag_guarded(client: TestClient) -> None:
    blocked = client.post("/meals/recipes/reclassify", json={"dry_run": True})
    assert blocked.status_code == 403

    flags = client.get("/core/feature-flags").json()
    flag = next(item for item in flags if item["key"] == "recipe_meal_type_reclassification_enabled")
    client.patch(f"/core/feature-flags/{flag['id']}", json={"enabled": True})
    created = client.post("/meals/recipes", json={"title": "Demo Pancakes", "servings": 4, "meal_type": "dinner"}).json()

    result = client.post("/meals/recipes/reclassify", json={"dry_run": False})

    assert result.status_code == 200
    assert any(change["recipe_id"] == created["id"] and change["new_meal_type"] == "breakfast" for change in result.json()["changes"])
    recipe = client.get(f"/meals/recipes/{created['id']}").json()["recipe"]
    assert recipe["meal_type"] == "breakfast"


def test_recipe_title_normalization_strips_boilerplate_brand_and_entities() -> None:
    assert normalize_title("Best Ever Banana &amp; Walnut Bread - Test Kitchen") == "banana walnut bread"
    assert normalize_title("Recipe for Easy Pasta | Weeknight Site") == "pasta"
    assert normalize_title("How to Make Classic Tomato Soup — Recipe Name") == "tomato soup"


def test_find_likely_duplicate_recipe_returns_high_confidence_duplicate(db_session: Session) -> None:
    existing = add_test_recipe(db_session, "Banana Bread")

    match = find_likely_duplicate_recipe(db_session, title="Best Ever Banana &amp; Bread")

    assert match is not None
    recipe, score = match
    assert recipe.id == existing.id
    assert score >= 0.85


def test_possible_duplicate_record_created_for_medium_similarity(db_session: Session) -> None:
    existing = add_test_recipe(db_session, "Banana Chocolate Bread")
    candidate = add_test_recipe(db_session, "Banana Chocolate Chip Bread")

    possible = record_possible_duplicate_recipe(db_session, candidate)
    db_session.commit()

    assert possible is not None
    assert possible.recipe_id == existing.id
    assert possible.candidate_recipe_id == candidate.id
    assert 0.7 <= possible.similarity_score < 0.85
    stored = db_session.exec(select(RecipePossibleDuplicate)).all()
    assert len(stored) == 1


def test_below_threshold_recipe_title_does_not_create_possible_duplicate(db_session: Session) -> None:
    add_test_recipe(db_session, "Banana Bread")
    candidate = add_test_recipe(db_session, "Tomato Soup")

    possible = record_possible_duplicate_recipe(db_session, candidate)
    match = find_likely_duplicate_recipe(db_session, title="Carrot Cake")

    assert possible is None
    assert match is None
    assert db_session.exec(select(RecipePossibleDuplicate)).all() == []


def test_create_recipe(client: TestClient) -> None:
    response = client.post(
        "/meals/recipes",
        json={
            "title": "Simple oats",
            "servings": 1,
            "meal_type": "breakfast",
            "total_minutes": 5,
            "protein_grams": 12,
            "fiber_grams": 6,
        },
    )

    assert response.status_code == 201
    recipe = response.json()
    assert recipe["title"] == "Simple oats"
    assert recipe["source_type"] == "manual"


def test_edit_recipe_ingredients(client: TestClient) -> None:
    recipe = client.post("/meals/recipes", json={"title": "Ingredient test", "servings": 2}).json()
    created = client.post(
        f"/meals/recipes/{recipe['id']}/ingredients",
        json={
            "recipe_id": recipe["id"],
            "ingredient_name": "2 cup rice",
            "quantity": 2,
            "unit": "cup",
            "grocery_category": "Pantry",
        },
    )
    assert created.status_code == 201

    ingredient_id = created.json()["id"]
    patched = client.patch(f"/meals/recipes/ingredients/{ingredient_id}", json={"ingredient_name": "3 cup brown rice", "quantity": 3})

    assert patched.status_code == 200
    assert patched.json()["quantity"] == 3
    assert patched.json()["normalized_ingredient_name"] == "brown rice"


def test_import_recipe_from_mocked_json_ld(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    html = (FIXTURES / "recipe_jsonld_page.html").read_text()

    def fake_fetch(url: str) -> tuple[str, str]:
        return html, url

    monkeypatch.setattr("app.meals.importer.fetch_url", fake_fetch)
    response = client.post("/meals/imports/url", json={"source_url": "https://example.com/test-quinoa-bowl"})

    assert response.status_code == 201
    import_run = response.json()
    assert import_run["status"] == "imported"
    assert import_run["extracted_title"] == "Test Quinoa Bowl"
    assert import_run["recipe_id"] is not None
    recipe = client.get(f"/meals/recipes/{import_run['recipe_id']}").json()["recipe"]
    assert recipe["image_url"] == "https://example.com/quinoa.jpg"


def test_import_recipe_json_ld_multiple_blocks_returns_listicle_picker(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    html = (FIXTURES / "recipe_multiple_jsonld_page.html").read_text()

    def fake_fetch(url: str) -> tuple[str, str]:
        return html, "https://example.com/recipes/pan-seared-thick-cut-bone-in-pork-chops"

    monkeypatch.setattr("app.meals.importer.fetch_url", fake_fetch)
    response = client.post("/meals/imports/url", json={"source_url": "https://example.com/recipes/pan-seared-thick-cut-bone-in-pork-chops"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["listicle"] is True
    assert [option["title"] for option in payload["options"]] == ["Toaster-Oven Roasted Brussels Sprouts", "Pan-Seared Pork Chops"]


def test_import_recipe_listicle_articles_return_picker(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    html = (FIXTURES / "recipe_eatingwell_listicle.html").read_text()
    monkeypatch.setattr("app.meals.importer.fetch_url", lambda url: (html, "https://www.eatingwell.com/high-protein-dinner-recipes-12345"))

    response = client.post("/meals/imports/url", json={"source_url": "https://www.eatingwell.com/high-protein-dinner-recipes-12345"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["listicle"] is True
    assert payload["options"][0]["title"] == "Chicken Rice Bowls"
    assert payload["options"][0]["url"] == "https://www.eatingwell.com/recipe/801234/chicken-rice-bowls/"
    assert payload["options"][0]["image"] == "https://www.eatingwell.com/images/chicken-rice.jpg"


def test_import_recipe_retries_403_with_browser_user_agent(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    html = (FIXTURES / "recipe_allrecipes_single_after_403.html").read_text()
    user_agents: list[str] = []

    def fake_get(url: str, **kwargs) -> httpx.Response:  # type: ignore[no-untyped-def]
        headers = kwargs.get("headers") or {}
        user_agents.append(headers.get("User-Agent", ""))
        request = httpx.Request("GET", url)
        if len(user_agents) == 1:
            return httpx.Response(403, request=request, text="blocked", headers={"content-type": "text/html"})
        return httpx.Response(200, request=request, text=html, headers={"content-type": "text/html"})

    monkeypatch.setattr("app.meals.importer.httpx.get", fake_get)
    response = client.post("/meals/imports/url", json={"source_url": "https://www.allrecipes.com/recipe/12345/test-chili/"})
    run = response.json()

    assert response.status_code == 201
    assert len(user_agents) == 2
    assert user_agents[1].startswith("Mozilla/5.0")
    assert run["status"] == "imported"
    recipe = client.get(f"/meals/recipes/{run['recipe_id']}").json()["recipe"]
    assert recipe["title"] == "Allrecipes Test Chili"
    assert recipe["meal_type"] == "dinner"


def test_import_recipe_rejects_mismatched_json_ld_candidate(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    html = (FIXTURES / "recipe_mismatched_jsonld_page.html").read_text()

    monkeypatch.setattr("app.meals.importer.fetch_url", lambda url: (html, "https://example.com/recipes/pan-seared-thick-cut-bone-in-pork-chops"))
    response = client.post("/meals/imports/url", json={"source_url": "https://example.com/recipes/pan-seared-thick-cut-bone-in-pork-chops"})
    import_run = response.json()

    assert response.status_code == 201
    assert import_run["status"] == "failed"
    assert import_run["recipe_id"] is None
    assert "No schema.org Recipe JSON-LD" in import_run["error_message"]


def test_import_recipe_splits_numbered_instruction_blob(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    html = (FIXTURES / "recipe_numbered_instruction_blob.html").read_text()

    monkeypatch.setattr("app.meals.importer.fetch_url", lambda url: (html, url))
    import_run = client.post("/meals/imports/url", json={"source_url": "https://example.com/recipes/one-pan-chicken"}).json()
    detail = client.get(f"/meals/recipes/{import_run['recipe_id']}").json()

    assert import_run["status"] == "imported"
    assert [instruction["instruction_text"] for instruction in detail["instructions"]] == [
        "Preheat the oven to 400°.",
        "Toss chicken with spices.",
        "Bake 30-40 minutes.",
        "Serve warm.",
    ]


def test_import_recipe_from_microdata_fallback(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    html = (FIXTURES / "recipe_microdata_page.html").read_text()

    monkeypatch.setattr("app.meals.importer.fetch_url", lambda url: (html, url))
    import_run = client.post("/meals/imports/url", json={"source_url": "https://example.com/recipes/chocolate-puddle-cakes"}).json()
    detail = client.get(f"/meals/recipes/{import_run['recipe_id']}").json()

    assert import_run["status"] == "imported"
    assert detail["recipe"]["title"] == "Chocolate Puddle Cakes"
    assert [ingredient["ingredient_name"] for ingredient in detail["ingredients"]] == ["egg yolk", "sugar"]
    assert [instruction["instruction_text"] for instruction in detail["instructions"]] == ["Whisk the egg yolk and sugar.", "Bake until the cakes puff."]


def test_article_recipe_parser_extracts_substack_style_sections() -> None:
    html = (FIXTURES / "recipe_article_substack.html").read_text()

    parsed = parse_article_recipe(html, "https://example.substack.com/p/weeknight-chickpea-stew")

    assert parsed is not None
    assert parsed.title == "Weeknight Chickpea Stew"
    assert parsed.confidence >= 0.8
    assert parsed.ingredients == [
        "2 tbsp olive oil",
        "1 yellow onion, diced",
        "2 cloves garlic, minced",
        "1 can chickpeas, drained",
        "1 cup crushed tomatoes",
    ]
    assert parsed.instructions == [
        "Warm the olive oil in a pot over medium heat.",
        "Add onion and garlic and cook until soft.",
        "Stir in chickpeas and tomatoes, then simmer for 20 minutes.",
    ]


def test_article_recipe_parser_handles_blog_paragraph_shapes() -> None:
    html = (FIXTURES / "recipe_article_blog.html").read_text()

    parsed = parse_article_recipe(html, "https://example.com/orange-yogurt-cake")

    assert parsed is not None
    assert parsed.confidence >= 0.8
    assert parsed.ingredients == ["1 1/2 cups all-purpose flour", "1 tsp baking powder", "1 cup plain yogurt"]
    assert parsed.instructions == ["Heat oven to 350 degrees.", "Whisk the dry ingredients.", "Fold in yogurt and bake until golden."]


def test_import_recipe_from_article_heuristic_fallback(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    html = (FIXTURES / "recipe_article_substack.html").read_text()

    monkeypatch.setattr("app.meals.importer.fetch_url", lambda url: (html, url))
    response = client.post("/meals/imports/url", json={"source_url": "https://example.substack.com/p/weeknight-chickpea-stew"})
    import_run = response.json()
    detail = client.get(f"/meals/recipes/{import_run['recipe_id']}").json()

    assert response.status_code == 201
    assert import_run["status"] == "imported"
    assert import_run["parser_name"] == "article_heuristic"
    assert import_run["raw_metadata_json"]
    assert detail["recipe"]["title"] == "Weeknight Chickpea Stew"
    assert [ingredient["ingredient_name"] for ingredient in detail["ingredients"]][:2] == ["olive oil", "yellow onion, diced"]
    assert len(detail["instructions"]) == 3


def test_import_recipe_from_regex_sections_without_json_ld(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    html = (FIXTURES / "recipe_no_jsonld_regex_sections.html").read_text()

    monkeypatch.setattr("app.meals.importer.fetch_url", lambda url: (html, "https://example.com/overnight-oats-without-schema"))
    response = client.post("/meals/imports/url", json={"source_url": "https://example.com/overnight-oats-without-schema"})
    run = response.json()
    detail = client.get(f"/meals/recipes/{run['recipe_id']}").json()

    assert response.status_code == 201
    assert run["status"] == "imported"
    assert run["parser_name"] == "article_heuristic"
    assert detail["recipe"]["title"] == "Overnight Oats Without Schema"
    assert detail["recipe"]["image_url"] == "https://example.com/oats.jpg"
    assert detail["recipe"]["meal_type"] == "breakfast"
    assert [ingredient["ingredient_name"] for ingredient in detail["ingredients"]] == ["rolled oats", "Greek yogurt", "chia seeds"]
    assert len(detail["instructions"]) == 2


def test_imported_ingredient_parser_handles_real_world_fractions_and_units() -> None:
    flour = parse_ingredient_line("½ cups plus 1 Tbsp. (200 g) all-purpose flour")
    salt = parse_ingredient_line("¼ tsp. (4 g) Diamond Crystal or ¾ tsp. (4 g) Morton kosher salt")
    cumin = parse_ingredient_line("1/2 tablespoons (9g) whole cumin seeds")
    chicken = parse_ingredient_line("1 chicken, 3 1/2 to 4 pounds")
    broth = parse_ingredient_line("1 quart low-sodium chicken broth, divided")
    sugar = parse_ingredient_line("1 to 2 tablespoons granulated sugar")

    assert flour.quantity == 0.5
    assert flour.unit == "cup"
    assert flour.normalized_name == "all-purpose flour"
    assert salt.quantity == 0.25
    assert salt.unit == "tsp"
    assert salt.normalized_name == "kosher salt"
    assert cumin.quantity == 0.5
    assert cumin.unit == "tbsp"
    assert cumin.normalized_name == "whole cumin seed"
    assert chicken.quantity == 1
    assert chicken.unit is None
    assert chicken.normalized_name == "chicken"
    assert broth.quantity == 1
    assert broth.unit == "quart"
    assert broth.normalized_name == "low-sodium chicken broth divided"
    assert sugar.quantity == 1
    assert sugar.unit == "tbsp"
    assert sugar.normalized_name == "granulated sugar"


@pytest.mark.parametrize(
    ("quantity", "unit", "normalized_name", "expected"),
    [
        (3.22222, None, "large egg", 4),
        (0.111111, "tsp", "baking powder", 0.125),
        (0.0277778, "tsp", "ground nutmeg", 0.125),
        (0.0740741, "cup", "light brown sugar", 0.25),
        (3.22222, "lb", "chicken", 3.25),
        (37.5, "g", "ground almonds", 40),
        (1.5, "tbsp", "oil", 1.5),
        (None, "cup", "anything", None),
    ],
)
def test_round_grocery_quantity_uses_human_shopping_units(
    quantity: float | None,
    unit: str | None,
    normalized_name: str,
    expected: float | None,
) -> None:
    assert round_grocery_quantity(quantity, unit, normalized_name) == expected


@pytest.mark.parametrize(
    ("quantity", "expected"),
    [
        (0.25, "¼"),
        (1.5, "1 ½"),
        (3, "3"),
        (0.125, "⅛"),
        (None, ""),
    ],
)
def test_format_grocery_quantity_uses_common_fractions(quantity: float | None, expected: str) -> None:
    assert format_grocery_quantity(quantity) == expected


def test_failed_url_import_is_recorded(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_fetch(url: str) -> tuple[str, str]:
        raise RuntimeError("restricted")

    monkeypatch.setattr("app.meals.importer.fetch_url", fake_fetch)
    response = client.post("/meals/imports/url", json={"source_url": "https://example.com/restricted"})

    assert response.status_code == 201
    run = response.json()
    assert run["status"] == "failed"
    assert "restricted" in run["error_message"]
    assert run["review_item_id"] is not None

    review_items = client.get("/core/review", params={"source_module": "meals"}).json()
    assert any(item["source_object_id"] == run["id"] and "Recipe import failed" in item["title"] for item in review_items)


def test_bulk_url_import_handles_partial_failures(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_import(session: Session, url: str) -> RecipeImportRun:
        if "fail" in url:
            run = RecipeImportRun(source_url=url, status="failed", error_message="blocked")
        elif "review" in url:
            run = RecipeImportRun(source_url=url, status="needs_review", extracted_title="Review me")
        else:
            recipe = Recipe(title="Bulk Good Soup", servings=4, source_type="url_import", source_url=url, canonical_url=url, active=True)
            session.add(recipe)
            session.commit()
            session.refresh(recipe)
            run = RecipeImportRun(source_url=url, status="imported", extracted_title=recipe.title, recipe_id=recipe.id)
        session.add(run)
        session.commit()
        session.refresh(run)
        return run

    monkeypatch.setattr("app.meals.routes.import_recipe_url", fake_import)

    response = client.post(
        "/meals/imports/bulk-urls",
        json={"urls": ["https://example.com/good", "https://example.com/review", "https://example.com/fail"]},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["imported"][0]["title"] == "Bulk Good Soup"
    assert payload["needs_review"][0]["reason"]
    assert payload["failed"][0]["error"] == "blocked"


def test_bulk_url_import_dedupes_urls_within_batch(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def fake_import(session: Session, url: str) -> RecipeImportRun:
        calls.append(url)
        recipe = Recipe(title="One Batch Recipe", servings=4, source_type="url_import", source_url=url, canonical_url=url, active=True)
        session.add(recipe)
        session.commit()
        session.refresh(recipe)
        run = RecipeImportRun(source_url=url, status="imported", extracted_title=recipe.title, recipe_id=recipe.id)
        session.add(run)
        session.commit()
        session.refresh(run)
        return run

    monkeypatch.setattr("app.meals.routes.import_recipe_url", fake_import)

    response = client.post("/meals/imports/bulk-urls", json={"urls": ["https://example.com/recipe", "https://example.com/recipe/"]})

    assert response.status_code == 200
    assert len(calls) == 1
    assert len(response.json()["imported"]) == 1


def test_bulk_url_import_respects_existing_recipe_dedup(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    html = (FIXTURES / "recipe_jsonld_page.html").read_text()
    monkeypatch.setattr("app.meals.importer.fetch_url", lambda url: (html, "https://example.com/test-quinoa-bowl"))

    first = client.post("/meals/imports/url", json={"source_url": "https://example.com/test-quinoa-bowl"}).json()
    response = client.post("/meals/imports/bulk-urls", json={"urls": ["https://example.com/test-quinoa-bowl"]})
    recipes = client.get("/meals/recipes", params={"search": "Test Quinoa Bowl"}).json()

    assert response.status_code == 200
    assert response.json()["imported"][0]["recipe_id"] == first["recipe_id"]
    assert [recipe["title"] for recipe in recipes].count("Test Quinoa Bowl") == 1


def test_suggest_imports_requires_openai_key(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.meals.routes.ai_assistant_available", lambda: False)

    response = client.post("/meals/recipes/suggest-imports")

    assert response.status_code == 503
    assert "OPENAI_API_KEY" in response.json()["detail"]


def test_suggest_imports_filters_domains_and_existing_recipes(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.meals.routes.ai_assistant_available", lambda: True)
    monkeypatch.setattr("app.meals.routes._LAST_RECIPE_IMPORT_SUGGESTION_AT", None)
    existing = client.post(
        "/meals/recipes",
        json={
            "title": "Already Saved Cake",
            "servings": 4,
            "source_type": "manual",
            "source_url": "https://www.bbcgoodfood.com/recipes/already-saved-cake",
            "canonical_url": "https://www.bbcgoodfood.com/recipes/already-saved-cake",
            "source_domain": "www.bbcgoodfood.com",
            "meal_type": "dessert",
        },
    )
    assert existing.status_code == 201

    def fake_generate_ai_response(**kwargs):  # type: ignore[no-untyped-def]
        return {
            "suggestions": [
                {
                    "title": "New Good Curry",
                    "source_url": "https://www.bbcgoodfood.com/recipes/new-good-curry",
                    "rationale": "Matches dinner favorites.",
                    "tags": ["dinner", "quick"],
                },
                {
                    "title": "Blocked Salad",
                    "source_url": "https://www.eatingwell.com/blocked-salad",
                    "rationale": "Should be filtered.",
                    "tags": ["salad"],
                },
                {
                    "title": "Already Saved Cake",
                    "source_url": "https://www.bbcgoodfood.com/recipes/already-saved-cake",
                    "rationale": "Duplicate.",
                    "tags": ["dessert"],
                },
                {
                    "title": "Unknown Host Dish",
                    "source_url": "https://example.com/unknown-host-dish",
                    "rationale": "Wrong domain.",
                    "tags": [],
                },
            ]
        }

    monkeypatch.setattr("app.meals.routes.generate_ai_response", fake_generate_ai_response)

    response = client.post("/meals/recipes/suggest-imports")

    assert response.status_code == 200
    payload = response.json()
    assert [item["title"] for item in payload["suggestions"]] == ["New Good Curry"]
    assert payload["filtered_count"] == 3


def bootstrap_ai_payload() -> dict:
    return {
        "suggestions": [
            {
                "title": "Greek Yogurt Power Bowl",
                "meal_type": "breakfast",
                "cuisine": "mediterranean",
                "servings": 1,
                "prep_minutes": 8,
                "cook_minutes": 0,
                "ingredients": [
                    {"name": "Greek yogurt", "quantity": 1, "unit": "cup"},
                    {"name": "berries", "quantity": 0.5, "unit": "cup"},
                ],
                "instructions": ["Add yogurt to a bowl.", "Top with berries."],
                "calories_per_serving": 420,
                "protein_grams": 35,
                "carbs_grams": 45,
                "fat_grams": 12,
                "fiber_grams": 7,
            },
            {
                "title": "Chicken Rice Bowl",
                "meal_type": "dinner",
                "cuisine": "american",
                "servings": 2,
                "prep_minutes": 10,
                "cook_minutes": 25,
                "ingredients": [
                    {"name": "chicken breast", "quantity": 1, "unit": "lb"},
                    {"name": "rice", "quantity": 1, "unit": "cup"},
                ],
                "instructions": ["Cook rice.", "Cook chicken.", "Serve together."],
                "calories_per_serving": 560,
                "protein_grams": 42,
                "carbs_grams": 55,
                "fat_grams": 15,
                "fiber_grams": 5,
            },
        ]
    }


def test_recipe_library_bootstrap_suggest_returns_structured_data(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.meals.recipe_library_bootstrap._LAST_BOOTSTRAP_SUGGEST_AT", None)

    def fake_bootstrap_call(request):  # type: ignore[no-untyped-def]
        return bootstrap_ai_payload(), {"model": "gpt-4.1-mini", "prompt_tokens": 100, "completion_tokens": 200, "total_tokens": 300}

    monkeypatch.setattr("app.meals.recipe_library_bootstrap._call_openai_recipe_bootstrap", fake_bootstrap_call)

    response = client.post(
        "/meals/library/bootstrap-suggest",
        json={
            "high_protein": True,
            "dietary_restrictions": [],
            "cooking_time_max_minutes": 45,
            "preferred_cuisines": ["mediterranean"],
            "counts": {"breakfast": 1, "lunch": 0, "dinner": 1, "snack": 0},
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert [item["title"] for item in payload] == ["Greek Yogurt Power Bowl", "Chicken Rice Bowl"]
    assert payload[0]["ingredients"][0]["name"] == "Greek yogurt"


def test_recipe_library_bootstrap_accept_persists_and_sanity_classifies(client: TestClient) -> None:
    suggestion = bootstrap_ai_payload()["suggestions"][0]
    suggestion["title"] = "Peanut Butter Overnight Oats"
    suggestion["meal_type"] = "dinner"

    response = client.post("/meals/library/bootstrap-accept", json={"suggestions": [suggestion]})

    assert response.status_code == 200
    recipe_id = response.json()["recipe_ids"][0]
    detail = client.get(f"/meals/recipes/{recipe_id}").json()
    recipe = detail["recipe"]
    tags = {tag["name"] for tag in detail["tags"]}
    assert recipe["source_type"] == "ai_bootstrap"
    assert recipe["meal_type"] == "breakfast"
    assert recipe["user_status"] == "imported"
    assert detail["ingredients"][0]["ingredient_name"] == "Greek yogurt"
    assert "high protein" in tags
    assert "quick meals" in tags


def test_recipe_library_bootstrap_suggest_rate_limit(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.meals.recipe_library_bootstrap._LAST_BOOTSTRAP_SUGGEST_AT", None)

    def fake_bootstrap_call(request):  # type: ignore[no-untyped-def]
        return bootstrap_ai_payload(), {"model": "gpt-4.1-mini", "total_tokens": 1}

    monkeypatch.setattr("app.meals.recipe_library_bootstrap._call_openai_recipe_bootstrap", fake_bootstrap_call)

    first = client.post("/meals/library/bootstrap-suggest", json={})
    second = client.post("/meals/library/bootstrap-suggest", json={})

    assert first.status_code == 200
    assert second.status_code == 429


def test_recipe_library_bootstrap_respects_ai_feature_flag(client: TestClient) -> None:
    flags = client.get("/core/feature-flags").json()
    flag = next(item for item in flags if item["key"] == "ai_assistant_enabled")
    client.patch(f"/core/feature-flags/{flag['id']}", json={"enabled": False})

    response = client.post("/meals/library/bootstrap-suggest", json={})

    assert response.status_code == 403


def test_today_meals_endpoint_returns_today_and_tomorrow_slots(client: TestClient) -> None:
    today = date.today()
    start = today - timedelta(days=today.weekday())
    breakfast = client.post(
        "/meals/recipes",
        json={
            "title": "Protein oats",
            "servings": 2,
            "meal_type": "breakfast",
            "total_minutes": 12,
            "image_url": "/static/recipe_images/oats.png",
        },
    ).json()
    dinner = client.post(
        "/meals/recipes",
        json={"title": "Chicken bowl", "servings": 4, "meal_type": "dinner", "total_minutes": 35},
    ).json()
    lunch = client.post(
        "/meals/recipes",
        json={"title": "Turkey wrap", "servings": 1, "meal_type": "lunch", "total_minutes": 10},
    ).json()
    plan = client.post("/meals/plans", json={"week_start_date": start.isoformat(), "name": "Active week", "status": "active"}).json()
    client.post(
        f"/meals/plans/{plan['id']}/entries",
        json={"meal_plan_id": plan["id"], "recipe_id": breakfast["id"], "date": today.isoformat(), "meal_slot": "breakfast"},
    )
    client.post(
        f"/meals/plans/{plan['id']}/entries",
        json={"meal_plan_id": plan["id"], "recipe_id": dinner["id"], "date": today.isoformat(), "meal_slot": "dinner"},
    )
    client.post(
        f"/meals/plans/{plan['id']}/entries",
        json={"meal_plan_id": plan["id"], "recipe_id": lunch["id"], "date": (today + timedelta(days=1)).isoformat(), "meal_slot": "lunch"},
    )

    response = client.get("/meals/today")

    assert response.status_code == 200
    payload = response.json()
    assert payload["today"]["breakfast"] == {
        "recipe_id": breakfast["id"],
        "recipe_title": "Protein oats",
        "total_minutes": 12,
        "image_url": "/static/recipe_images/oats.png",
    }
    assert payload["today"]["dinner"]["recipe_title"] == "Chicken bowl"
    assert payload["today"]["lunch"] is None
    assert payload["tomorrow"]["lunch"]["recipe_title"] == "Turkey wrap"
    assert payload["tomorrow"]["breakfast"] is None


def test_today_meals_endpoint_empty_plan_returns_null_slots(client: TestClient) -> None:
    response = client.get("/meals/today")

    assert response.status_code == 200
    payload = response.json()
    assert payload == {
        "today": {"breakfast": None, "lunch": None, "dinner": None, "snack": None},
        "tomorrow": {"breakfast": None, "lunch": None, "dinner": None, "snack": None},
    }


def test_generate_recipe_image_persists_url_and_timestamp(client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("LIFE_ASSISTANT_DATA_DIR", str(tmp_path))
    monkeypatch.setattr("app.meals.recipe_images.ai_assistant_available", lambda: True)

    def fake_image_call(prompt: str, *, model: str | None = None) -> GeneratedRecipeImage:
        assert "Overhead photo of Test Curry" in prompt
        return GeneratedRecipeImage(image_bytes=b"fake-png")

    monkeypatch.setattr("app.meals.recipe_images._call_openai_recipe_image", fake_image_call)
    created = client.post("/meals/recipes", json={"title": "Test Curry", "servings": 4}).json()

    response = client.post(f"/meals/recipes/{created['id']}/generate_image")

    assert response.status_code == 200
    recipe = response.json()
    assert recipe["image_url"] == f"/static/recipe_images/{created['id']}.png"
    assert recipe["image_generated_at"] is not None
    assert (tmp_path / "static" / "recipe_images" / f"{created['id']}.png").read_bytes() == b"fake-png"


def test_generate_missing_recipe_images_caps_batch_at_25(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    recipe_ids: list[int] = []
    for index in range(30):
        created = client.post("/meals/recipes", json={"title": f"000 Batch Image Recipe {index:02d}", "servings": 4}).json()
        recipe_ids.append(created["id"])

    def fake_generate(session: Session, recipe: Recipe) -> str:
        return f"/static/recipe_images/{recipe.id}.png"

    monkeypatch.setattr("app.meals.routes.generate_recipe_image", fake_generate)

    response = client.post("/meals/recipes/generate_missing_images")

    assert response.status_code == 200
    payload = response.json()
    assert payload["generated"] == 25
    assert payload["capped_at"] == 25
    assert len(payload["recipe_ids"]) == 25
    recipes = {recipe["id"]: recipe for recipe in client.get("/meals/recipes").json() if recipe["id"] in recipe_ids}
    assert sum(1 for recipe in recipes.values() if recipe["image_url"]) == 25


def test_fetch_url_reports_blocked_sites_honestly(monkeypatch: pytest.MonkeyPatch) -> None:
    request = httpx.Request("GET", "https://example.com/recipe")

    monkeypatch.setattr("app.meals.importer.block_private_target", lambda url: None)
    monkeypatch.setattr("app.meals.importer.httpx.get", lambda *args, **kwargs: httpx.Response(403, request=request))

    with pytest.raises(RuntimeError) as exc:
        fetch_url("https://example.com/recipe")

    assert "example.com refused automated access (HTTP 403)" in str(exc.value)
    assert "Some sites actively block scrapers" in str(exc.value)


def test_generate_meal_plan_from_favorite_recipes(client: TestClient) -> None:
    response = client.post(
        "/meals/plans/generate",
        json={
            "week_start_date": date.today().isoformat(),
            "breakfasts": 1,
            "lunches": 1,
            "dinners": 1,
            "snacks": 0,
            "high_protein": True,
        },
    )

    assert response.status_code == 201
    plan = response.json()
    detail = client.get(f"/meals/plans/{plan['id']}")
    assert detail.status_code == 200
    assert len(detail.json()["entries"]) == 3


def test_meal_plan_detail_includes_macro_rollups_and_profile_targets(client: TestClient) -> None:
    week_start = date(2026, 5, 18)
    plan = client.post("/meals/plans", json={"week_start_date": week_start.isoformat(), "name": "Macro week"}).json()
    first_recipe = client.post(
        "/meals/recipes",
        json={
            "title": "Macro Chicken Bowl",
            "servings": 2,
            "meal_type": "dinner",
            "calories_per_serving": 500,
            "protein_grams": 40,
            "carbs_grams": 50,
            "fat_grams": 10,
        },
    ).json()
    second_recipe = client.post(
        "/meals/recipes",
        json={
            "title": "Macro Yogurt Lunch",
            "servings": 1,
            "meal_type": "lunch",
            "calories_per_serving": 300,
            "protein_grams": 20,
            "carbs_grams": 30,
            "fat_grams": 5,
        },
    ).json()
    target_date = week_start + timedelta(days=1)
    client.post(
        f"/meals/plans/{plan['id']}/entries",
        json={"meal_plan_id": plan["id"], "recipe_id": first_recipe["id"], "date": target_date.isoformat(), "meal_slot": "dinner", "servings_planned": 2},
    )
    client.post(
        f"/meals/plans/{plan['id']}/entries",
        json={"meal_plan_id": plan["id"], "recipe_id": second_recipe["id"], "date": target_date.isoformat(), "meal_slot": "lunch", "servings_planned": 1.5},
    )
    client.post(
        f"/meals/plans/{plan['id']}/entries",
        json={"meal_plan_id": plan["id"], "recipe_id": None, "date": target_date.isoformat(), "meal_slot": "breakfast", "servings_planned": 1, "status": "needs_recipe"},
    )

    detail_without_targets = client.get(f"/meals/plans/{plan['id']}").json()
    assert detail_without_targets["daily_macros"][target_date.isoformat()] == {"calories": 1450, "protein_g": 110, "carbs_g": 145, "fat_g": 27.5}
    assert detail_without_targets["weekly_macro_totals"]["calories"] == 1450
    assert detail_without_targets["weekly_macro_totals"]["protein_g"] == 110
    assert detail_without_targets["weekly_macro_totals"]["targets_configured"] is False
    assert detail_without_targets["weekly_macro_totals"]["vs_target"] == {}

    client.patch(
        "/settings/profile",
        json={"calories_target": 200, "protein_target_g": 10, "carbs_target_g": 20, "fat_target_g": 5},
    )
    detail = client.get(f"/meals/plans/{plan['id']}").json()
    weekly = detail["weekly_macro_totals"]
    assert weekly["targets_configured"] is True
    assert weekly["vs_target"]["calories"]["target"] == 1400
    assert weekly["vs_target"]["calories"]["actual"] == 1450
    assert weekly["vs_target"]["calories"]["percent_of_target"] == 103.57
    assert weekly["vs_target"]["calories"]["deficit_or_surplus"] == 50
    assert weekly["vs_target"]["fat_g"]["deficit_or_surplus"] == -7.5


def test_generate_weekly_nutrition_review_summarizes_targets_and_patterns(db_session: Session) -> None:
    week_start = date(2026, 5, 18)
    db_session.add(
        UserProfile(
            display_name="Tester",
            timezone="America/Toronto",
            calories_target=2000,
            protein_target_g=100,
            carbs_target_g=200,
            fat_target_g=70,
        )
    )
    protein_hit = Recipe(
        title="Protein Bowl",
        servings=1,
        calories_per_serving=2000,
        protein_grams=110,
        carbs_grams=210,
        fat_grams=75,
        meal_type="dinner",
    )
    protein_miss = Recipe(
        title="Light Soup",
        servings=1,
        calories_per_serving=1600,
        protein_grams=72,
        carbs_grams=150,
        fat_grams=50,
        meal_type="dinner",
    )
    db_session.add(protein_hit)
    db_session.add(protein_miss)
    db_session.commit()
    db_session.refresh(protein_hit)
    db_session.refresh(protein_miss)
    plan = MealPlan(week_start_date=week_start, name="Macro week", status="completed")
    db_session.add(plan)
    db_session.commit()
    db_session.refresh(plan)
    for offset in range(6):
        db_session.add(
            MealPlanEntry(
                meal_plan_id=plan.id,
                recipe_id=protein_hit.id,
                date=week_start + timedelta(days=offset),
                meal_slot="dinner",
                servings_planned=1,
            )
        )
    db_session.add(
        MealPlanEntry(
            meal_plan_id=plan.id,
            recipe_id=protein_miss.id,
            date=week_start + timedelta(days=6),
            meal_slot="dinner",
            servings_planned=1,
        )
    )
    db_session.add(
        MealPlanEntry(
            meal_plan_id=plan.id,
            recipe_id=None,
            date=week_start + timedelta(days=2),
            meal_slot="lunch",
            servings_planned=1,
            notes="No matching recipes for this slot - import more",
        )
    )
    db_session.commit()

    review = generate_weekly_review(db_session, week_start)

    assert review is not None
    assert review.source_object_type == "weekly_nutrition_review"
    assert review.source_object_id == plan.id
    assert review.severity == "info"
    assert review.action_url == "/meals"
    assert "Protein: 6/7 days at or above 90% of target" in (review.description or "")
    assert "Calories: 6/7 days at or above 90% of target" in (review.description or "")
    assert "Distinct recipes used: 2" in (review.description or "")
    assert "Protein Bowl (6 times)" in (review.description or "")
    assert "Needs-recipe gaps: 1" in (review.description or "")
    assert "Protein hit target 6/7 days." in (review.description or "")


def test_generate_weekly_nutrition_review_is_idempotent(db_session: Session) -> None:
    week_start = date(2026, 5, 18)
    db_session.add(
        UserProfile(
            display_name="Tester",
            timezone="America/Toronto",
            calories_target=2000,
            protein_target_g=100,
            carbs_target_g=200,
            fat_target_g=70,
        )
    )
    recipe = Recipe(
        title="Simple Dinner",
        servings=1,
        calories_per_serving=2000,
        protein_grams=100,
        carbs_grams=200,
        fat_grams=70,
        meal_type="dinner",
    )
    db_session.add(recipe)
    db_session.commit()
    db_session.refresh(recipe)
    plan = MealPlan(week_start_date=week_start, name="Macro week", status="completed")
    db_session.add(plan)
    db_session.commit()
    db_session.refresh(plan)
    db_session.add(
        MealPlanEntry(
            meal_plan_id=plan.id,
            recipe_id=recipe.id,
            date=week_start,
            meal_slot="dinner",
            servings_planned=1,
        )
    )
    db_session.commit()

    first = generate_weekly_review(db_session, week_start)
    second = generate_weekly_review(db_session, week_start)

    assert first is not None
    assert second is not None
    assert first.id == second.id
    reviews = list(
        db_session.exec(select(ReviewItem).where(ReviewItem.source_object_type == "weekly_nutrition_review")).all()
    )
    assert len(reviews) == 1


def test_meal_entry_thumbs_down_updates_recipe_and_generator_avoids_it(client: TestClient) -> None:
    week_start = date(2026, 5, 18)
    plan = client.post("/meals/plans", json={"week_start_date": week_start.isoformat(), "name": "Rating week"}).json()
    disliked = client.post(
        "/meals/recipes",
        json={"title": "Sad Snack", "servings": 1, "meal_type": "snack", "source_type": "manual"},
    ).json()
    liked_alternative = client.post(
        "/meals/recipes",
        json={"title": "Bright Snack", "servings": 1, "meal_type": "snack", "source_type": "manual"},
    ).json()
    for offset in range(3):
        entry = client.post(
            f"/meals/plans/{plan['id']}/entries",
            json={
                "meal_plan_id": plan["id"],
                "recipe_id": disliked["id"],
                "date": (week_start + timedelta(days=offset)).isoformat(),
                "meal_slot": "snack",
                "servings_planned": 1,
            },
        ).json()
        response = client.patch(f"/meals/plans/{plan['id']}/entries/{entry['id']}/rating", json={"rating": -1})
        assert response.status_code == 200
        assert response.json()["rating"] == -1

    disliked_detail = client.get(f"/meals/recipes/{disliked['id']}").json()["recipe"]
    assert disliked_detail["thumbs_down_count"] == 3
    assert disliked_detail["thumbs_up_count"] == 0
    assert disliked_detail["last_rated_at"] is not None

    reviews = client.get("/core/review", params={"source_module": "meals"}).json()
    assert any(item["source_object_type"] == "recipe_rating" and "Consider deactivating: Sad Snack" in item["title"] for item in reviews)

    next_plan = client.post(
        "/meals/plans/generate",
        json={
            "week_start_date": (week_start + timedelta(days=7)).isoformat(),
            "breakfasts": 0,
            "lunches": 0,
            "dinners": 0,
            "snacks": 1,
        },
    ).json()
    generated = client.get(f"/meals/plans/{next_plan['id']}").json()
    recipe_ids = {entry["recipe_id"] for entry in generated["entries"]}
    assert liked_alternative["id"] in recipe_ids
    assert disliked["id"] not in recipe_ids


def test_swapping_rated_meal_entry_refreshes_recipe_rating_aggregates(client: TestClient) -> None:
    week_start = date(2026, 5, 18)
    plan = client.post("/meals/plans", json={"week_start_date": week_start.isoformat(), "name": "Swap rating week"}).json()
    old_recipe = client.post("/meals/recipes", json={"title": "Old Dinner", "servings": 1, "meal_type": "dinner"}).json()
    new_recipe = client.post("/meals/recipes", json={"title": "New Dinner", "servings": 1, "meal_type": "dinner"}).json()
    entry = client.post(
        f"/meals/plans/{plan['id']}/entries",
        json={
            "meal_plan_id": plan["id"],
            "recipe_id": old_recipe["id"],
            "date": week_start.isoformat(),
            "meal_slot": "dinner",
            "servings_planned": 1,
        },
    ).json()

    client.patch(f"/meals/plans/{plan['id']}/entries/{entry['id']}/rating", json={"rating": -1})
    response = client.patch(f"/meals/plans/entries/{entry['id']}", json={"recipe_id": new_recipe["id"], "rating": None})

    assert response.status_code == 200
    assert response.json()["recipe_id"] == new_recipe["id"]
    assert response.json()["rating"] is None
    old_detail = client.get(f"/meals/recipes/{old_recipe['id']}").json()["recipe"]
    new_detail = client.get(f"/meals/recipes/{new_recipe['id']}").json()["recipe"]
    assert old_detail["thumbs_down_count"] == 0
    assert new_detail["thumbs_down_count"] == 0


def test_meal_plan_slot_gap_creates_placeholder_and_review_item(db_session: Session) -> None:
    add_test_recipe(db_session, "Reliable Dinner", meal_type="dinner")

    plan = generate_simple_meal_plan(
        db_session,
        MealPlanGenerateRequest(
            week_start_date=date(2026, 5, 18),
            breakfasts=1,
            lunches=0,
            dinners=0,
            snacks=0,
        ),
    )
    entries = list(db_session.exec(select(MealPlanEntry).where(MealPlanEntry.meal_plan_id == plan.id)).all())
    review = db_session.exec(select(ReviewItem).where(ReviewItem.source_object_type == "meal_plan_gap")).first()

    assert len(entries) == 1
    assert entries[0].recipe_id is None
    assert entries[0].meal_slot == "breakfast"
    assert entries[0].status == "needs_recipe"
    assert "No matching recipes" in (entries[0].notes or "")
    assert review is not None
    assert "Need more breakfast recipes" in review.title


def test_meal_plan_variety_penalizes_recently_planned_recipe(db_session: Session) -> None:
    week_start = date(2026, 5, 18)
    recent = add_test_recipe(db_session, "Favorite Recent Dinner", meal_type="dinner", favorite=True)
    add_test_recipe(db_session, "Dinner Alpha", meal_type="dinner")
    add_test_recipe(db_session, "Dinner Beta", meal_type="dinner")
    add_test_recipe(db_session, "Dinner Gamma", meal_type="dinner")
    old_plan = MealPlan(week_start_date=week_start - timedelta(days=7), name="Last week")
    db_session.add(old_plan)
    db_session.flush()
    db_session.add(
        MealPlanEntry(
            meal_plan_id=old_plan.id,
            recipe_id=recent.id,
            date=week_start - timedelta(days=7),
            meal_slot="dinner",
        )
    )
    db_session.commit()

    plan = generate_simple_meal_plan(
        db_session,
        MealPlanGenerateRequest(
            week_start_date=week_start,
            breakfasts=0,
            lunches=0,
            dinners=3,
            snacks=0,
        ),
    )
    recipe_ids = {entry.recipe_id for entry in db_session.exec(select(MealPlanEntry).where(MealPlanEntry.meal_plan_id == plan.id)).all()}

    assert recent.id not in recipe_ids


def test_meal_plan_forced_repeat_records_warning(db_session: Session) -> None:
    recipe = add_test_recipe(db_session, "Only Dinner", meal_type="dinner")

    plan = generate_simple_meal_plan(
        db_session,
        MealPlanGenerateRequest(
            week_start_date=date(2026, 5, 18),
            breakfasts=0,
            lunches=0,
            dinners=3,
            snacks=0,
        ),
    )
    entries = list(db_session.exec(select(MealPlanEntry).where(MealPlanEntry.meal_plan_id == plan.id)).all())

    assert [entry.recipe_id for entry in entries] == [recipe.id, recipe.id, recipe.id]
    assert "Repeated 'Only Dinner' because only 1 dinner recipes are available." in (plan.notes or "")


def test_pick_recipe_hard_skips_recipe_ids(db_session: Session) -> None:
    first = add_test_recipe(db_session, "Dinner Alpha", meal_type="dinner")
    second = add_test_recipe(db_session, "Dinner Beta", meal_type="dinner")
    first.recommendation_score = 90
    second.recommendation_score = 80

    picked = pick_recipe([first, second], "dinner", set(), 0, skip_recipe_ids={first.id})

    assert picked is not None
    assert picked.id == second.id


def test_meal_entry_swap_options_skip_current_and_respect_recent_penalty(db_session: Session) -> None:
    week_start = date(2026, 5, 18)
    current = add_test_recipe(db_session, "Current Dinner", meal_type="dinner", favorite=True)
    recent_favorite = add_test_recipe(db_session, "Recent Favorite Dinner", meal_type="dinner", favorite=True)
    alpha = add_test_recipe(db_session, "Dinner Alpha", meal_type="dinner")
    beta = add_test_recipe(db_session, "Dinner Beta", meal_type="dinner")
    gamma = add_test_recipe(db_session, "Dinner Gamma", meal_type="dinner")
    plan = MealPlan(week_start_date=week_start, name="Swap week")
    old_plan = MealPlan(week_start_date=week_start - timedelta(days=7), name="Last week")
    db_session.add(plan)
    db_session.add(old_plan)
    db_session.flush()
    entry = MealPlanEntry(
        meal_plan_id=plan.id,
        recipe_id=current.id,
        date=week_start,
        meal_slot="dinner",
        servings_planned=1,
    )
    db_session.add(entry)
    db_session.add(
        MealPlanEntry(
            meal_plan_id=old_plan.id,
            recipe_id=recent_favorite.id,
            date=week_start - timedelta(days=7),
            meal_slot="dinner",
            servings_planned=1,
        )
    )
    db_session.commit()
    db_session.refresh(plan)
    db_session.refresh(entry)

    options = meal_entry_swap_options(db_session, plan, entry, limit=3)
    option_ids = [recipe.id for recipe, _score in options]

    assert current.id not in option_ids
    assert option_ids == [alpha.id, beta.id, gamma.id]
    assert recent_favorite.id not in option_ids


def create_recipe_with_ingredient(client: TestClient, title: str, ingredient: dict) -> int:
    recipe = client.post("/meals/recipes", json={"title": title, "servings": 1, "favorite": True}).json()
    client.post(f"/meals/recipes/{recipe['id']}/ingredients", json={"recipe_id": recipe["id"], **ingredient})
    return recipe["id"]


def test_generate_grocery_list_from_meal_plan_and_combine_same_units(client: TestClient) -> None:
    rice_a = create_recipe_with_ingredient(
        client,
        "Rice A",
        {"ingredient_name": "rice", "normalized_ingredient_name": "rice", "quantity": 1, "unit": "cup", "grocery_category": "Pantry"},
    )
    rice_b = create_recipe_with_ingredient(
        client,
        "Rice B",
        {"ingredient_name": "rice", "normalized_ingredient_name": "rice", "quantity": 2, "unit": "cup", "grocery_category": "Pantry"},
    )
    plan = client.post("/meals/plans", json={"week_start_date": date.today().isoformat(), "name": "Rice week"}).json()
    client.post(f"/meals/plans/{plan['id']}/entries", json={"meal_plan_id": plan["id"], "recipe_id": rice_a, "date": date.today().isoformat(), "meal_slot": "dinner"})
    client.post(f"/meals/plans/{plan['id']}/entries", json={"meal_plan_id": plan["id"], "recipe_id": rice_b, "date": date.today().isoformat(), "meal_slot": "lunch"})

    grocery = client.post("/meals/grocery-lists/generate", json={"meal_plan_id": plan["id"]})
    detail = client.get(f"/meals/grocery-lists/{grocery.json()['id']}").json()

    rice_items = [item for item in detail["items"] if item["normalized_ingredient_name"] == "rice"]
    assert len(rice_items) == 1
    assert rice_items[0]["quantity"] == 3


def test_plan_grocery_list_preview_aggregates_and_marks_pantry(client: TestClient) -> None:
    oil_a = create_recipe_with_ingredient(
        client,
        "Oil A",
        {"ingredient_name": "olive oil", "normalized_ingredient_name": "olive oil", "quantity": 1, "unit": "tbsp", "grocery_category": "Pantry"},
    )
    oil_b = create_recipe_with_ingredient(
        client,
        "Oil B",
        {"ingredient_name": "olive oils", "normalized_ingredient_name": "olive oils", "quantity": 2, "unit": "tbsp", "grocery_category": "Pantry"},
    )
    client.post("/meals/pantry", json={"name": "Olive oil bottle", "quantity": 5, "unit": "tbsp", "grocery_category": "Pantry", "active": True})
    plan = client.post("/meals/plans", json={"week_start_date": date.today().isoformat(), "name": "Oil week"}).json()
    client.post(f"/meals/plans/{plan['id']}/entries", json={"meal_plan_id": plan["id"], "recipe_id": oil_a, "date": date.today().isoformat(), "meal_slot": "dinner"})
    client.post(f"/meals/plans/{plan['id']}/entries", json={"meal_plan_id": plan["id"], "recipe_id": oil_b, "date": date.today().isoformat(), "meal_slot": "lunch"})

    response = client.get(f"/meals/plans/{plan['id']}/grocery_list")

    assert response.status_code == 200
    payload = response.json()
    oil_items = [item for item in payload["items"] if item["normalized_ingredient_name"] == "olive oil"]
    assert len(oil_items) == 1
    assert oil_items[0]["quantity"] == 3
    assert oil_items[0]["unit"] == "tbsp"
    assert oil_items[0]["in_pantry"] is True
    assert oil_items[0]["pantry_quantity"] == 5
    assert sorted(oil_items[0]["source_recipe_titles"]) == ["Oil A", "Oil B"]


def test_plan_grocery_list_export_returns_checklist_text(client: TestClient) -> None:
    recipe_id = create_recipe_with_ingredient(
        client,
        "Rice Dinner",
        {"ingredient_name": "rice", "normalized_ingredient_name": "rice", "quantity": 2, "unit": "cup", "grocery_category": "Pantry"},
    )
    plan = client.post("/meals/plans", json={"week_start_date": date.today().isoformat(), "name": "Checklist week"}).json()
    client.post(f"/meals/plans/{plan['id']}/entries", json={"meal_plan_id": plan["id"], "recipe_id": recipe_id, "date": date.today().isoformat(), "meal_slot": "dinner"})

    response = client.post(f"/meals/plans/{plan['id']}/grocery_list/export")

    assert response.status_code == 200
    assert "- [ ] 2 cup rice" in response.json()["text"]


def test_grocery_list_normalizes_unit_aliases_before_aggregating(client: TestClient) -> None:
    sugar_a = create_recipe_with_ingredient(
        client,
        "Sugar A",
        {"ingredient_name": "dark brown sugar", "normalized_ingredient_name": "dark brown sugar", "quantity": 1, "unit": "cup", "grocery_category": "Pantry"},
    )
    sugar_b = create_recipe_with_ingredient(
        client,
        "Sugar B",
        {"ingredient_name": "dark brown sugar", "normalized_ingredient_name": "dark brown sugar", "quantity": 2, "unit": "cups", "grocery_category": "Pantry"},
    )
    plan = client.post("/meals/plans", json={"week_start_date": date.today().isoformat(), "name": "Sugar week"}).json()
    client.post(f"/meals/plans/{plan['id']}/entries", json={"meal_plan_id": plan["id"], "recipe_id": sugar_a, "date": date.today().isoformat(), "meal_slot": "dinner"})
    client.post(f"/meals/plans/{plan['id']}/entries", json={"meal_plan_id": plan["id"], "recipe_id": sugar_b, "date": date.today().isoformat(), "meal_slot": "lunch"})

    grocery = client.post("/meals/grocery-lists/generate", json={"meal_plan_id": plan["id"]})
    detail = client.get(f"/meals/grocery-lists/{grocery.json()['id']}").json()
    sugar_items = [item for item in detail["items"] if item["normalized_ingredient_name"] == "dark brown sugar"]

    assert len(sugar_items) == 1
    assert sugar_items[0]["quantity"] == 3
    assert sugar_items[0]["unit"] == "cup"


def test_fractional_servings_generate_sensible_grocery_quantities(client: TestClient) -> None:
    recipe = client.post("/meals/recipes", json={"title": "Scaled audit recipe", "servings": 4, "favorite": True}).json()
    ingredients = [
        {"ingredient_name": "large egg", "normalized_ingredient_name": "large egg", "quantity": 4.296293333333333, "unit": None, "grocery_category": "Dairy & Eggs"},
        {"ingredient_name": "baking powder", "normalized_ingredient_name": "baking powder", "quantity": 0.148148, "unit": "tsp", "grocery_category": "Pantry"},
        {"ingredient_name": "ground nutmeg", "normalized_ingredient_name": "ground nutmeg", "quantity": 0.03703706666666667, "unit": "tsp", "grocery_category": "Spices & Seasonings"},
        {"ingredient_name": "light brown sugar", "normalized_ingredient_name": "light brown sugar", "quantity": 0.09876546666666667, "unit": "cup", "grocery_category": "Pantry"},
        {"ingredient_name": "chicken", "normalized_ingredient_name": "chicken", "quantity": 4.296293333333333, "unit": "lb", "grocery_category": "Meat & Seafood"},
        {"ingredient_name": "ground almonds", "normalized_ingredient_name": "ground almonds", "quantity": 50, "unit": "g", "grocery_category": "Pantry"},
    ]
    for ingredient in ingredients:
        response = client.post(f"/meals/recipes/{recipe['id']}/ingredients", json={"recipe_id": recipe["id"], **ingredient})
        assert response.status_code == 201

    plan = client.post("/meals/plans", json={"week_start_date": date.today().isoformat(), "name": "Scaled grocery week"}).json()
    entry = client.post(
        f"/meals/plans/{plan['id']}/entries",
        json={
            "meal_plan_id": plan["id"],
            "recipe_id": recipe["id"],
            "date": date.today().isoformat(),
            "meal_slot": "dinner",
            "servings_planned": 3,
        },
    )
    assert entry.status_code == 201

    grocery = client.post("/meals/grocery-lists/generate", json={"meal_plan_id": plan["id"]}).json()
    detail = client.get(f"/meals/grocery-lists/{grocery['id']}").json()
    by_name = {item["normalized_ingredient_name"]: item for item in detail["items"]}

    assert by_name["large egg"]["quantity"] == 4
    assert by_name["baking powder"]["quantity"] == 0.125
    assert by_name["ground nutmeg"]["quantity"] == 0.125
    assert by_name["light brown sugar"]["quantity"] == 0.25
    assert by_name["chicken"]["quantity"] == 3.25
    assert by_name["ground almonds"]["quantity"] == 40
    assert all(format_grocery_quantity(item["quantity"]) for item in detail["items"])

    text = client.post(f"/meals/grocery-lists/{grocery['id']}/copy-text").json()["text"]
    assert "4 large egg" in text
    assert "⅛ tsp baking powder" in text
    assert "⅛ tsp ground nutmeg" in text
    assert "¼ cup light brown sugar" in text
    assert "3 ¼ lb chicken" in text
    assert "40 g ground almonds" in text
    assert "3.22222" not in text
    assert "0.111111" not in text
    assert "0.0277778" not in text
    assert "0.0740741" not in text


def test_grocery_list_preserves_separate_items_when_units_differ(client: TestClient) -> None:
    chicken_lb = create_recipe_with_ingredient(
        client,
        "Chicken lb",
        {"ingredient_name": "chicken", "normalized_ingredient_name": "chicken", "quantity": 1, "unit": "lb", "grocery_category": "Meat & Seafood"},
    )
    chicken_g = create_recipe_with_ingredient(
        client,
        "Chicken g",
        {"ingredient_name": "chicken", "normalized_ingredient_name": "chicken", "quantity": 500, "unit": "g", "grocery_category": "Meat & Seafood"},
    )
    plan = client.post("/meals/plans", json={"week_start_date": date.today().isoformat(), "name": "Chicken week"}).json()
    client.post(f"/meals/plans/{plan['id']}/entries", json={"meal_plan_id": plan["id"], "recipe_id": chicken_lb, "date": date.today().isoformat(), "meal_slot": "dinner"})
    client.post(f"/meals/plans/{plan['id']}/entries", json={"meal_plan_id": plan["id"], "recipe_id": chicken_g, "date": date.today().isoformat(), "meal_slot": "lunch"})

    grocery = client.post("/meals/grocery-lists/generate", json={"meal_plan_id": plan["id"]})
    detail = client.get(f"/meals/grocery-lists/{grocery.json()['id']}").json()
    chicken_items = [item for item in detail["items"] if item["normalized_ingredient_name"] == "chicken"]

    assert len(chicken_items) == 2
    assert {item["unit"] for item in chicken_items} == {"lb", "g"}


def test_pantry_item_matching(client: TestClient) -> None:
    rice_recipe = create_recipe_with_ingredient(
        client,
        "Pantry rice",
        {"ingredient_name": "rice", "normalized_ingredient_name": "rice", "quantity": 1, "unit": "cup", "grocery_category": "Pantry"},
    )
    pantry = client.post(
        "/meals/pantry",
        json={"name": "Rice", "quantity": 5, "unit": "cup", "grocery_category": "Pantry", "active": True},
    )
    assert pantry.status_code == 201
    plan = client.post("/meals/plans", json={"week_start_date": date.today().isoformat(), "name": "Pantry week"}).json()
    client.post(f"/meals/plans/{plan['id']}/entries", json={"meal_plan_id": plan["id"], "recipe_id": rice_recipe, "date": date.today().isoformat(), "meal_slot": "dinner"})

    grocery = client.post("/meals/grocery-lists/generate", json={"meal_plan_id": plan["id"]})
    detail = client.get(f"/meals/grocery-lists/{grocery.json()['id']}").json()

    assert detail["items"][0]["already_in_pantry"] is True


def test_pantry_item_matching_uses_normalized_substrings_across_units(client: TestClient) -> None:
    salt_recipe = create_recipe_with_ingredient(
        client,
        "Salted dinner",
        {
            "ingredient_name": "kosher salt or fine sea salt",
            "normalized_ingredient_name": "kosher salt or fine sea salt",
            "quantity": 1,
            "unit": "tsp",
            "grocery_category": "Pantry",
        },
    )
    pantry = client.post(
        "/meals/pantry",
        json={"name": "Kosher salt", "quantity": 200, "unit": "g", "grocery_category": "Pantry", "active": True},
    )
    assert pantry.status_code == 201
    plan = client.post("/meals/plans", json={"week_start_date": date.today().isoformat(), "name": "Salt week"}).json()
    client.post(f"/meals/plans/{plan['id']}/entries", json={"meal_plan_id": plan["id"], "recipe_id": salt_recipe, "date": date.today().isoformat(), "meal_slot": "dinner"})

    grocery = client.post("/meals/grocery-lists/generate", json={"meal_plan_id": plan["id"]}).json()
    detail = client.get(f"/meals/grocery-lists/{grocery['id']}").json()

    assert detail["items"][0]["already_in_pantry"] is True


def test_checked_grocery_item_adds_to_pantry_and_unchecking_subtracts(client: TestClient) -> None:
    recipe_id = create_recipe_with_ingredient(
        client,
        "Bought beans",
        {"ingredient_name": "black beans", "normalized_ingredient_name": "black beans", "quantity": 2, "unit": "can", "grocery_category": "Pantry"},
    )
    plan = client.post("/meals/plans", json={"week_start_date": date.today().isoformat(), "name": "Bought beans week"}).json()
    client.post(f"/meals/plans/{plan['id']}/entries", json={"meal_plan_id": plan["id"], "recipe_id": recipe_id, "date": date.today().isoformat(), "meal_slot": "dinner"})
    grocery = client.post("/meals/grocery-lists/generate", json={"meal_plan_id": plan["id"]}).json()
    item = client.get(f"/meals/grocery-lists/{grocery['id']}").json()["items"][0]

    checked = client.patch(f"/meals/grocery-lists/items/{item['id']}", json={"checked": True})

    assert checked.status_code == 200
    assert checked.json()["pantry_synced"] is True
    pantry = client.get("/meals/pantry").json()
    beans = [item for item in pantry if item["normalized_name"] == "black bean"][0]
    assert beans["quantity"] == 2
    assert beans["unit"] == "can"

    unchecked = client.patch(f"/meals/grocery-lists/items/{item['id']}", json={"checked": False})

    assert unchecked.status_code == 200
    assert unchecked.json()["pantry_synced"] is False
    beans_after = [item for item in client.get("/meals/pantry").json() if item["normalized_name"] == "black bean"][0]
    assert beans_after["quantity"] == 0


def test_marking_meal_made_deducts_pantry_with_multiplier(client: TestClient) -> None:
    recipe = client.post("/meals/recipes", json={"title": "Rice dinner", "servings": 4}).json()
    client.post(
        f"/meals/recipes/{recipe['id']}/ingredients",
        json={"recipe_id": recipe["id"], "ingredient_name": "rice", "normalized_ingredient_name": "rice", "quantity": 2, "unit": "cup", "grocery_category": "Pantry"},
    )
    client.post("/meals/pantry", json={"name": "Rice", "quantity": 10, "unit": "cup", "grocery_category": "Pantry", "active": True})
    plan = client.post("/meals/plans", json={"week_start_date": date.today().isoformat(), "name": "Rice dinner week"}).json()
    entry = client.post(
        f"/meals/plans/{plan['id']}/entries",
        json={"meal_plan_id": plan["id"], "recipe_id": recipe["id"], "date": date.today().isoformat(), "meal_slot": "dinner", "servings_planned": 2},
    ).json()

    made = client.post(f"/meals/plans/entries/{entry['id']}/mark-made")

    assert made.status_code == 200
    assert made.json()["pantry_synced"] is True
    rice = [item for item in client.get("/meals/pantry").json() if item["normalized_name"] == "rice"][0]
    assert rice["quantity"] == 9

    client.post(f"/meals/plans/entries/{entry['id']}/mark-made")
    rice_after_repeat = [item for item in client.get("/meals/pantry").json() if item["normalized_name"] == "rice"][0]
    assert rice_after_repeat["quantity"] == 9


def test_meal_made_pantry_deduction_floors_at_zero_and_logs(client: TestClient) -> None:
    recipe_id = create_recipe_with_ingredient(
        client,
        "Too much pasta",
        {"ingredient_name": "pasta", "normalized_ingredient_name": "pasta", "quantity": 3, "unit": "cup", "grocery_category": "Pantry"},
    )
    client.post("/meals/pantry", json={"name": "Pasta", "quantity": 1, "unit": "cup", "grocery_category": "Pantry", "active": True})
    plan = client.post("/meals/plans", json={"week_start_date": date.today().isoformat(), "name": "Pasta week"}).json()
    entry = client.post(f"/meals/plans/{plan['id']}/entries", json={"meal_plan_id": plan["id"], "recipe_id": recipe_id, "date": date.today().isoformat(), "meal_slot": "dinner"}).json()

    response = client.post(f"/meals/plans/entries/{entry['id']}/mark-made")

    assert response.status_code == 200
    pasta = [item for item in client.get("/meals/pantry").json() if item["normalized_name"] == "pasta"][0]
    assert pasta["quantity"] == 0
    logs = client.get("/core/system-log", params={"module": "meals"}).json()
    assert any("Pantry under-deducted" in log["message"] for log in logs)


def test_low_stock_detection_and_add_to_next_grocery_list_dedupes(client: TestClient) -> None:
    client.post("/meals/pantry", json={"name": "Olive oil", "quantity": 0.5, "unit": "bottle", "grocery_category": "Pantry", "low_stock_threshold": 1, "active": True})
    recipe_id = create_recipe_with_ingredient(
        client,
        "Simple dinner",
        {"ingredient_name": "tomato", "normalized_ingredient_name": "tomato", "quantity": 2, "unit": None, "grocery_category": "Produce"},
    )
    plan = client.post("/meals/plans", json={"week_start_date": date.today().isoformat(), "name": "Low stock week"}).json()
    client.post(f"/meals/plans/{plan['id']}/entries", json={"meal_plan_id": plan["id"], "recipe_id": recipe_id, "date": date.today().isoformat(), "meal_slot": "dinner"})
    grocery = client.post("/meals/grocery-lists/generate", json={"meal_plan_id": plan["id"]}).json()

    low_stock = client.get("/meals/pantry/low-stock").json()
    first_add = client.post("/meals/pantry/low-stock/add-to-grocery-list").json()
    second_add = client.post("/meals/pantry/low-stock/add-to-grocery-list").json()
    detail = client.get(f"/meals/grocery-lists/{grocery['id']}").json()

    assert [item["normalized_name"] for item in low_stock] == ["olive oil"]
    assert len(first_add) == 1
    assert second_add == []
    assert len([item for item in detail["items"] if item["normalized_ingredient_name"] == "olive oil"]) == 1


def test_expiring_pantry_item_creates_review_item(client: TestClient) -> None:
    expiry = date.today() + timedelta(days=3)

    pantry = client.post(
        "/meals/pantry",
        json={
            "name": "Spinach",
            "normalized_name": "spinach",
            "quantity": 1,
            "unit": "bag",
            "grocery_category": "Produce",
            "expires_on": expiry.isoformat(),
            "active": True,
        },
    )

    assert pantry.status_code == 201
    reviews = client.get("/core/review", params={"source_module": "meals"}).json()
    review = next(item for item in reviews if item["source_object_type"] == "pantry_expiry")
    assert review["title"] == f"Use soon: Spinach (expires {expiry.isoformat()})"
    assert review["severity"] == "warning"
    assert review["source_object_id"] == pantry.json()["id"]

    later_expiry = (date.today() + timedelta(days=10)).isoformat()
    client.patch(f"/meals/pantry/{pantry.json()['id']}", json={"expires_on": later_expiry})
    open_reviews = client.get("/core/review", params={"source_module": "meals"}).json()
    assert all(item["source_object_type"] != "pantry_expiry" for item in open_reviews)


def test_expiring_pantry_item_boosts_recipe_score(db_session: Session) -> None:
    db_session.add(
        PantryItem(
            name="Spinach",
            normalized_name="spinach",
            quantity=1,
            unit="bag",
            grocery_category="Produce",
            expires_on=date.today() + timedelta(days=3),
            active=True,
        )
    )
    using_recipe = Recipe(title="Spinach Pasta", servings=1, meal_type="dinner", active=True)
    other_recipe = Recipe(title="Tomato Pasta", servings=1, meal_type="dinner", active=True)
    db_session.add(using_recipe)
    db_session.add(other_recipe)
    db_session.commit()
    db_session.refresh(using_recipe)
    db_session.refresh(other_recipe)
    db_session.add(
        RecipeIngredient(
            recipe_id=using_recipe.id or 0,
            ingredient_name="spinach",
            normalized_ingredient_name="spinach",
            quantity=1,
            unit="bag",
            grocery_category="Produce",
        )
    )
    db_session.add(
        RecipeIngredient(
            recipe_id=other_recipe.id or 0,
            ingredient_name="tomato",
            normalized_ingredient_name="tomato",
            quantity=1,
            unit=None,
            grocery_category="Produce",
        )
    )
    db_session.commit()

    expiring_names = expiring_ingredient_names(db_session)
    ingredient_lookup = recipe_ingredient_names_by_recipe(db_session, {using_recipe.id or 0, other_recipe.id or 0})
    using_score, using_reasons = score_recipe(
        using_recipe,
        expiring_names=expiring_names,
        recipe_ingredient_names=ingredient_lookup.get(using_recipe.id or 0, set()),
    )
    other_score, _ = score_recipe(
        other_recipe,
        expiring_names=expiring_names,
        recipe_ingredient_names=ingredient_lookup.get(other_recipe.id or 0, set()),
    )

    assert using_score > other_score
    assert "uses 1 expiring pantry item" in using_reasons["positive"]


def test_grocery_text_export_includes_source_recipe_names(client: TestClient) -> None:
    chili = create_recipe_with_ingredient(
        client,
        "Chili",
        {"ingredient_name": "kidney beans", "normalized_ingredient_name": "kidney beans", "quantity": 1, "unit": "can", "grocery_category": "Pantry"},
    )
    pasta = create_recipe_with_ingredient(
        client,
        "Pasta Bake",
        {"ingredient_name": "kidney beans", "normalized_ingredient_name": "kidney beans", "quantity": 1, "unit": "can", "grocery_category": "Pantry"},
    )
    plan = client.post("/meals/plans", json={"week_start_date": date.today().isoformat(), "name": "Source week"}).json()
    client.post(f"/meals/plans/{plan['id']}/entries", json={"meal_plan_id": plan["id"], "recipe_id": chili, "date": date.today().isoformat(), "meal_slot": "dinner"})
    client.post(f"/meals/plans/{plan['id']}/entries", json={"meal_plan_id": plan["id"], "recipe_id": pasta, "date": date.today().isoformat(), "meal_slot": "lunch"})
    grocery = client.post("/meals/grocery-lists/generate", json={"meal_plan_id": plan["id"]}).json()

    text = client.post(f"/meals/grocery-lists/{grocery['id']}/copy-text").json()["text"]

    assert "kidney beans (for Chili, Pasta Bake)" in text


def test_shopping_trip_creates_schedule_request(client: TestClient) -> None:
    plan = client.post("/meals/plans", json={"week_start_date": date.today().isoformat(), "name": "Shopping week"}).json()
    grocery = client.post(
        "/meals/grocery-lists/generate",
        json={"meal_plan_id": plan["id"]},
    ).json()
    client.post(
        f"/meals/grocery-lists/{grocery['id']}/items",
        json={
            "grocery_list_id": grocery["id"],
            "ingredient_name": "apples",
            "normalized_ingredient_name": "apple",
            "quantity": 2,
            "unit": None,
            "grocery_category": "Produce",
        },
    )
    trip = client.post(
        "/meals/shopping-trips",
        json={
            "grocery_list_id": grocery["id"],
            "planned_date": date.today().isoformat(),
            "planned_start_time": "15:00",
            "planned_end_time": "16:00",
        },
    )

    assert trip.status_code == 201
    assert trip.json()["schedule_request_id"] is not None
    assert trip.json()["planner_time_block_id"] is None

    requests = client.get("/scheduling/requests", params={"source_module": "meals"}).json()
    assert any(request["id"] == trip.json()["schedule_request_id"] and request["source_object_type"] == "ShoppingTrip" for request in requests)


def test_grocery_list_completion_completes_associated_shopping_trip(client: TestClient) -> None:
    plan = client.post("/meals/plans", json={"week_start_date": date.today().isoformat(), "name": "Complete shopping week"}).json()
    grocery = client.post("/meals/grocery-lists/generate", json={"meal_plan_id": plan["id"]}).json()
    trip = client.post(
        "/meals/shopping-trips",
        json={
            "grocery_list_id": grocery["id"],
            "planned_date": date.today().isoformat(),
            "planned_start_time": "15:00",
            "planned_end_time": "16:00",
        },
    ).json()

    response = client.post(f"/meals/grocery-lists/{grocery['id']}/mark-completed")
    trips = client.get("/meals/shopping-trips").json()
    updated_trip = next(item for item in trips if item["id"] == trip["id"])
    audit = client.get("/core/audit-log", params={"module": "meals"}).json()

    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert updated_trip["status"] == "completed"
    assert updated_trip["completed_at"] is not None
    assert any(entry["action"] == "complete_shopping_trip_from_grocery_list" and entry["object_id"] == trip["id"] for entry in audit)


def test_shopping_trip_create_planner_block_places_time_block(client: TestClient) -> None:
    plan = client.post("/meals/plans", json={"week_start_date": date.today().isoformat(), "name": "Shopping block week"}).json()
    grocery = client.post("/meals/grocery-lists/generate", json={"meal_plan_id": plan["id"]}).json()
    trip = client.post(
        "/meals/shopping-trips",
        json={
            "grocery_list_id": grocery["id"],
            "planned_date": date.today().isoformat(),
            "planned_start_time": "15:00",
            "planned_end_time": "16:00",
        },
    ).json()

    block = client.post(f"/meals/shopping-trips/{trip['id']}/create-planner-block")
    updated = client.get("/meals/shopping-trips").json()[0]

    assert block.status_code == 200
    assert block.json()["title"] == "Grocery Shopping"
    assert block.json()["category"] == "meals"
    assert updated["planner_time_block_id"] == block.json()["id"]


def test_meal_prep_creates_schedule_request(client: TestClient) -> None:
    meal_plan = client.post("/meals/plans", json={"week_start_date": date.today().isoformat(), "name": "Prep week"}).json()
    meal_prep = client.post(
        "/meals/meal-prep",
        json={
            "meal_plan_id": meal_plan["id"],
            "planned_date": date.today().isoformat(),
            "planned_start_time": "16:30",
            "planned_end_time": "18:00",
            "recipes_to_prep": "[]",
        },
    )

    assert meal_prep.status_code == 201
    assert meal_prep.json()["schedule_request_id"] is not None
    assert meal_prep.json()["planner_time_block_id"] is None


def test_meal_prep_create_planner_block_places_time_block(client: TestClient) -> None:
    meal_plan = client.post("/meals/plans", json={"week_start_date": date.today().isoformat(), "name": "Prep block week"}).json()
    meal_prep = client.post(
        "/meals/meal-prep",
        json={
            "meal_plan_id": meal_plan["id"],
            "planned_date": date.today().isoformat(),
            "planned_start_time": "16:30",
            "planned_end_time": "18:00",
            "recipes_to_prep": "[]",
        },
    ).json()

    block = client.post(f"/meals/meal-prep/{meal_prep['id']}/create-planner-block")
    updated = client.get("/meals/meal-prep").json()[0]

    assert block.status_code == 200
    assert block.json()["title"] == "Meal Prep"
    assert block.json()["category"] == "meals"
    assert updated["planner_time_block_id"] == block.json()["id"]


def test_nutrition_weekly_autopilot_creates_full_chain(client: TestClient) -> None:
    start = date.today() - timedelta(days=date.today().weekday())

    response = client.post(
        "/meals/autopilot/setup-week",
        json={"week_start_date": start.isoformat(), "dietary_focus": "balanced"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["meal_plan"]["id"] is not None
    assert payload["grocery_list"]["meal_plan_id"] == payload["meal_plan"]["id"]
    assert payload["shopping_trip"]["grocery_list_id"] == payload["grocery_list"]["id"]
    assert payload["meal_prep_session"]["meal_plan_id"] == payload["meal_plan"]["id"]
    assert payload["shopping_trip"]["schedule_request_id"] is not None
    assert payload["meal_prep_session"]["schedule_request_id"] is not None
    assert len(payload["scheduled_blocks"]) >= 7

    plan_detail = client.get(f"/meals/plans/{payload['meal_plan']['id']}").json()
    grocery_detail = client.get(f"/meals/grocery-lists/{payload['grocery_list']['id']}").json()
    schedule_week = client.get("/schedule/week", params={"week_start": start.isoformat()}).json()
    planner_blocks = [block for day in schedule_week["days"] for block in day["time_blocks"]]
    meal_blocks = [block for block in planner_blocks if block["source_type"] == "meal_plan_entry"]

    assert len(plan_detail["entries"]) >= 5
    assert len(grocery_detail["items"]) > 0
    recipe_entries = [entry for entry in plan_detail["entries"] if entry["recipe_id"] is not None]
    assert len(meal_blocks) == len(recipe_entries)
    assert all(block["category"] == "meals" for block in meal_blocks)
    assert any(block["start_time"] == "07:00:00" and block["end_time"] == "07:30:00" for block in meal_blocks)
    assert any(block["start_time"] == "12:00:00" and block["end_time"] == "12:30:00" for block in meal_blocks)
    assert any(block["start_time"] == "18:30:00" and block["end_time"] == "19:30:00" for block in meal_blocks)
    assert any(block["source_type"] == "ShoppingTrip" for block in planner_blocks)
    assert any(block["source_type"] == "MealPrepSession" for block in planner_blocks)


@pytest.mark.skip(reason="Meals are retained as legacy data but hidden from simplified Today.")
def test_meal_time_block_mark_made_completes_block_and_today_dashboard_includes_meal(client: TestClient) -> None:
    recipe_id = create_recipe_with_ingredient(
        client,
        "Today dinner",
        {"ingredient_name": "rice", "normalized_ingredient_name": "rice", "quantity": 1, "unit": "cup", "grocery_category": "Pantry"},
    )
    client.post("/meals/pantry", json={"name": "Rice", "quantity": 4, "unit": "cup", "grocery_category": "Pantry", "active": True})
    plan = client.post("/meals/plans", json={"week_start_date": date.today().isoformat(), "name": "Today meal plan"}).json()
    entry = client.post(
        f"/meals/plans/{plan['id']}/entries",
        json={"meal_plan_id": plan["id"], "recipe_id": recipe_id, "date": date.today().isoformat(), "meal_slot": "dinner"},
    ).json()
    client.post("/meals/autopilot/setup-week", json={"week_start_date": date.today().isoformat()})

    today_payload = client.get("/dashboard/today", params={"date": date.today().isoformat()}).json()
    assert any(meal["id"] == entry["id"] and meal["recipe"] == "Today dinner" for meal in today_payload["meals_today"])

    made = client.post(f"/meals/plans/entries/{entry['id']}/mark-made")
    today_after = client.get("/dashboard/today", params={"date": date.today().isoformat()}).json()
    pantry_item = next(item for item in client.get("/meals/pantry").json() if item["normalized_name"] == "rice")

    assert made.status_code == 200
    assert any(meal["id"] == entry["id"] and meal["status"] == "made" for meal in today_after["meals_today"])
    assert not any(block["source_type"] == "meal_plan_entry" and block["source_id"] == entry["id"] for block in today_after["today_time_blocks"])
    assert pantry_item["quantity"] == 3


def test_nutrition_weekly_autopilot_rerun_reuses_existing_chain(client: TestClient) -> None:
    start = date.today() - timedelta(days=date.today().weekday()) + timedelta(days=7)

    first = client.post("/meals/autopilot/setup-week", json={"week_start_date": start.isoformat()}).json()
    second = client.post("/meals/autopilot/setup-week", json={"week_start_date": start.isoformat()})
    plan_detail = client.get(f"/meals/plans/{first['meal_plan']['id']}").json()

    assert second.status_code == 200
    payload = second.json()
    assert payload["meal_plan"]["id"] == first["meal_plan"]["id"]
    assert payload["grocery_list"]["id"] == first["grocery_list"]["id"]
    assert payload["shopping_trip"]["id"] == first["shopping_trip"]["id"]
    assert payload["meal_prep_session"]["id"] == first["meal_prep_session"]["id"]
    assert payload["setup_status"] == "already_setup"
    assert any("already had a meal plan" in warning for warning in payload["warnings"])
    assert len(plan_detail["entries"]) == 19


def test_nutrition_weekly_autopilot_high_protein_focus_weights_selection(client: TestClient) -> None:
    start = date.today() - timedelta(days=date.today().weekday()) + timedelta(days=14)

    payload = client.post(
        "/meals/autopilot/setup-week",
        json={"week_start_date": start.isoformat(), "dietary_focus": "high_protein", "include_breakfasts": False, "include_lunches": False},
    ).json()
    plan_detail = client.get(f"/meals/plans/{payload['meal_plan']['id']}").json()
    recipes = {recipe["id"]: recipe for recipe in client.get("/meals/recipes").json()}

    assert plan_detail["entries"]
    assert all((recipes[entry["recipe_id"]]["protein_grams"] or 0) >= 25 for entry in plan_detail["entries"])


def test_nutrition_weekly_autopilot_insufficient_recipes_warns(client: TestClient) -> None:
    start = date.today() - timedelta(days=date.today().weekday()) + timedelta(days=21)

    response = client.post(
        "/meals/autopilot/setup-week",
        json={"week_start_date": start.isoformat(), "dinners_only": True, "dietary_focus": "high_protein"},
    )

    assert response.status_code == 200
    assert any("Need more" in warning and "available" in warning for warning in response.json()["warnings"])


def test_meals_dashboard_returns_active_week_data(client: TestClient) -> None:
    plan = client.post(
        "/meals/plans",
        json={"week_start_date": date.today().isoformat(), "name": "Dashboard week", "status": "active"},
    ).json()
    recipe_id = create_recipe_with_ingredient(
        client,
        "Dashboard bowl",
        {"ingredient_name": "rice", "normalized_ingredient_name": "rice", "quantity": 1, "unit": "cup", "grocery_category": "Pantry"},
    )
    client.post(
        f"/meals/plans/{plan['id']}/entries",
        json={"meal_plan_id": plan["id"], "recipe_id": recipe_id, "date": date.today().isoformat(), "meal_slot": "dinner"},
    )
    grocery = client.post("/meals/grocery-lists/generate", json={"meal_plan_id": plan["id"]}).json()
    trip = client.post(
        "/meals/shopping-trips",
        json={"grocery_list_id": grocery["id"], "planned_date": date.today().isoformat()},
    ).json()

    dashboard = client.get("/meals/dashboard", params={"week_start": date.today().isoformat()})

    assert dashboard.status_code == 200
    payload = dashboard.json()
    assert payload["active_meal_plan"]["id"] == plan["id"]
    assert payload["grocery_list_id"] == grocery["id"]
    assert any(request["id"] == trip["schedule_request_id"] for request in payload["schedule_requests"])
    assert payload["shopping_trip_today"]["id"] == trip["id"]


def test_weekly_review_detects_missing_meal_plan(client: TestClient) -> None:
    next_week = date.today()
    response = client.post(
        "/scheduling/conflicts/detect",
        params={"start_date": next_week.isoformat(), "end_date": next_week.isoformat()},
    )

    assert response.status_code == 200
    conflicts = response.json()
    assert any(conflict["source_module"] == "meals" and conflict["title"] == "Next week needs a meal plan" for conflict in conflicts)


def test_conflict_detection_finds_grocery_shopping_without_grocery_list(client: TestClient) -> None:
    trip = client.post(
        "/meals/shopping-trips",
        json={"grocery_list_id": None, "planned_date": date.today().isoformat()},
    ).json()
    response = client.post(
        "/scheduling/conflicts/detect",
        params={"start_date": date.today().isoformat(), "end_date": date.today().isoformat()},
    )

    assert response.status_code == 200
    conflicts = response.json()
    assert any(
        conflict["source_module"] == "meals"
        and conflict["related_schedule_request_id"] == trip["schedule_request_id"]
        and conflict["title"] == "Grocery shopping needs a grocery list"
        for conflict in conflicts
    )


def test_recipe_site_source_url_normalization() -> None:
    assert normalize_source_url("example.com/recipes?ignored=1#frag") == "https://example.com/recipes"


def test_private_recipe_site_url_blocked_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(ValueError):
        block_private_target("http://127.0.0.1/recipes")


def test_recipe_site_create_skips_slow_dns_in_production(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("AUTH_REQUIRED", "false")

    def slow_dns(*args, **kwargs):
        raise AssertionError("create should not resolve DNS before saving the import run")

    monkeypatch.setattr("socket.getaddrinfo", slow_dns)
    response = client.post("/meals/site-imports", json={"source_url": "https://example.com/recipes", "crawl_delay_seconds": 0})

    assert response.status_code == 201
    assert response.json()["normalized_domain"] == "example.com"


def test_external_fetch_blocks_private_dns_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setattr("socket.getaddrinfo", lambda *args, **kwargs: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))])

    with pytest.raises(ValueError):
        block_private_target("https://private.example/recipes")


def test_sitemap_index_is_parsed() -> None:
    result = parse_sitemap_xml(
        """<?xml version="1.0"?>
        <sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
          <sitemap><loc>https://example.com/recipe-sitemap.xml</loc></sitemap>
        </sitemapindex>"""
    )
    assert result.sitemap_indexes == ["https://example.com/recipe-sitemap.xml"]


def test_post_sitemap_is_treated_as_recipe_catalog() -> None:
    assert sitemap_is_likely_recipe_catalog("https://example.com/post-sitemap.xml")
    assert sitemap_is_likely_recipe_catalog("https://example.com/post-sitemap2.xml")
    assert sitemap_is_likely_recipe_catalog("https://example.com/recipe-sitemap.xml")
    assert not sitemap_is_likely_recipe_catalog("https://example.com/page-sitemap.xml")


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://www.eatingwell.com/low-carb-weight-loss-dinner-recipes-11978491", True),
        ("https://www.eatingwell.com/best-quick-dinner-recipes-11972852", True),
        ("https://www.eatingwell.com/recipes/", True),
        ("https://www.eatingwell.com/recipe/255849/spicy-lentil-stew/", False),
        ("https://www.bbcgoodfood.com/recipes/easy-chicken-curry", False),
    ],
)
def test_obvious_non_recipe_filter_handles_aggregate_and_real_recipe_urls(url: str, expected: bool) -> None:
    assert is_obvious_non_recipe_url(url) is expected


def test_site_import_respects_robots_disallow(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    run = client.post("/meals/site-imports", json={"source_url": "https://example.com/recipes", "crawl_delay_seconds": 0}).json()

    def fake_robots(url: str) -> RobotsResult:
        return RobotsResult(robots_url="https://example.com/robots.txt", checked=True, allowed=False)

    monkeypatch.setattr("app.meals.recipe_discovery.fetch_robots", fake_robots)
    response = client.post(f"/meals/site-imports/{run['id']}/discover")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "needs_review"
    assert payload["robots_allowed"] is False


def test_sitemap_discovers_recipe_candidates(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    run = client.post("/meals/site-imports", json={"source_url": "https://example.com/recipes", "crawl_delay_seconds": 0}).json()

    def fake_robots(url: str) -> RobotsResult:
        return RobotsResult(robots_url="https://example.com/robots.txt", checked=True, allowed=True, sitemaps=["https://example.com/sitemap.xml"])

    def fake_fetch(url: str, timeout: float = 15) -> tuple[str, str, str]:
        return (
            """<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
            <url><loc>https://example.com/recipes/test-quinoa-bowl</loc></url>
            <url><loc>https://example.com/about</loc></url>
            </urlset>""",
            url,
            "application/xml",
        )

    monkeypatch.setattr("app.meals.recipe_discovery.fetch_robots", fake_robots)
    monkeypatch.setattr("app.meals.recipe_discovery.fetch_text", fake_fetch)
    response = client.post(f"/meals/site-imports/{run['id']}/discover", params={"sitemap_only": True})
    candidates = client.get(f"/meals/site-imports/{run['id']}/candidates").json()

    assert response.status_code == 200
    assert response.json()["candidate_urls_found"] == 1
    assert candidates[0]["normalized_url"] == "https://example.com/recipes/test-quinoa-bowl"


def test_site_import_recommended_sources_endpoint(client: TestClient) -> None:
    response = client.get("/meals/site-imports/recommended-sources")

    assert response.status_code == 200
    sources = response.json()
    assert any(source["name"] == "BBC Good Food" for source in sources)
    assert all(source["url"].startswith("https://") for source in sources)


def test_post_sitemap_discovers_plain_recipe_slugs(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    run = client.post("/meals/site-imports", json={"source_url": "https://example.com/recipes", "crawl_delay_seconds": 0}).json()

    def fake_robots(url: str) -> RobotsResult:
        return RobotsResult(robots_url="https://example.com/robots.txt", checked=True, allowed=True, sitemaps=["https://example.com/sitemap.xml"])

    def fake_fetch(url: str, timeout: float = 15) -> tuple[str, str, str]:
        if url == "https://example.com/sitemap.xml":
            return (
                """<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
                <sitemap><loc>https://example.com/post-sitemap.xml</loc></sitemap>
                <sitemap><loc>https://example.com/page-sitemap.xml</loc></sitemap>
                </sitemapindex>""",
                url,
                "application/xml",
            )
        return (
            """<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
            <url><loc>https://example.com/egg-roll-in-a-bowl/</loc></url>
            <url><loc>https://example.com/about</loc></url>
            </urlset>""",
            url,
            "application/xml",
        )

    monkeypatch.setattr("app.meals.recipe_discovery.fetch_robots", fake_robots)
    monkeypatch.setattr("app.meals.recipe_discovery.fetch_text", fake_fetch)
    response = client.post(f"/meals/site-imports/{run['id']}/discover", params={"sitemap_only": True})
    candidates = client.get(f"/meals/site-imports/{run['id']}/candidates").json()

    assert response.status_code == 200
    payload = response.json()
    assert payload["sitemap_urls_found"] == 3
    assert payload["sitemap_total_urls_found"] == 4
    assert payload["sitemap_urls_skipped"] == 3
    assert any(candidate["normalized_url"] == "https://example.com/egg-roll-in-a-bowl" for candidate in candidates)


def test_site_import_itemlist_page_queues_linked_recipe_candidates(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    run = create_discovered_site_import(client)
    monkeypatch.setattr("app.meals.recipe_discovery.fetch_robots", lambda url: RobotsResult(robots_url="https://example.com/robots.txt", checked=True, allowed=True, sitemaps=["https://example.com/sitemap.xml"]))
    monkeypatch.setattr(
        "app.meals.recipe_discovery.fetch_text",
        lambda url, timeout=15: (
            """<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
            <url><loc>https://example.com/recipes/dinner-roundup</loc></url>
            </urlset>""",
            url,
            "application/xml",
        ),
    )
    client.post(f"/meals/site-imports/{run['id']}/discover", params={"sitemap_only": True})
    itemlist_html = """
    <html><head><script type="application/ld+json">
    {
      "@context": "https://schema.org",
      "@type": "ItemList",
      "itemListElement": [
        {"@type": "ListItem", "position": 1, "url": "https://example.com/recipes/soup-night"},
        {"@type": "ListItem", "position": 2, "item": {"@type": "Recipe", "url": "https://example.com/recipe/42/stew"}}
      ]
    }
    </script></head></html>
    """
    monkeypatch.setattr("app.meals.bulk_import_service.fetch_text", lambda url, timeout=15: (itemlist_html, url, "text/html"))

    preview = client.post(f"/meals/site-imports/{run['id']}/parse-previews", params={"limit": 1})
    candidates = client.get(f"/meals/site-imports/{run['id']}/candidates").json()
    items = client.get(f"/meals/site-imports/{run['id']}/items").json()

    assert preview.status_code == 200
    assert any(candidate["status"] == "aggregate" and "queued 2 linked recipe URLs" in candidate["error_message"] for candidate in candidates)
    assert any(candidate["normalized_url"] == "https://example.com/recipes/soup-night" and candidate["discovery_source"] == "item_list" for candidate in candidates)
    assert any(candidate["normalized_url"] == "https://example.com/recipe/42/stew" and candidate["discovery_source"] == "item_list" for candidate in candidates)
    assert items[0]["status"] == "excluded"


def test_auto_max_pages_uses_sitemap_candidate_count(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    run = client.post("/meals/site-imports", json={"source_url": "https://example.com/recipes", "auto_max_pages": True, "crawl_delay_seconds": 0}).json()

    def fake_robots(url: str) -> RobotsResult:
        return RobotsResult(robots_url="https://example.com/robots.txt", checked=True, allowed=True, sitemaps=["https://example.com/sitemap.xml"])

    def fake_fetch(url: str, timeout: float = 15) -> tuple[str, str, str]:
        if url == "https://example.com/sitemap.xml":
            return (
                """<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
                <sitemap><loc>https://example.com/post-sitemap.xml</loc></sitemap>
                </sitemapindex>""",
                url,
                "application/xml",
            )
        return (
            """<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
            <url><loc>https://example.com/egg-roll-in-a-bowl/</loc></url>
            <url><loc>https://example.com/sun-dried-tomato-pesto/</loc></url>
            <url><loc>https://example.com/about</loc></url>
            </urlset>""",
            url,
            "application/xml",
        )

    monkeypatch.setattr("app.meals.recipe_discovery.fetch_robots", fake_robots)
    monkeypatch.setattr("app.meals.recipe_discovery.fetch_text", fake_fetch)
    payload = client.post(f"/meals/site-imports/{run['id']}/discover", params={"sitemap_only": True}).json()

    assert payload["auto_max_pages"] is True
    assert payload["max_pages"] == 2
    assert payload["candidate_urls_found"] == 2


def create_discovered_site_import(client: TestClient) -> dict:
    run = client.post("/meals/site-imports", json={"source_url": "https://example.com/recipes", "crawl_delay_seconds": 0}).json()
    # Create the candidate through the normal discovery endpoint in tests that monkeypatch fetches.
    return run


def test_site_import_parses_jsonld_preview_and_imports_candidate(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    html = (FIXTURES / "recipe_jsonld_page.html").read_text()
    run = create_discovered_site_import(client)

    monkeypatch.setattr(
        "app.meals.recipe_discovery.fetch_robots",
        lambda url: RobotsResult(robots_url="https://example.com/robots.txt", checked=True, allowed=True, sitemaps=["https://example.com/sitemap.xml"]),
    )
    monkeypatch.setattr(
        "app.meals.recipe_discovery.fetch_text",
        lambda url, timeout=15: (
            """<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://example.com/recipes/test-quinoa-bowl</loc></url></urlset>""",
            url,
            "application/xml",
        ),
    )
    client.post(f"/meals/site-imports/{run['id']}/discover", params={"sitemap_only": True})
    monkeypatch.setattr("app.meals.bulk_import_service.fetch_text", lambda url, timeout=15: (html, url, "text/html"))

    preview = client.post(f"/meals/site-imports/{run['id']}/parse-previews")
    items = client.get(f"/meals/site-imports/{run['id']}/items").json()
    imported = client.post(f"/meals/site-imports/{run['id']}/import-selected", json={"item_ids": [items[0]["id"]]}).json()
    recipe = client.get(f"/meals/recipes/{imported[0]['recipe_id']}").json()["recipe"]

    assert preview.status_code == 200
    assert items[0]["status"] == "previewed"
    assert items[0]["parsed_image_url"] == "https://example.com/quinoa.jpg"
    assert recipe["title"] == "Test Quinoa Bowl"
    assert recipe["image_url"] == "https://example.com/quinoa.jpg"
    assert recipe["source_type"] == "site_import"
    assert recipe["user_status"] == "candidate"


def test_site_import_marks_non_recipe_page_not_recipe(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    run = create_discovered_site_import(client)
    monkeypatch.setattr(
        "app.meals.recipe_discovery.fetch_robots",
        lambda url: RobotsResult(robots_url="https://example.com/robots.txt", checked=True, allowed=True, sitemaps=["https://example.com/sitemap.xml"]),
    )
    monkeypatch.setattr(
        "app.meals.recipe_discovery.fetch_text",
        lambda url, timeout=15: (
            """<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://example.com/recipes/not-recipe</loc></url></urlset>""",
            url,
            "application/xml",
        ),
    )
    client.post(f"/meals/site-imports/{run['id']}/discover", params={"sitemap_only": True})
    monkeypatch.setattr("app.meals.bulk_import_service.fetch_text", lambda url, timeout=15: ("<html><title>No recipe</title></html>", url, "text/html"))

    client.post(f"/meals/site-imports/{run['id']}/parse-previews")
    candidates = client.get(f"/meals/site-imports/{run['id']}/candidates").json()

    assert candidates[0]["status"] == "not_recipe"


def test_site_import_duplicate_canonical_url_skipped(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    existing = client.post("/meals/recipes", json={"title": "Test Quinoa Bowl", "servings": 2, "canonical_url": "https://example.com/recipes/test-quinoa-bowl", "source_domain": "example.com"}).json()
    html = (FIXTURES / "recipe_jsonld_page.html").read_text()
    run = create_discovered_site_import(client)
    monkeypatch.setattr(
        "app.meals.recipe_discovery.fetch_robots",
        lambda url: RobotsResult(robots_url="https://example.com/robots.txt", checked=True, allowed=True, sitemaps=["https://example.com/sitemap.xml"]),
    )
    monkeypatch.setattr(
        "app.meals.recipe_discovery.fetch_text",
        lambda url, timeout=15: (
            """<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://example.com/recipes/test-quinoa-bowl</loc></url></urlset>""",
            url,
            "application/xml",
        ),
    )
    client.post(f"/meals/site-imports/{run['id']}/discover", params={"sitemap_only": True})
    monkeypatch.setattr("app.meals.bulk_import_service.fetch_text", lambda url, timeout=15: (html, url, "text/html"))

    client.post(f"/meals/site-imports/{run['id']}/parse-previews")
    items = client.get(f"/meals/site-imports/{run['id']}/items").json()

    assert items[0]["status"] == "duplicate"
    assert items[0]["recipe_id"] == existing["id"]


def test_site_imported_recipe_feeds_grocery_list(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    html = (FIXTURES / "recipe_jsonld_page.html").read_text()
    run = create_discovered_site_import(client)
    monkeypatch.setattr("app.meals.recipe_discovery.fetch_robots", lambda url: RobotsResult(robots_url="https://example.com/robots.txt", checked=True, allowed=True, sitemaps=["https://example.com/sitemap.xml"]))
    monkeypatch.setattr("app.meals.recipe_discovery.fetch_text", lambda url, timeout=15: ("""<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://example.com/recipes/test-quinoa-bowl</loc></url></urlset>""", url, "application/xml"))
    client.post(f"/meals/site-imports/{run['id']}/discover", params={"sitemap_only": True})
    monkeypatch.setattr("app.meals.bulk_import_service.fetch_text", lambda url, timeout=15: (html, url, "text/html"))
    client.post(f"/meals/site-imports/{run['id']}/parse-previews")
    item = client.get(f"/meals/site-imports/{run['id']}/items").json()[0]
    recipe_id = client.post(f"/meals/site-imports/{run['id']}/import-selected", json={"item_ids": [item["id"]]}).json()[0]["recipe_id"]
    plan = client.post("/meals/plans", json={"week_start_date": date.today().isoformat(), "name": "Imported recipe week"}).json()
    client.post(f"/meals/plans/{plan['id']}/entries", json={"meal_plan_id": plan["id"], "recipe_id": recipe_id, "date": date.today().isoformat(), "meal_slot": "dinner"})

    grocery = client.post("/meals/grocery-lists/generate", json={"meal_plan_id": plan["id"]}).json()
    detail = client.get(f"/meals/grocery-lists/{grocery['id']}").json()

    assert any(item["normalized_ingredient_name"] for item in detail["items"])


def test_recipe_feedback_updates_aggregate_ratings(client: TestClient) -> None:
    recipe = client.post("/meals/recipes", json={"title": "Feedback soup", "servings": 2}).json()
    feedback = client.post(
        f"/meals/recipes/{recipe['id']}/feedback",
        json={"recipe_id": recipe["id"], "overall_rating": 5, "taste_rating": 4, "would_make_again": "yes", "good_leftovers": True},
    )
    updated = client.get(f"/meals/recipes/{recipe['id']}").json()["recipe"]

    assert feedback.status_code == 201
    assert updated["average_overall_rating"] == 5
    assert updated["would_make_again_score"] == 1


def test_recommendation_score_favors_highly_rated_and_penalizes_do_not_suggest(client: TestClient) -> None:
    good = client.post("/meals/recipes", json={"title": "Excellent bowl", "servings": 2, "meal_type": "dinner"}).json()
    skipped = client.post("/meals/recipes", json={"title": "Do not suggest bowl", "servings": 2, "meal_type": "dinner", "do_not_suggest": True}).json()
    client.post(f"/meals/recipes/{good['id']}/feedback", json={"recipe_id": good["id"], "overall_rating": 5, "would_make_again": "yes"})
    response = client.post("/meals/recommendations/generate", json={"meal_type": "dinner", "limit": 5, "exploration_ratio": 0.25})
    recommendations = client.get("/meals/recommendations").json()

    assert response.status_code == 201
    assert any(item["recipe_id"] == good["id"] for item in recommendations)
    assert all(item["recipe_id"] != skipped["id"] for item in recommendations)


def test_planning_recommendation_adds_recipe_to_active_meal_plan(client: TestClient) -> None:
    start = date.today() - timedelta(days=date.today().weekday())
    plan = client.post("/meals/plans", json={"week_start_date": start.isoformat(), "name": "Recommendation week", "status": "active"}).json()
    recipe = client.post("/meals/recipes", json={"title": "Suggested dinner", "servings": 2, "meal_type": "dinner", "favorite": True}).json()
    client.post(
        f"/meals/recipes/{recipe['id']}/ingredients",
        json={"recipe_id": recipe["id"], "ingredient_name": "rice", "normalized_ingredient_name": "rice", "quantity": 1, "unit": "cup", "grocery_category": "Pantry"},
    )
    client.post("/meals/recommendations/generate", json={"week_start_date": start.isoformat(), "meal_type": "dinner", "limit": 50})
    recommendation = next(item for item in client.get("/meals/recommendations").json() if item["recipe_id"] == recipe["id"])

    response = client.post(f"/meals/recommendations/{recommendation['id']}/plan")
    detail = client.get(f"/meals/plans/{plan['id']}").json()

    assert response.status_code == 200
    assert response.json()["status"] == "planned"
    assert any(entry["recipe_id"] == recipe["id"] for entry in detail["entries"])


def test_meal_plan_generator_uses_recommendation_scores(client: TestClient) -> None:
    good = client.post("/meals/recipes", json={"title": "Top dinner", "servings": 2, "meal_type": "dinner"}).json()
    client.post("/meals/recipes", json={"title": "Plain dinner", "servings": 2, "meal_type": "dinner"}).json()
    client.post(f"/meals/recipes/{good['id']}/feedback", json={"recipe_id": good["id"], "overall_rating": 5, "would_make_again": "yes"})
    plan = client.post(
        "/meals/plans/generate",
        json={"week_start_date": date.today().isoformat(), "breakfasts": 0, "lunches": 0, "dinners": 1, "snacks": 0},
    ).json()
    detail = client.get(f"/meals/plans/{plan['id']}").json()

    assert detail["entries"][0]["recipe_id"] == good["id"]
