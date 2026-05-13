from __future__ import annotations

import re
from urllib.parse import urlparse

from sqlmodel import Session, select

from ..models import Recipe
from .robots_checker import normalized_url


def normalize_title(value: str | None) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", (value or "").lower())).strip()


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
