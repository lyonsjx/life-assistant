from __future__ import annotations

import html
import math
import re
from dataclasses import dataclass
from fractions import Fraction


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
    "bunch",
    "bunches",
    "stick",
    "sticks",
    "head",
    "heads",
    "loaf",
    "loaves",
    "piece",
    "pieces",
    "pinch",
    "pinches",
    "dash",
    "dashes",
    "ml",
    "milliliter",
    "milliliters",
    "qt",
    "quart",
    "quarts",
    "l",
    "liter",
    "liters",
}

UNIT_ALIASES = {
    "cup": "cup",
    "cups": "cup",
    "tbsp": "tbsp",
    "tbsp.": "tbsp",
    "tablespoon": "tbsp",
    "tablespoons": "tbsp",
    "tsp": "tsp",
    "tsp.": "tsp",
    "teaspoon": "tsp",
    "teaspoons": "tsp",
    "lb": "lb",
    "lbs": "lb",
    "pound": "lb",
    "pounds": "lb",
    "oz": "oz",
    "oz.": "oz",
    "ounce": "oz",
    "ounces": "oz",
    "g": "g",
    "gram": "g",
    "grams": "g",
    "kg": "kg",
    "can": "can",
    "cans": "can",
    "egg": "egg",
    "eggs": "egg",
    "clove": "clove",
    "cloves": "clove",
    "bunch": "bunch",
    "bunches": "bunch",
    "stick": "stick",
    "sticks": "stick",
    "head": "head",
    "heads": "head",
    "loaf": "loaf",
    "loaves": "loaf",
    "piece": "piece",
    "pieces": "piece",
    "pinch": "pinch",
    "pinches": "pinch",
    "dash": "dash",
    "dashes": "dash",
    "ml": "ml",
    "milliliter": "ml",
    "milliliters": "ml",
    "qt": "quart",
    "quart": "quart",
    "quarts": "quart",
    "l": "l",
    "liter": "l",
    "liters": "l",
}

VULGAR_FRACTIONS = {
    "¼": "1/4",
    "½": "1/2",
    "¾": "3/4",
    "⅐": "1/7",
    "⅑": "1/9",
    "⅒": "1/10",
    "⅓": "1/3",
    "⅔": "2/3",
    "⅕": "1/5",
    "⅖": "2/5",
    "⅗": "3/5",
    "⅘": "4/5",
    "⅙": "1/6",
    "⅚": "5/6",
    "⅛": "1/8",
    "⅜": "3/8",
    "⅝": "5/8",
    "⅞": "7/8",
}

COUNT_UNITS = {"egg", "clove", "can", "bunch", "stick", "head", "loaf", "piece"}
SMALL_MEASURE_UNITS = {"tsp", "tbsp", "pinch", "dash"}
FRACTION_LABELS = {
    Fraction(1, 8): "⅛",
    Fraction(1, 4): "¼",
    Fraction(1, 3): "⅓",
    Fraction(3, 8): "⅜",
    Fraction(1, 2): "½",
    Fraction(5, 8): "⅝",
    Fraction(2, 3): "⅔",
    Fraction(3, 4): "¾",
    Fraction(7, 8): "⅞",
}


@dataclass
class ParsedIngredientLine:
    ingredient_name: str
    normalized_name: str
    quantity: float | None
    unit: str | None
    preparation_note: str | None
    grocery_category: str


def normalize_fraction_text(value: str) -> str:
    text = html.unescape(value).replace("\xa0", " ").replace("\u202f", " ")
    text = text.replace("⁄", "/")
    text = re.sub(r"[–—]", "-", text)
    for char, replacement in VULGAR_FRACTIONS.items():
        text = re.sub(rf"(?<=\d){re.escape(char)}", f" {replacement}", text)
        text = text.replace(char, replacement)
    return text


def normalize_unit(unit: str | None) -> str | None:
    if unit is None:
        return None
    cleaned = unit.lower().strip()
    cleaned = cleaned.rstrip(".")
    if cleaned.endswith("s") and cleaned not in UNIT_ALIASES:
        cleaned = cleaned[:-1]
    return UNIT_ALIASES.get(cleaned, cleaned or None)


def _round_to_increment(quantity: float, increment: float, *, minimum: float | None = None) -> float:
    if quantity <= 0:
        return quantity
    rounded = math.floor((quantity / increment) + 0.5) * increment
    if minimum is not None and rounded < minimum:
        rounded = minimum
    return round(rounded, 6)


def round_grocery_quantity(quantity: float | None, unit: str | None, normalized_name: str | None) -> float | None:
    if quantity is None:
        return None

    canonical_unit = normalize_unit(unit)
    if canonical_unit is None or canonical_unit in COUNT_UNITS:
        return float(math.ceil(quantity)) if quantity > 0 else quantity
    if canonical_unit in SMALL_MEASURE_UNITS:
        return _round_to_increment(quantity, 0.125, minimum=0.125)
    if canonical_unit == "cup":
        return _round_to_increment(quantity, 0.25, minimum=0.25)
    if canonical_unit in {"g", "ml"}:
        return _round_to_increment(quantity, 5)
    if canonical_unit in {"kg", "l"}:
        return _round_to_increment(quantity, 0.1)
    if canonical_unit == "oz":
        return _round_to_increment(quantity, 0.5)
    if canonical_unit == "lb":
        return _round_to_increment(quantity, 0.25)
    if quantity < 1:
        return 1.0
    return _round_to_increment(quantity, 0.25)


def format_grocery_quantity(quantity: float | None) -> str:
    if quantity is None:
        return ""

    value = float(quantity)
    if math.isclose(value, round(value), abs_tol=1e-9):
        return str(int(round(value)))

    sign = "-" if value < 0 else ""
    absolute = abs(value)
    whole = int(math.floor(absolute))
    remainder = absolute - whole

    for fraction, label in FRACTION_LABELS.items():
        if math.isclose(remainder, float(fraction), abs_tol=1e-6):
            if whole:
                return f"{sign}{whole} {label}"
            return f"{sign}{label}"

    return f"{value:.2f}"


def clean_ingredient_display_name(value: str) -> str:
    text = normalize_fraction_text(value)
    text = re.sub(r"\([^)]*\)", " ", text)
    text = re.sub(
        r",\s*(?:about\s*)?\d+(?:\.\d+)?(?:\s+\d+/\d+|/\d+)?\s*(?:to|-)\s*\d+(?:\.\d+)?(?:\s+\d+/\d+|/\d+)?\s*(?:lb|lbs|pounds?|oz|ounces?|g|grams?|kg)\b.*$",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r"^\s*plus\s+\d+(?:\.\d+)?(?:\s+\d+/\d+|/\d+)?\s+[A-Za-z.]+\s+",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"\s+", " ", text)
    return text.strip(" ,.;:-")


def normalize_ingredient_name(value: str) -> str:
    text = clean_ingredient_display_name(value).lower().strip()
    if "kosher salt" in text:
        text = "kosher salt"
    if re.search(r"\bsalt\s+or\b", text):
        text = text.split(" or ", 1)[0]
    text = re.sub(r"\([^)]*\)", " ", text)
    text = re.sub(
        r"\b\d+(?:\.\d+)?(?:\s+\d+/\d+|/\d+)?\s*(?:cup|cups|tbsp|tablespoons?|tsp|teaspoons?|lb|lbs|pounds?|oz|ounces?|g|grams?|kg|ml|l|sticks?)\b",
        " ",
        text,
    )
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
    if " " in value:
        total = 0.0
        parsed_any = False
        for part in value.split():
            parsed = parse_quantity(part)
            if parsed is not None:
                total += parsed
                parsed_any = True
        return total if parsed_any else None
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
    original = " ".join(normalize_fraction_text(line).strip().split())
    original = re.sub(r"^[•*\-]\s*", "", original)
    quantity_pattern = r"\d+\s+\d+/\d+|\d+/\d+|\d+(?:\.\d+)?"
    match = re.match(
        rf"^(?P<quantity>{quantity_pattern})?\s*(?:\s*(?:to|[-–])\s*(?:{quantity_pattern})\s*)?(?P<unit>[A-Za-z.]+)?\s*(?P<name>.*)$",
        original,
    )
    quantity = None
    unit = None
    ingredient_name = original
    if match:
        maybe_quantity = parse_quantity(match.group("quantity") or "")
        maybe_unit = normalize_unit(match.group("unit") or "")
        remainder = (match.group("name") or "").strip()
        if maybe_quantity is not None:
            quantity = maybe_quantity
            if maybe_unit in COMMON_UNITS:
                unit = maybe_unit
                ingredient_name = clean_ingredient_display_name(remainder or original)
            else:
                ingredient_name = clean_ingredient_display_name(" ".join(part for part in [maybe_unit, remainder] if part).strip() or original)
        else:
            ingredient_name = clean_ingredient_display_name(original)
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
