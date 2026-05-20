from __future__ import annotations

import base64
import importlib
import json
import os
from io import BytesIO
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from .safety import openai_configured, scrub_secrets


SYSTEM_PROMPT = """You are the guarded Life Assistant console.
Return only JSON with:
{"summary": string, "proposals": [proposal objects]}.
You may read the provided local context and suggest actions, but every write must be a proposal requiring approval.
Never include secrets, tokens, credentials, raw env values, medical claims, financial advice, or arbitrary shell commands."""

INTENT_PROMPT = """You are the guarded Life Assistant conversational command router.
Return only JSON matching:
{"summary": string, "intent": {"command_key": string|null, "parameters": object, "confidence": number}, "proposals": []}.
Choose command_key only from the provided command list. Use null if none fits.
Extract concrete parameters as JSON. Prefer ISO dates (YYYY-MM-DD), integer minutes, and broad time windows: morning, afternoon, evening, night, any.
Never invent IDs. Use names from the user's words; the app will resolve names locally.
Every write will become a proposal requiring user approval. Do not include secrets, tokens, credentials, raw env values, medical claims, financial advice, or shell commands."""


def ai_assistant_available() -> bool:
    return openai_configured()


class SuggestedCleaningJob(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    description: str = Field(min_length=3, max_length=500)
    zone_hint: str | None = Field(default=None, max_length=120)
    estimated_minutes: int = Field(ge=5, le=120)
    minimum_chunk_minutes: int = Field(ge=5, le=30, default=10)
    maximum_chunk_minutes: int = Field(ge=10, le=60, default=20)
    recurrence: Literal["daily", "weekly", "biweekly", "monthly", "quarterly"]
    priority: Literal["low", "medium", "high"]
    effort_level: Literal["tiny", "small", "medium", "large"]


class CleaningJobInventory(BaseModel):
    summary: str = Field(min_length=3, max_length=240)
    suggested_jobs: list[SuggestedCleaningJob] = Field(default_factory=list, max_length=20)


class AssistantIntent(BaseModel):
    command_key: str | None = Field(default=None, max_length=160)
    parameters: dict[str, Any] = Field(default_factory=dict)
    confidence: float = Field(default=0, ge=0, le=1)


class AssistantIntentResponse(BaseModel):
    summary: str = Field(default="", max_length=4000)
    intent: AssistantIntent | None = None
    proposals: list[dict[str, Any]] = Field(default_factory=list)


def generate_ai_response(*, user_text: str, context: dict[str, Any], model: str | None = None, system_prompt: str | None = None) -> dict[str, Any]:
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
            {"role": "system", "content": system_prompt or SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        response_format={"type": "json_object"},
    )
    content = response.choices[0].message.content or "{}"
    parsed = json.loads(content)
    if not isinstance(parsed, dict):
        raise RuntimeError("OpenAI response was not a JSON object.")
    return scrub_secrets(parsed)


def generate_ai_intent_response(*, user_text: str, context: dict[str, Any], commands: list[dict[str, Any]], model: str | None = None) -> dict[str, Any]:
    if not ai_assistant_available():
        raise RuntimeError("OPENAI_API_KEY is not configured.")

    try:
        openai_module = importlib.import_module("openai")
    except ImportError as exc:  # pragma: no cover - depends on local optional package.
        raise RuntimeError("The openai Python package is not installed.") from exc

    client = openai_module.OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
    model_name = model or os.environ.get("AI_ASSISTANT_MODEL") or "gpt-4.1-mini"
    command_payload = [
        {
            "command_key": command.get("command_key"),
            "title": command.get("title"),
            "description": command.get("description"),
            "category": command.get("category"),
        }
        for command in commands
    ]
    prompt = json.dumps(
        {
            "user_message": user_text,
            "available_commands": command_payload,
            "local_context": scrub_secrets(context),
        },
        default=str,
    )
    response = client.chat.completions.create(  # pragma: no cover - exercised only with optional API key.
        model=model_name,
        messages=[
            {"role": "system", "content": INTENT_PROMPT},
            {"role": "user", "content": prompt},
        ],
        response_format={"type": "json_object"},
    )
    content = response.choices[0].message.content or "{}"
    parsed = json.loads(content)
    if not isinstance(parsed, dict):
        raise RuntimeError("OpenAI response was not a JSON object.")
    validated = AssistantIntentResponse.model_validate(parsed)
    allowed = {str(command.get("command_key")) for command in commands}
    if validated.intent and validated.intent.command_key and validated.intent.command_key not in allowed:
        validated.intent.command_key = None
        validated.intent.confidence = 0
    return scrub_secrets(validated.model_dump())


CLEANING_INVENTORY_PROMPT = """You are helping build a complete cleaning checklist for one room of a home.
Look at the photo(s) and list every recurring cleaning task that applies to this room — what you see and what is reasonable to assume needs doing in a room of this type.
Each task should be specific and action-oriented. Not "clean the kitchen" — instead "wipe down counters", "sweep floor", "clean inside microwave", etc.
Suggest a recurrence cadence that matches the job's nature: high-touch surfaces weekly, deep tasks monthly or quarterly.
Skip tasks already in the user's existing job list. Avoid duplicates.
Be practical — these will be scheduled as small daily/weekly chunks, so suggest jobs that can fit into 10-30 minute work sessions.
Output JSON matching this schema exactly:
{"summary": string, "suggested_jobs": [{"title": string, "description": string, "zone_hint": string|null, "estimated_minutes": integer, "minimum_chunk_minutes": integer, "maximum_chunk_minutes": integer, "recurrence": "daily"|"weekly"|"biweekly"|"monthly"|"quarterly", "priority": "low"|"medium"|"high", "effort_level": "tiny"|"small"|"medium"|"large"}]}.
Do not include observations, scores, cleanliness ratings, mess judgments, or anything outside the JSON object."""


def _clamp_int(value: Any, minimum: int, maximum: int, default: int) -> int:
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError):
        number = default
    return max(minimum, min(maximum, number))


def _prepare_cleaning_inventory_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if "suggested_jobs" not in payload and "jobs" in payload:
        payload["suggested_jobs"] = payload.get("jobs")
    jobs = payload.get("suggested_jobs") if isinstance(payload.get("suggested_jobs"), list) else []
    cleaned_jobs: list[dict[str, Any]] = []
    allowed_recurrences = {"daily", "weekly", "biweekly", "monthly", "quarterly"}
    allowed_priorities = {"low", "medium", "high"}
    allowed_efforts = {"tiny", "small", "medium", "large"}
    for raw_job in jobs[:20]:
        if not isinstance(raw_job, dict):
            continue
        estimated = _clamp_int(raw_job.get("estimated_minutes"), 5, 120, 20)
        minimum = _clamp_int(raw_job.get("minimum_chunk_minutes"), 5, 30, min(10, estimated))
        maximum = _clamp_int(raw_job.get("maximum_chunk_minutes"), 10, 60, max(20, minimum))
        if maximum < minimum:
            maximum = min(60, max(10, minimum))
        cleaned_jobs.append(
            {
                "title": str(raw_job.get("title") or "Cleaning task").strip()[:120],
                "description": str(raw_job.get("description") or "Recurring room cleaning task.").strip()[:500],
                "zone_hint": str(raw_job["zone_hint"]).strip()[:120] if raw_job.get("zone_hint") else None,
                "estimated_minutes": estimated,
                "minimum_chunk_minutes": minimum,
                "maximum_chunk_minutes": maximum,
                "recurrence": raw_job.get("recurrence") if raw_job.get("recurrence") in allowed_recurrences else "monthly",
                "priority": raw_job.get("priority") if raw_job.get("priority") in allowed_priorities else "medium",
                "effort_level": raw_job.get("effort_level") if raw_job.get("effort_level") in allowed_efforts else "small",
            }
        )
    return {
        "summary": str(payload.get("summary") or "Suggested recurring cleaning jobs for this room.").strip()[:240],
        "suggested_jobs": cleaned_jobs,
    }


def _encode_image_for_openai(path: Path) -> str:
    try:
        from PIL import Image
    except ImportError as exc:  # pragma: no cover - dependency is installed in the app environment.
        raise RuntimeError("The Pillow Python package is not installed.") from exc

    with Image.open(path) as image:
        image.thumbnail((2048, 2048))
        if image.mode not in {"RGB", "L"}:
            image = image.convert("RGB")
        buffer = BytesIO()
        image.save(buffer, format="JPEG", quality=85, optimize=True)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def generate_cleaning_job_inventory(
    *,
    image_paths: list[Path],
    room_name: str,
    room_type: str,
    existing_job_titles: list[str],
    model: str | None = None,
) -> dict[str, Any]:
    if not ai_assistant_available():
        raise RuntimeError("OPENAI_API_KEY is not configured.")
    if not image_paths:
        raise RuntimeError("At least one room photo is required for cleaning job inventory generation.")
    if len(image_paths) > 5:
        raise RuntimeError("Cleaning job inventory generation supports up to 5 photos at a time.")

    try:
        openai_module = importlib.import_module("openai")
    except ImportError as exc:  # pragma: no cover - depends on local optional package.
        raise RuntimeError("The openai Python package is not installed.") from exc

    client = openai_module.OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
    model_name = model or os.environ.get("HOUSEWORK_VISION_MODEL") or "gpt-4o-mini"
    room_context = scrub_secrets(
        {
            "room_name": room_name,
            "room_type": room_type,
            "existing_job_titles": existing_job_titles,
            "photo_count": len(image_paths),
        }
    )
    user_content: list[dict[str, Any]] = [
        {
            "type": "text",
            "text": json.dumps(room_context, default=str),
        }
    ]
    for path in image_paths:
        encoded = _encode_image_for_openai(path)
        user_content.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{encoded}"},
            }
        )

    response = client.chat.completions.create(  # pragma: no cover - exercised only with optional API key.
        model=model_name,
        messages=[
            {"role": "system", "content": CLEANING_INVENTORY_PROMPT},
            {"role": "user", "content": user_content},
        ],
        response_format={"type": "json_object"},
    )
    content = response.choices[0].message.content or "{}"
    parsed = json.loads(content)
    if not isinstance(parsed, dict):
        raise RuntimeError("OpenAI response was not a JSON object.")
    inventory = CleaningJobInventory.model_validate(_prepare_cleaning_inventory_payload(parsed))
    return scrub_secrets(inventory.model_dump())
