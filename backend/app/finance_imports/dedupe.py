from __future__ import annotations

import hashlib
import re
from datetime import date

from sqlmodel import Session, select

from ..models import FinanceImportRun, Transaction


SUCCESSFUL_IMPORT_STATUSES = {"imported", "imported_with_review"}


def normalize_description(value: str | None) -> str:
    text = (value or "").lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return " ".join(text.split())


def make_source_row_hash(
    account_id: int | None,
    parsed_date: date | None,
    parsed_amount: float | None,
    description: str | None,
    currency: str | None,
) -> str:
    amount = "" if parsed_amount is None else f"{parsed_amount:.2f}"
    payload = "|".join(
        [
            str(account_id or ""),
            parsed_date.isoformat() if parsed_date else "",
            amount,
            normalize_description(description),
            (currency or "").upper(),
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def successful_file_hash_exists(session: Session, file_hash: str) -> bool:
    statement = select(FinanceImportRun).where(
        FinanceImportRun.file_hash == file_hash,
        FinanceImportRun.status.in_(SUCCESSFUL_IMPORT_STATUSES),
    )
    return session.exec(statement).first() is not None


def is_duplicate_transaction(
    session: Session,
    *,
    account_id: int | None,
    parsed_date: date | None,
    parsed_amount: float | None,
    description: str | None,
    source_row_hash: str | None,
) -> bool:
    if source_row_hash:
        existing_hash = session.exec(select(Transaction).where(Transaction.source_row_hash == source_row_hash)).first()
        if existing_hash is not None:
            return True

    if account_id is None or parsed_date is None or parsed_amount is None:
        return False

    normalized = normalize_description(description)
    candidates = session.exec(
        select(Transaction).where(
            Transaction.account_id == account_id,
            Transaction.date == parsed_date,
            Transaction.amount == parsed_amount,
        )
    ).all()
    for transaction in candidates:
        candidate_description = normalize_description(transaction.description)
        if candidate_description == normalized:
            return True
        if normalized and (normalized in candidate_description or candidate_description in normalized):
            return True
    return False
