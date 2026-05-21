from __future__ import annotations

import re


MealType = str

BREAKFAST_CUES = {
    "oat",
    "oatmeal",
    "pancake",
    "waffle",
    "yogurt",
    "granola",
    "smoothie",
    "egg",
    "omelette",
    "omelet",
    "frittata",
    "bagel",
    "cereal",
    "chia pudding",
    "overnight oats",
    "french toast",
    "breakfast",
    "muffin",
    "scramble",
    "hash brown",
    "breakfast burrito",
}

LUNCH_CUES = {
    "sandwich",
    "wrap",
    "salad bowl",
    "grain bowl",
    "pita",
    "pasta salad",
    "lunchbox",
    "mason jar",
    "lunch",
}

SNACK_CUES = {
    "bar",
    "bite",
    "truffle",
    "dip",
    "hummus",
    "trail mix",
    "popcorn",
    "snack",
}


def _normalize_text(value: str | None) -> str:
    text = (value or "").lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _cue_matches(text: str, cue: str) -> bool:
    normalized_cue = _normalize_text(cue)
    if not normalized_cue:
        return False
    words = normalized_cue.split()
    if len(words) > 1:
        return re.search(rf"(?<![a-z0-9]){re.escape(normalized_cue)}s?(?![a-z0-9])", text) is not None
    return re.search(rf"(?<![a-z0-9]){re.escape(normalized_cue)}s?(?![a-z0-9])", text) is not None


def _has_any_cue(texts: list[str], cues: set[str]) -> bool:
    return any(_cue_matches(text, cue) for text in texts if text for cue in cues)


def infer_meal_type(title: str, ingredients: list[str], tags: set[str]) -> MealType:
    """Infer a practical meal slot from deterministic text cues.

    The classifier intentionally favors false-correcting obvious breakfast/snack/lunch
    items over clever cuisine analysis. Anything that does not match a specific cue is
    dinner, which keeps existing dinner-heavy recipe flows stable.
    """

    title_text = _normalize_text(title)
    first_ingredient = _normalize_text(ingredients[0]) if ingredients else ""
    tag_text = _normalize_text(" ".join(sorted(tags)))
    haystacks = [title_text, first_ingredient, tag_text]

    if _has_any_cue(haystacks, BREAKFAST_CUES):
        return "breakfast"
    if _has_any_cue(haystacks, SNACK_CUES):
        return "snack"
    if _has_any_cue(haystacks, LUNCH_CUES):
        return "lunch"
    return "dinner"
