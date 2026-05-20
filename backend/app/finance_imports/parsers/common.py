from __future__ import annotations

import csv
import re
from datetime import date, datetime
from io import StringIO
from pathlib import Path


def clean_header(value: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", "", (value or "").lower())


def parse_date(value: str | None) -> date | None:
    text = (value or "").strip()
    if not text:
        return None
    for fmt in (
        "%Y-%m-%d",
        "%m/%d/%Y",
        "%d/%m/%Y",
        "%d-%b-%y",
        "%d-%B-%y",
        "%d %b %y",
        "%d %B %y",
        "%b %d %Y",
        "%b %d, %Y",
        "%B %d %Y",
        "%B %d, %Y",
    ):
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


def read_csv_dict_rows(file_path: Path) -> list[dict[str, str]]:
    text = file_path.read_text(encoding="utf-8-sig")
    lines = text.splitlines()
    header_index = _find_transaction_header_index(lines)
    if header_index is None:
        return []
    csv_text = "\n".join(lines[header_index:]) + "\n"
    try:
        dialect = csv.Sniffer().sniff(csv_text[:4096])
    except csv.Error:
        dialect = csv.excel
    try:
        table = list(csv.reader(StringIO(csv_text), dialect=dialect, strict=True))
    except csv.Error as exc:
        raise ValueError(f"CSV parse error: {exc}") from exc
    if not table:
        return []
    fieldnames = [field.strip() for field in table[0]]
    if not any(fieldnames):
        return []
    rows: list[dict[str, str]] = []
    for values in table[1:]:
        if not any((value or "").strip() for value in values):
            continue
        if len(values) != len(fieldnames):
            raise ValueError("CSV parse error: row column count does not match header.")
        rows.append(dict(zip(fieldnames, values, strict=True)))
    return rows


def _find_transaction_header_index(lines: list[str]) -> int | None:
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            cells = next(csv.reader([line]))
        except csv.Error:
            continue
        cleaned = {clean_header(cell) for cell in cells}
        has_date = bool(cleaned & {"date", "transactiondate", "posteddate", "postdate"})
        has_amount = bool(cleaned & {"amount", "transactionamount", "debit", "credit", "withdrawal", "withdrawals", "deposit", "deposits"})
        if has_date and has_amount:
            return index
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
