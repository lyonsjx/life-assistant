from __future__ import annotations

import json
import os
from typing import Any


SECRET_MARKERS = {
    "api_key",
    "apikey",
    "access_token",
    "refresh_token",
    "client_secret",
    "password",
    "secret",
    "token",
    "mfa",
    "cookie",
    "session",
    "encryption_key",
}


DISALLOWED_ACTION_TYPES = {
    "delete_database",
    "delete_backup",
    "delete_finance_transaction",
    "delete_uploaded_photo",
    "disconnect_google_calendar",
    "disconnect_garmin",
    "restore_backup",
    "change_encryption_keys",
    "modify_env",
    "run_arbitrary_shell_command",
    "scrape_bank_website",
    "send_email",
    "make_payment",
    "transfer_money",
}


ALLOWED_ACTION_TYPES = {
    "create_action_item",
    "create_schedule_request",
    "update_schedule_request",
    "create_reminder",
    "dismiss_review_item",
    "resolve_review_item",
    "create_meal_plan",
    "generate_grocery_list",
    "create_shopping_trip_request",
    "create_meal_prep_request",
    "create_housework_job",
    "create_housework_schedule_request",
    "create_fitness_schedule_request",
    "run_garmin_sync",
    "run_finance_scan",
    "run_google_calendar_sync",
    "run_insights",
    "run_backup",
    "open_route",
    "reschedule_blocks_to_window",
}


def has_secret_key(value: Any) -> bool:
    if isinstance(value, dict):
        for key, nested in value.items():
            normalized = str(key).lower()
            if any(marker in normalized for marker in SECRET_MARKERS):
                return True
            if has_secret_key(nested):
                return True
    if isinstance(value, list):
        return any(has_secret_key(item) for item in value)
    return False


def scrub_secrets(value: Any) -> Any:
    if isinstance(value, dict):
        scrubbed: dict[str, Any] = {}
        for key, nested in value.items():
            normalized = str(key).lower()
            if any(marker in normalized for marker in SECRET_MARKERS):
                scrubbed[key] = "[redacted]"
            else:
                scrubbed[key] = scrub_secrets(nested)
        return scrubbed
    if isinstance(value, list):
        return [scrub_secrets(item) for item in value]
    return value


def safe_json(value: Any) -> str:
    return json.dumps(scrub_secrets(value), default=str, sort_keys=True)


def openai_configured() -> bool:
    return bool(os.getenv("OPENAI_API_KEY"))
