from __future__ import annotations

import html
import re
from urllib.parse import urlparse

from sqlmodel import Session, select

from ..models import Recipe, RecipePossibleDuplicate
from .robots_checker import normalized_url


BOILERPLATE_PHRASES = [
    "best ever",
    "the best",
    "recipe for",
    "recipes for",
    "how to make",
    "homemade",
    "classic",
    "quick",
    "easy",
    "best",
]


def normalize_title(value: str | None) -> str:
    text = html.unescape(value or "").strip()
    text = re.split(r"\s+(?:[-|—–])\s+", text, maxsplit=1)[0]
    text = text.lower()
    for phrase in BOILERPLATE_PHRASES:
        escaped = re.escape(phrase)
        text = re.sub(rf"^\s*{escaped}\b\s*", " ", text, flags=re.I)
        text = re.sub(rf"\s*\b{escaped}\s*$", " ", text, flags=re.I)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", text)).strip()


def title_similarity(left: str | None, right: str | None) -> float:
    left_tokens = set(normalize_title(left).split())
    right_tokens = set(normalize_title(right).split())
    if not left_tokens or not right_tokens:
        return 0
    return len(left_tokens & right_tokens) / len(left_tokens | right_tokens)


def _existing_possible_duplicate(session: Session, recipe_id: int, candidate_recipe_id: int) -> RecipePossibleDuplicate | None:
    return session.exec(
        select(RecipePossibleDuplicate).where(
            RecipePossibleDuplicate.recipe_id == recipe_id,
            RecipePossibleDuplicate.candidate_recipe_id == candidate_recipe_id,
        )
    ).first() or session.exec(
        select(RecipePossibleDuplicate).where(
            RecipePossibleDuplicate.recipe_id == candidate_recipe_id,
            RecipePossibleDuplicate.candidate_recipe_id == recipe_id,
        )
    ).first()


def record_possible_duplicate_recipe(session: Session, candidate_recipe: Recipe, *, threshold_low: float = 0.7, threshold_high: float = 0.85) -> RecipePossibleDuplicate | None:
    if candidate_recipe.id is None or not candidate_recipe.active:
        return None
    candidate_title = normalize_title(candidate_recipe.title)
    if not candidate_title:
        return None
    best: tuple[Recipe, float] | None = None
    recipes = session.exec(select(Recipe).where(Recipe.active == True, Recipe.id != candidate_recipe.id)).all()  # noqa: E712
    for recipe in recipes:
        score = title_similarity(candidate_recipe.title, recipe.title)
        if threshold_low <= score < threshold_high and (best is None or score > best[1]):
            best = (recipe, score)
    if best is None or best[0].id is None:
        return None
    existing = _existing_possible_duplicate(session, best[0].id, candidate_recipe.id)
    if existing is not None:
        return existing
    possible = RecipePossibleDuplicate(
        recipe_id=best[0].id,
        candidate_recipe_id=candidate_recipe.id,
        similarity_score=round(best[1], 4),
        status="pending",
    )
    session.add(possible)
    session.flush()
    return possible


def find_likely_duplicate_recipe(
    session: Session,
    *,
    source_url: str | None = None,
    canonical_url: str | None = None,
    title: str | None = None,
    source_domain: str | None = None,
) -> tuple[Recipe, float] | None:
    del source_url, canonical_url, source_domain
    normalized_recipe_title = normalize_title(title)
    if not normalized_recipe_title:
        return None
    best: tuple[Recipe, float] | None = None
    recipes = session.exec(select(Recipe).where(Recipe.active == True)).all()  # noqa: E712
    for recipe in recipes:
        score = title_similarity(normalized_recipe_title, recipe.title)
        if score >= 0.85 and (best is None or score > best[1]):
            best = (recipe, score)
    if best is None:
        return None
    return best[0], round(best[1], 4)


def find_duplicate_recipe(session: Session, *, source_url: str | None = None, canonical_url: str | None = None, title: str | None = None, source_domain: str | None = None) -> Recipe | None:
    candidate_urls = [url for url in [canonical_url, source_url] if url]
    for url in candidate_urls:
        try:
            normalized = normalized_url(url)
        except ValueError:
            normalized = url
        existing = session.exec(select(Recipe).where(Recipe.canonical_url == normalized)).first()
        if existing is not None:
            return existing
        existing = session.exec(select(Recipe).where(Recipe.source_url == normalized)).first()
        if existing is not None:
            return existing
        existing = session.exec(select(Recipe).where(Recipe.source_url == url)).first()
        if existing is not None:
            return existing

    normalized_recipe_title = normalize_title(title)
    domain = (source_domain or (urlparse(source_url or "").netloc if source_url else "")).lower()
    if normalized_recipe_title and domain:
        recipes = session.exec(select(Recipe).where(Recipe.source_domain == domain)).all()
        for recipe in recipes:
            if normalize_title(recipe.title) == normalized_recipe_title:
                return recipe
    return None


def find_recipe_duplicate_or_likely(
    session: Session,
    *,
    source_url: str | None = None,
    canonical_url: str | None = None,
    title: str | None = None,
    source_domain: str | None = None,
) -> Recipe | None:
    strict = find_duplicate_recipe(session, source_url=source_url, canonical_url=canonical_url, title=title, source_domain=source_domain)
    if strict is not None:
        return strict
    likely = find_likely_duplicate_recipe(session, source_url=source_url, canonical_url=canonical_url, title=title, source_domain=source_domain)
    return likely[0] if likely else None
