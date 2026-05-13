from __future__ import annotations

import re
from dataclasses import dataclass


GROCERY_CATEGORIES = [
    "Produce",
    "Meat & Seafood",
    "Dairy & Eggs",
    "Bakery",
    "Pantry",
    "Frozen",
    "Canned & Jarred",
    "Spices & Seasonings",
    "Sauces & Condiments",
    "Snacks",
    "Beverages",
    "Household",
    "Other",
]

PREPARATION_WORDS = {
    "chopped",
    "diced",
    "minced",
    "sliced",
    "shredded",
    "grated",
    "crushed",
    "fresh",
    "frozen",
    "cooked",
    "uncooked",
    "drained",
    "rinsed",
    "large",
    "small",
    "medium",
}

SYNONYMS = {
    "scallion": "green onion",
    "scallions": "green onion",
    "garbanzo bean": "chickpeas",
    "garbanzo beans": "chickpeas",
    "cilantro": "coriander leaves",
}

COMMON_UNITS = {
    "cup",
    "cups",
    "tbsp",
    "tablespoon",
    "tablespoons",
    "tsp",
    "teaspoon",
    "teaspoons",
    "lb",
    "lbs",
    "pound",
    "pounds",
    "g",
    "gram",
    "grams",
    "kg",
    "oz",
    "ounce",
    "ounces",
    "can",
    "cans",
    "clove",
    "cloves",
}


@dataclass
class ParsedIngredientLine:
    ingredient_name: str
    normalized_name: str
    quantity: float | None
    unit: str | None
    preparation_note: str | None
    grocery_category: str


def normalize_ingredient_name(value: str) -> str:
    text = value.lower().strip()
    text = re.sub(r"\([^)]*\)", " ", text)
    text = re.sub(r"[^a-z0-9\s-]", " ", text)
    words = [word for word in text.split() if word not in PREPARATION_WORDS]
    normalized = " ".join(words).strip()
    if normalized in SYNONYMS:
        normalized = SYNONYMS[normalized]
    elif normalized.endswith("es") and normalized[:-2] in SYNONYMS:
        normalized = SYNONYMS[normalized[:-2]]
    elif normalized.endswith("s") and len(normalized) > 3 and normalized[:-1] not in {"bas", "gas"}:
        singular = normalized[:-1]
        normalized = SYNONYMS.get(singular, singular)
    return normalized or text


def parse_quantity(value: str) -> float | None:
    value = value.strip()
    if not value:
        return None
    if "/" in value:
        try:
            numerator, denominator = value.split("/", 1)
            return float(numerator) / float(denominator)
        except ValueError:
            return None
    try:
        return float(value)
    except ValueError:
        return None


def guess_grocery_category(name: str) -> str:
    normalized = normalize_ingredient_name(name)
    if any(word in normalized for word in ["chicken", "turkey", "salmon", "fish", "beef", "pork"]):
        return "Meat & Seafood"
    if any(word in normalized for word in ["yogurt", "cheese", "egg", "milk"]):
        return "Dairy & Eggs"
    if any(word in normalized for word in ["bread", "wrap", "tortilla", "bun"]):
        return "Bakery"
    if any(word in normalized for word in ["beans", "chickpeas", "tomato sauce", "broth", "canned"]):
        return "Canned & Jarred"
    if any(word in normalized for word in ["salt", "pepper", "cumin", "chili powder", "oregano", "spice"]):
        return "Spices & Seasonings"
    if any(word in normalized for word in ["salsa", "soy sauce", "mustard", "ketchup", "dressing"]):
        return "Sauces & Condiments"
    if any(word in normalized for word in ["rice", "oats", "lentil", "lentils", "pasta", "quinoa", "granola"]):
        return "Pantry"
    if any(word in normalized for word in ["berries", "banana", "apple", "onion", "green onion", "broccoli", "pepper", "carrot", "spinach", "avocado", "lemon", "garlic"]):
        return "Produce"
    return "Other"


def parse_ingredient_line(line: str) -> ParsedIngredientLine:
    original = " ".join(line.strip().split())
    match = re.match(r"^(?P<quantity>\d+(?:\.\d+)?|\d+/\d+)?\s*(?P<unit>[A-Za-z]+)?\s*(?P<name>.*)$", original)
    quantity = None
    unit = None
    ingredient_name = original
    if match:
        maybe_quantity = parse_quantity(match.group("quantity") or "")
        maybe_unit = (match.group("unit") or "").lower()
        remainder = (match.group("name") or "").strip()
        if maybe_quantity is not None:
            quantity = maybe_quantity
            if maybe_unit in COMMON_UNITS:
                unit = maybe_unit
                ingredient_name = remainder or original
            else:
                ingredient_name = " ".join(part for part in [maybe_unit, remainder] if part).strip() or original
    note_words = [word for word in PREPARATION_WORDS if re.search(rf"\b{re.escape(word)}\b", original.lower())]
    normalized = normalize_ingredient_name(ingredient_name)
    return ParsedIngredientLine(
        ingredient_name=ingredient_name,
        normalized_name=normalized,
        quantity=quantity,
        unit=unit,
        preparation_note=", ".join(sorted(note_words)) or None,
        grocery_category=guess_grocery_category(ingredient_name),
    )
