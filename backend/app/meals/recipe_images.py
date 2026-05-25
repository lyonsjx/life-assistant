from __future__ import annotations

import base64
import importlib
import os
from dataclasses import dataclass
from typing import Any

from sqlmodel import Session

from ..assistant.openai_client import ai_assistant_available
from ..assistant.safety import scrub_secrets
from ..config import recipe_image_dir
from ..core.feature_flags import is_feature_enabled
from ..core.system_log import record_system_log
from ..models import Recipe


RECIPE_IMAGE_MODEL = "gpt-image-1"
RECIPE_IMAGE_SIZE = "1024x1024"


@dataclass(frozen=True)
class GeneratedRecipeImage:
    url: str | None = None
    image_bytes: bytes | None = None


def _recipe_image_prompt(recipe: Recipe) -> str:
    context = scrub_secrets(
        {
            "title": recipe.title,
            "meal_type": recipe.meal_type,
            "cuisine": recipe.cuisine,
            "description": recipe.description,
        }
    )
    title = str(context.get("title") or "finished recipe")
    cuisine = str(context.get("cuisine") or "").strip()
    meal_type = str(context.get("meal_type") or "").strip()
    details = ", ".join(part for part in [cuisine, meal_type] if part)
    return (
        f"Overhead photo of {title}"
        f"{f', {details}' if details else ''}, on a white plate, natural lighting, realistic food photography, no text, no watermark."
    )


def _extract_image_response(response: Any) -> GeneratedRecipeImage:
    data = getattr(response, "data", None)
    if not data and isinstance(response, dict):
        data = response.get("data")
    if not data:
        raise RuntimeError("OpenAI image response did not include image data.")
    first = data[0]
    b64_json = getattr(first, "b64_json", None)
    url = getattr(first, "url", None)
    if isinstance(first, dict):
        b64_json = first.get("b64_json") or b64_json
        url = first.get("url") or url
    if b64_json:
        return GeneratedRecipeImage(image_bytes=base64.b64decode(b64_json))
    if url:
        return GeneratedRecipeImage(url=str(url))
    raise RuntimeError("OpenAI image response did not include a URL or base64 image.")


def _call_openai_recipe_image(prompt: str, *, model: str | None = None) -> GeneratedRecipeImage:
    try:
        openai_module = importlib.import_module("openai")
    except ImportError as exc:  # pragma: no cover - depends on local optional package.
        raise RuntimeError("The openai Python package is not installed.") from exc

    model_name = model or os.environ.get("RECIPE_IMAGE_MODEL") or RECIPE_IMAGE_MODEL
    client = openai_module.OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
    response = client.images.generate(  # pragma: no cover - exercised only with optional API key.
        model=model_name,
        prompt=prompt,
        size=os.environ.get("RECIPE_IMAGE_SIZE") or RECIPE_IMAGE_SIZE,
        n=1,
    )
    return _extract_image_response(response)


def _save_recipe_image(recipe: Recipe, image_bytes: bytes) -> str:
    if recipe.id is None:
        raise RuntimeError("Recipe must be saved before generating an image.")
    target_dir = recipe_image_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / f"{recipe.id}.png"
    target_path.write_bytes(image_bytes)
    return f"/static/recipe_images/{recipe.id}.png"


def generate_recipe_image(session: Session, recipe: Recipe, *, model: str | None = None) -> str | None:
    if not is_feature_enabled(session, "ai_assistant_enabled", default=True):
        record_system_log(
            session,
            level="warning",
            module="meals",
            message="Recipe image generation skipped because AI assistant features are disabled",
            details={"recipe_id": recipe.id, "title": recipe.title},
        )
        return None
    if not ai_assistant_available():
        record_system_log(
            session,
            level="warning",
            module="meals",
            message="Recipe image generation skipped because OPENAI_API_KEY is not configured",
            details={"recipe_id": recipe.id, "title": recipe.title},
        )
        return None

    prompt = _recipe_image_prompt(recipe)
    generated = _call_openai_recipe_image(prompt, model=model)
    if generated.url:
        return generated.url
    if generated.image_bytes:
        return _save_recipe_image(recipe, generated.image_bytes)
    return None
