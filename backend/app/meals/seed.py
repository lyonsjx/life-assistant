from __future__ import annotations

from datetime import time

from sqlmodel import Session, select

from ..models import Recipe, RecipeIngredient, RecipeInstruction, RecipeTag, RecipeTagLink, Routine
from .normalization import parse_ingredient_line


SAMPLE_RECIPES = [
    {
        "title": "High-protein Greek yogurt bowl",
        "meal_type": "breakfast",
        "servings": 1,
        "total_minutes": 5,
        "calories_per_serving": 420,
        "protein_grams": 35,
        "fiber_grams": 8,
        "favorite": True,
        "tags": ["high protein", "high fiber", "quick meals", "breakfast", "easy"],
        "ingredients": ["1 cup Greek yogurt", "1/2 cup berries", "1/4 cup granola", "1 tbsp chia seeds"],
        "instructions": ["Spoon yogurt into a bowl.", "Top with berries, granola, and chia seeds."],
    },
    {
        "title": "Chicken rice bowl",
        "meal_type": "dinner",
        "servings": 2,
        "total_minutes": 30,
        "calories_per_serving": 560,
        "protein_grams": 42,
        "fiber_grams": 6,
        "favorite": True,
        "tags": ["high protein", "quick meals", "meal prep friendly"],
        "ingredients": ["1 cup rice", "1 lb chicken breast", "2 cup broccoli", "2 tbsp soy sauce"],
        "instructions": ["Cook rice until tender.", "Cook chicken in a skillet.", "Steam broccoli and serve with soy sauce."],
    },
    {
        "title": "Turkey chili",
        "meal_type": "meal_prep",
        "servings": 4,
        "total_minutes": 45,
        "calories_per_serving": 480,
        "protein_grams": 38,
        "fiber_grams": 12,
        "favorite": True,
        "tags": ["high protein", "high fiber", "meal prep friendly", "leftovers"],
        "ingredients": ["1 lb ground turkey", "2 can beans", "1 can crushed tomatoes", "1 tbsp chili powder"],
        "instructions": ["Brown turkey in a pot.", "Add beans, tomatoes, and chili powder.", "Simmer until thick."],
    },
    {
        "title": "Salmon sheet-pan dinner",
        "meal_type": "dinner",
        "servings": 2,
        "total_minutes": 28,
        "calories_per_serving": 520,
        "protein_grams": 36,
        "fiber_grams": 7,
        "favorite": False,
        "tags": ["high protein", "quick meals", "easy"],
        "ingredients": ["2 salmon fillets", "2 cup green beans", "1 lb potatoes", "1 lemon"],
        "instructions": ["Arrange salmon and vegetables on a sheet pan.", "Roast until salmon flakes easily."],
    },
    {
        "title": "Egg breakfast wrap",
        "meal_type": "breakfast",
        "servings": 1,
        "total_minutes": 12,
        "calories_per_serving": 390,
        "protein_grams": 24,
        "fiber_grams": 4,
        "favorite": False,
        "tags": ["quick meals", "breakfast", "easy"],
        "ingredients": ["2 egg", "1 tortilla wrap", "1/2 cup spinach", "1/4 cup cheese"],
        "instructions": ["Scramble eggs with spinach.", "Fill tortilla with eggs and cheese.", "Fold and warm in a skillet."],
    },
    {
        "title": "Lentil soup",
        "meal_type": "lunch",
        "servings": 4,
        "total_minutes": 40,
        "calories_per_serving": 360,
        "protein_grams": 20,
        "fiber_grams": 15,
        "favorite": False,
        "tags": ["high fiber", "vegetarian", "meal prep friendly", "low cost"],
        "ingredients": ["1 cup lentils", "2 carrot", "1 onion", "4 cup vegetable broth"],
        "instructions": ["Saute onion and carrots.", "Add lentils and broth.", "Simmer until lentils are tender."],
    },
]


DEFAULT_TAGS = [
    ("high protein", "goal"),
    ("high fiber", "goal"),
    ("lower calorie", "goal"),
    ("quick meals", "prep_style"),
    ("meal prep friendly", "prep_style"),
    ("vegetarian", "diet"),
    ("low cost", "goal"),
    ("easy", "prep_style"),
    ("leftovers", "prep_style"),
]


def seed_default_meals_data(session: Session) -> None:
    for name, tag_type in DEFAULT_TAGS:
        tag = session.exec(select(RecipeTag).where(RecipeTag.name == name)).first()
        if tag is None:
            session.add(RecipeTag(name=name, tag_type=tag_type))
    session.flush()

    for recipe_data in SAMPLE_RECIPES:
        existing = session.exec(select(Recipe).where(Recipe.title == recipe_data["title"])).first()
        if existing is not None:
            continue
        recipe = Recipe(
            title=recipe_data["title"],
            source_type="manual",
            servings=recipe_data["servings"],
            total_minutes=recipe_data["total_minutes"],
            meal_type=recipe_data["meal_type"],
            calories_per_serving=recipe_data["calories_per_serving"],
            protein_grams=recipe_data["protein_grams"],
            fiber_grams=recipe_data["fiber_grams"],
            favorite=recipe_data["favorite"],
            active=True,
        )
        session.add(recipe)
        session.flush()
        for line in recipe_data["ingredients"]:
            ingredient = parse_ingredient_line(line)
            session.add(
                RecipeIngredient(
                    recipe_id=recipe.id,
                    ingredient_name=ingredient.ingredient_name,
                    normalized_ingredient_name=ingredient.normalized_name,
                    quantity=ingredient.quantity,
                    unit=ingredient.unit,
                    preparation_note=ingredient.preparation_note,
                    grocery_category=ingredient.grocery_category,
                )
            )
        for index, instruction in enumerate(recipe_data["instructions"], start=1):
            session.add(RecipeInstruction(recipe_id=recipe.id, step_number=index, instruction_text=instruction))
        for tag_name in recipe_data["tags"]:
            tag = session.exec(select(RecipeTag).where(RecipeTag.name == tag_name)).first()
            if tag is not None:
                session.add(RecipeTagLink(recipe_id=recipe.id, tag_id=tag.id))

    default_routines = [
        ("Grocery Planning", 6, time(13, 0), time(13, 20), 20),
        ("Grocery Shopping", 6, time(15, 0), time(16, 0), 60),
        ("Meal Prep", 6, time(16, 30), time(18, 0), 90),
    ]
    for title, day, start, end, minutes in default_routines:
        existing = session.exec(select(Routine).where(Routine.title == title)).first()
        if existing is None:
            session.add(
                Routine(
                    title=title,
                    category="meals",
                    day_of_week=day,
                    start_time=start,
                    end_time=end,
                    estimated_minutes=minutes,
                    priority="medium",
                    rigidity="anchored",
                    recurrence="weekly",
                    status="active",
                )
            )
    session.commit()
