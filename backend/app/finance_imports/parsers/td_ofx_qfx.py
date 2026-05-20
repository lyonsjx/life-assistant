from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from .base import ParsedResult, ParsedTransactionRow
from .common import infer_transaction_type


class TDOfxQfxParser:
    parser_name = "td_ofx_qfx"
    detected_institution = "TD"
    detected_format = "ofx_qfx"

    def can_parse(self, file_path: Path, extracted_text: str | None = None, filename: str | None = None) -> float:
        return 0.75 if file_path.suffix.lower() in {".ofx", ".qfx"} else 0

    def parse(self, file_path: Path, account_hint: str | None = None) -> ParsedResult:
        text = file_path.read_text(encoding="utf-8", errors="ignore")
        account_hints = []
        account_id = self._tag(text, "ACCTID") or self._tag(text, "ACCTFROM")
        account_currency = (self._tag(text, "CURDEF") or "CAD").upper()
        if account_id:
            account_hints.append(account_id)
        transactions = []
        for block in re.findall(r"<STMTTRN>(.*?)(?=<STMTTRN>|</BANKTRANLIST>|</CCSTMTTRNRS>|$)", text, flags=re.I | re.S):
            amount = self._float_tag(block, "TRNAMT")
            name = self._tag(block, "NAME")
            memo = self._tag(block, "MEMO")
            description = " ".join(part for part in [name, memo] if part)
            parsed_date = self._date_tag(block, "DTPOSTED") or self._date_tag(block, "DTUSER")
            transaction_type = infer_transaction_type(description, amount, is_credit_card=False)
            transactions.append(
                ParsedTransactionRow(
                    parsed_date=parsed_date,
                    parsed_posted_date=parsed_date,
                    parsed_description=description or name or memo,
                    parsed_merchant=name,
                    parsed_amount=amount,
                    parsed_currency=(self._tag(block, "CURDEF") or self._tag(block, "CURSYM") or account_currency).upper(),
                    parsed_transaction_type=transaction_type,
                    raw_text=block.strip(),
                    confidence_score=0.8 if parsed_date and amount is not None else 0.4,
                    external_transaction_key=self._tag(block, "FITID"),
                )
            )
        return ParsedResult(
            parser_name=self.parser_name,
            detected_institution=self.detected_institution,
            detected_format=self.detected_format,
            account_hints=account_hints,
            transactions=transactions,
            confidence_score=0.75 if transactions else 0.35,
            warnings=[] if transactions else ["No OFX transactions found."],
        )

    def _tag(self, text: str, tag: str) -> str | None:
        match = re.search(rf"<{tag}>([^<\r\n]+)", text, flags=re.I)
        return match.group(1).strip() if match else None

    def _float_tag(self, text: str, tag: str) -> float | None:
        value = self._tag(text, tag)
        if value is None:
            return None
        try:
            return float(value)
        except ValueError:
            return None

    def _date_tag(self, text: str, tag: str):
        value = self._tag(text, tag)
        if not value:
            return None
        match = re.match(r"(\d{4})(\d{2})(\d{2})", value)
        if not match:
            return None
        return datetime.strptime("".join(match.groups()), "%Y%m%d").date()
