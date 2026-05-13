from __future__ import annotations

import importlib
import json
import os
from typing import Any

from .safety import openai_configured, scrub_secrets


SYSTEM_PROMPT = """You are the guarded Life Assistant console.
Return only JSON with:
{"summary": string, "proposals": [proposal objects]}.
You may read the provided local context and suggest actions, but every write must be a proposal requiring approval.
Never include secrets, tokens, credentials, raw env values, medical claims, financial advice, or arbitrary shell commands."""


def ai_assistant_available() -> bool:
    return openai_configured()


def generate_ai_response(*, user_text: str, context: dict[str, Any], model: str | None = None) -> dict[str, Any]:
    if not ai_assistant_available():
        raise RuntimeError("OPENAI_API_KEY is not configured.")

    try:
        openai_module = importlib.import_module("openai")
    except ImportError as exc:  # pragma: no cover - depends on local optional package.
        raise RuntimeError("The openai Python package is not installed.") from exc

    client = openai_module.OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
    model_name = model or os.environ.get("AI_ASSISTANT_MODEL") or "gpt-4.1-mini"
    safe_context = scrub_secrets(context)
    prompt = json.dumps({"user_message": user_text, "local_context": safe_context}, default=str)
    response = client.chat.completions.create(  # pragma: no cover - exercised only with optional API key.
        model=model_name,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        response_format={"type": "json_object"},
    )
    content = response.choices[0].message.content or "{}"
    parsed = json.loads(content)
    if not isinstance(parsed, dict):
        raise RuntimeError("OpenAI response was not a JSON object.")
    return scrub_secrets(parsed)
