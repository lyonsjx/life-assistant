from __future__ import annotations

import re
from pathlib import Path

from .base import ParsedResult, ParsedStatement, ParsedTransactionRow
from .common import parse_date, parse_money


class AmexPdfParser:
    parser_name = "amex_pdf"
    detected_institution = "American Express"
    detected_format = "pdf"

    def can_parse(self, file_path: Path, extracted_text: str | None = None, filename: str | None = None) -> float:
        text = (extracted_text or "").lower()
        name = (filename or file_path.name).lower()
        if "american express" in text or "amex" in text:
            return 0.95
        if file_path.suffix.lower() == ".pdf" and ("amex" in name or "americanexpress" in name):
            return 0.7
        return 0

    def parse(self, file_path: Path, account_hint: str | None = None) -> ParsedResult:
        text = self.extract_text(file_path)
        statement = self._parse_statement_metadata(text)
        rows = self._parse_transaction_lines(text, statement.currency or "CAD")
        return ParsedResult(
            parser_name=self.parser_name,
            detected_institution=self.detected_institution,
            detected_format=self.detected_format,
            account_hints=["American Express", statement.account_last4 or ""],
            statement=statement,
            transactions=rows,
            warnings=[] if rows else ["No Amex transaction rows found in PDF text."],
            confidence_score=0.8 if rows or statement.new_balance is not None else 0.45,
        )

    def extract_text(self, file_path: Path) -> str:
        try:
            import pdfplumber
        except ImportError as exc:  # pragma: no cover - dependency is installed in normal setup
            raise RuntimeError("pdfplumber is required for PDF import") from exc

        with pdfplumber.open(str(file_path)) as pdf:
            return "\n".join(page.extract_text() or "" for page in pdf.pages)

    def _parse_statement_metadata(self, text: str) -> ParsedStatement:
        last4 = self._first_group(text, r"(?:Account|Card)\s+Ending\s+(\d{4})")
        due_text = self._first_group(text, r"Payment Due Date\s+([A-Za-z]+\s+\d{1,2},?\s+\d{4}|\d{1,2}/\d{1,2}/\d{4})")
        balance_text = self._first_group(text, r"New Balance\s+\$?([\d,]+\.\d{2})")
        minimum_text = self._first_group(text, r"Minimum Payment Due\s+\$?([\d,]+\.\d{2})")
        period_match = re.search(
            r"(?:Statement Period|Transactions?)\s+([A-Za-z]+\s+\d{1,2},?\s+\d{4}|\d{1,2}/\d{1,2}/\d{4})\s*(?:-|to)\s*([A-Za-z]+\s+\d{1,2},?\s+\d{4}|\d{1,2}/\d{1,2}/\d{4})",
            text,
            flags=re.I,
        )
        currency = "USD" if re.search(r"\bUSD\b|US Dollar", text, flags=re.I) else "CAD"
        return ParsedStatement(
            institution=self.detected_institution,
            statement_type="statement" if "new balance" in text.lower() else "activity_pdf",
            statement_period_start=parse_date(period_match.group(1)) if period_match else None,
            statement_period_end=parse_date(period_match.group(2)) if period_match else None,
            statement_date=parse_date(self._first_group(text, r"Statement Date\s+([A-Za-z]+\s+\d{1,2},?\s+\d{4}|\d{1,2}/\d{1,2}/\d{4})")),
            payment_due_date=parse_date(due_text),
            new_balance=parse_money(balance_text),
            minimum_payment_due=parse_money(minimum_text),
            account_last4=last4,
            currency=currency,
        )

    def _parse_transaction_lines(self, text: str, currency: str) -> list[ParsedTransactionRow]:
        rows: list[ParsedTransactionRow] = []
        pattern = re.compile(
            r"^(\d{1,2}/\d{1,2}/\d{4}|[A-Za-z]{3,9}\s+\d{1,2})\s+"
            r"(?:(\d{1,2}/\d{1,2}/\d{4}|[A-Za-z]{3,9}\s+\d{1,2})\s+)?"
            r"(.+?)\s+(-?\$?[\d,]+\.\d{2}|\(\$?[\d,]+\.\d{2}\))$",
            flags=re.I,
        )
        current_year = self._statement_year(text)
        for raw_line in text.splitlines():
            line = " ".join(raw_line.split())
            match = pattern.match(line)
            if not match:
                continue
            date_text, posted_text, description, amount_text = match.groups()
            parsed_date = parse_date(self._with_year(date_text, current_year))
            posted_date = parse_date(self._with_year(posted_text, current_year)) if posted_text else None
            amount = parse_money(amount_text)
            description_lower = description.lower()
            parsed_type = "purchase"
            if "payment" in description_lower:
                parsed_type = "payment"
                amount = abs(amount or 0)
            elif "refund" in description_lower or "credit" in description_lower:
                parsed_type = "refund"
                amount = abs(amount or 0)
            elif "fee" in description_lower:
                parsed_type = "fee"
                amount = -abs(amount or 0)
            elif "interest" in description_lower:
                parsed_type = "interest"
                amount = -abs(amount or 0)
            elif amount is not None:
                amount = -abs(amount)

            rows.append(
                ParsedTransactionRow(
                    parsed_date=parsed_date,
                    parsed_posted_date=posted_date,
                    parsed_description=description,
                    parsed_merchant=description,
                    parsed_amount=amount,
                    parsed_currency=currency,
                    parsed_transaction_type=parsed_type,
                    raw_text=line,
                    confidence_score=0.65 if parsed_date and amount is not None else 0.35,
                )
            )
        return rows

    def _first_group(self, text: str, pattern: str) -> str | None:
        match = re.search(pattern, text, flags=re.I)
        return match.group(1).strip() if match else None

    def _statement_year(self, text: str) -> int | None:
        match = re.search(r"\b(20\d{2})\b", text)
        return int(match.group(1)) if match else None

    def _with_year(self, value: str | None, year: int | None) -> str | None:
        if not value or re.search(r"\b20\d{2}\b", value) or year is None:
            return value
        return f"{value} {year}"
