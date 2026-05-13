from __future__ import annotations

import csv
from pathlib import Path

from .base import ParsedResult, ParsedTransactionRow
from .common import infer_transaction_type, parse_date, parse_money, pick


class TDCsvParser:
    parser_name = "td_csv"
    detected_institution = "TD"
    detected_format = "csv"

    def can_parse(self, file_path: Path, extracted_text: str | None = None, filename: str | None = None) -> float:
        name = (filename or file_path.name).lower()
        if file_path.suffix.lower() != ".csv":
            return 0
        if any(token in name for token in ["td", "chequing", "checking", "infinite", "visa", "usd"]):
            return 0.8
        try:
            with file_path.open("r", encoding="utf-8-sig", newline="") as file:
                sample = file.read(2048).lower()
        except OSError:
            return 0
        header_score = 0.4 if "date" in sample and ("debit" in sample or "credit" in sample or "amount" in sample) else 0
        return header_score

    def parse(self, file_path: Path, account_hint: str | None = None) -> ParsedResult:
        rows = self._read_rows(file_path)
        filename = file_path.name.lower()
        hint = (account_hint or "").lower()
        account_context = f"{filename} {hint}"
        is_credit_card = any(token in account_context for token in ["visa", "infinite", "card", "amex"])
        is_usd = "usd" in account_context
        account_hints = []
        if "chequing" in filename or "checking" in filename:
            account_hints.append("TD Chequing")
        if "infinite" in filename:
            account_hints.append("TD Infinite Visa")
        if is_usd:
            account_hints.append("TD USD Visa")

        parsed_rows: list[ParsedTransactionRow] = []
        warnings: list[str] = []
        for row in rows:
            parsed_date = parse_date(pick(row, "Date", "Transaction Date"))
            parsed_posted_date = parse_date(pick(row, "Posted Date", "Post Date"))
            description = pick(row, "Description", "Name", "Merchant", "Transaction Description")
            debit = parse_money(pick(row, "Debit", "Withdrawal", "Withdrawals"))
            credit = parse_money(pick(row, "Credit", "Deposit", "Deposits"))
            amount = parse_money(pick(row, "Amount", "Transaction Amount"))
            balance = parse_money(pick(row, "Balance"))
            currency = (pick(row, "Currency") or ("USD" if is_usd else "CAD")).upper()

            if debit is not None or credit is not None:
                amount = (credit or 0) - (debit or 0)
            elif amount is not None and is_credit_card:
                description_text = (description or "").lower()
                if "payment" in description_text or "refund" in description_text or "credit" in description_text:
                    amount = abs(amount)
                elif amount > 0:
                    amount = -amount

            confidence = 0.85 if parsed_date and description and amount is not None else 0.35
            if confidence < 0.6:
                warnings.append("One or more rows could not be confidently mapped.")

            parsed_rows.append(
                ParsedTransactionRow(
                    parsed_date=parsed_date,
                    parsed_posted_date=parsed_posted_date,
                    parsed_description=description,
                    parsed_merchant=description,
                    parsed_amount=amount,
                    parsed_currency=currency,
                    parsed_balance=balance,
                    parsed_transaction_type=infer_transaction_type(description, amount, is_credit_card),
                    raw_row={key: value for key, value in row.items() if key is not None},
                    raw_text=", ".join(f"{key}: {value}" for key, value in row.items() if key is not None),
                    confidence_score=confidence,
                )
            )

        confidence_score = 0.85 if parsed_rows and not warnings else 0.45
        return ParsedResult(
            parser_name=self.parser_name,
            detected_institution=self.detected_institution,
            detected_format=self.detected_format,
            account_hints=account_hints,
            transactions=parsed_rows,
            warnings=warnings,
            confidence_score=confidence_score,
        )

    def _read_rows(self, file_path: Path) -> list[dict[str, str]]:
        with file_path.open("r", encoding="utf-8-sig", newline="") as file:
            sample = file.read(4096)
            file.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample)
            except csv.Error:
                dialect = csv.excel
            reader = csv.DictReader(file, dialect=dialect)
            if not reader.fieldnames:
                return []
            return [dict(row) for row in reader]
