from __future__ import annotations

import csv
from pathlib import Path

from .base import ParsedResult, ParsedTransactionRow
from .common import infer_transaction_type, parse_date, parse_money, pick


class GenericCsvParser:
    parser_name = "generic_csv"
    detected_institution = None
    detected_format = "csv"

    def can_parse(self, file_path: Path, extracted_text: str | None = None, filename: str | None = None) -> float:
        return 0.25 if file_path.suffix.lower() == ".csv" else 0

    def parse(self, file_path: Path, account_hint: str | None = None) -> ParsedResult:
        with file_path.open("r", encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            rows = [dict(row) for row in reader] if reader.fieldnames else []

        parsed_rows: list[ParsedTransactionRow] = []
        warnings: list[str] = []
        for row in rows:
            parsed_date = parse_date(pick(row, "Date", "Transaction Date", "Posted Date"))
            description = pick(row, "Description", "Name", "Merchant", "Memo")
            amount = parse_money(pick(row, "Amount", "Debit", "Credit"))
            currency = (pick(row, "Currency") or "CAD").upper()
            confidence = 0.7 if parsed_date and description and amount is not None else 0.3
            if confidence < 0.6:
                warnings.append("Unknown CSV layout needs review or future column mapping.")
            parsed_rows.append(
                ParsedTransactionRow(
                    parsed_date=parsed_date,
                    parsed_description=description,
                    parsed_amount=amount,
                    parsed_currency=currency,
                    parsed_transaction_type=infer_transaction_type(description, amount, is_credit_card=False),
                    raw_row={key: value for key, value in row.items() if key is not None},
                    raw_text=", ".join(f"{key}: {value}" for key, value in row.items() if key is not None),
                    confidence_score=confidence,
                )
            )

        return ParsedResult(
            parser_name=self.parser_name,
            detected_format=self.detected_format,
            transactions=parsed_rows,
            warnings=warnings,
            confidence_score=0.5 if warnings else 0.7,
        )
