from __future__ import annotations

import re
from datetime import date, datetime


def clean_header(value: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", "", (value or "").lower())


def parse_date(value: str | None) -> date | None:
    text = (value or "").strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%b %d %Y", "%b %d, %Y", "%B %d %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    match = re.search(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", text)
    if match:
        year, month, day = (int(part) for part in match.groups())
        return date(year, month, day)
    return None


def parse_money(value: str | None) -> float | None:
    text = (value or "").strip()
    if not text:
        return None
    negative = text.startswith("(") and text.endswith(")")
    text = text.replace("$", "").replace("CAD", "").replace("USD", "").replace(",", "").replace("(", "").replace(")", "").strip()
    try:
        amount = float(text)
    except ValueError:
        return None
    return -amount if negative else amount


def pick(row: dict[str, str], *names: str) -> str | None:
    cleaned = {clean_header(key): value for key, value in row.items()}
    for name in names:
        value = cleaned.get(clean_header(name))
        if value not in (None, ""):
            return value
    return None


def infer_transaction_type(description: str | None, amount: float | None, is_credit_card: bool) -> str:
    text = (description or "").lower()
    if "payment" in text:
        return "payment"
    if "refund" in text or "credit" in text:
        return "refund"
    if "interest" in text:
        return "interest"
    if "fee" in text:
        return "fee"
    if amount is None:
        return "unknown"
    if is_credit_card:
        return "expense" if amount < 0 else "payment"
    return "income" if amount > 0 else "expense"
