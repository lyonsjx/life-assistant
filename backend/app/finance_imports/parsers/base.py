from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Protocol


@dataclass
class ParsedTransactionRow:
    parsed_date: date | None
    parsed_description: str | None
    parsed_amount: float | None
    parsed_posted_date: date | None = None
    parsed_merchant: str | None = None
    parsed_currency: str | None = None
    parsed_balance: float | None = None
    parsed_transaction_type: str | None = None
    raw_row: dict[str, str] = field(default_factory=dict)
    raw_text: str | None = None
    confidence_score: float = 0.75
    external_transaction_key: str | None = None


@dataclass
class ParsedStatement:
    institution: str | None = None
    statement_type: str = "unknown_pdf"
    statement_period_start: date | None = None
    statement_period_end: date | None = None
    statement_date: date | None = None
    payment_due_date: date | None = None
    new_balance: float | None = None
    minimum_payment_due: float | None = None
    account_last4: str | None = None
    currency: str | None = "CAD"


@dataclass
class ParsedResult:
    parser_name: str
    detected_institution: str | None = None
    detected_format: str | None = None
    account_hints: list[str] = field(default_factory=list)
    statement: ParsedStatement | None = None
    transactions: list[ParsedTransactionRow] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    confidence_score: float = 0.75


class FinanceParser(Protocol):
    parser_name: str
    detected_institution: str | None
    detected_format: str | None

    def can_parse(self, file_path: Path, extracted_text: str | None = None, filename: str | None = None) -> float:
        ...

    def parse(self, file_path: Path, account_hint: str | None = None) -> ParsedResult:
        ...
