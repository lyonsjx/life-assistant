from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from sqlmodel import Session, select

from ..models import AccountImportAlias, FinancialAccount


@dataclass
class AccountDetection:
    account: FinancialAccount | None
    confidence: float
    reason: str


DEFAULT_FILENAME_HINTS = [
    ("chequing", "TD Chequing"),
    ("checking", "TD Chequing"),
    ("infinite", "TD Infinite Visa"),
    ("visa infinite", "TD Infinite Visa"),
    ("td infinite", "TD Infinite Visa"),
    ("usd", "TD USD Visa"),
    ("amex", "American Express"),
    ("american express", "American Express"),
]


def _find_account_by_name(session: Session, name: str) -> FinancialAccount | None:
    return session.exec(select(FinancialAccount).where(FinancialAccount.name == name)).first()


def _text_matches(alias_type: str, alias_value: str, *, filename: str, text: str, hints: list[str]) -> bool:
    value = alias_value.lower().strip()
    if alias_type == "filename_contains":
        return value in filename
    if alias_type == "pdf_text_contains":
        return value in text
    if alias_type == "account_last4":
        return value and value in text
    if alias_type == "manual":
        return value in filename or value in text or value in " ".join(hints).lower()
    return value in filename or value in text


def detect_account(
    session: Session,
    file_path: Path,
    *,
    extracted_text: str | None = None,
    account_hints: list[str] | None = None,
) -> AccountDetection:
    filename = file_path.name.lower()
    text = (extracted_text or "").lower()
    hints = [hint.lower() for hint in (account_hints or [])]

    aliases = list(
        session.exec(
            select(AccountImportAlias)
            .where(AccountImportAlias.active == True)  # noqa: E712
            .order_by(AccountImportAlias.priority, AccountImportAlias.created_at)
        ).all()
    )
    for alias in aliases:
        if _text_matches(alias.alias_type, alias.alias_value, filename=filename, text=text, hints=hints):
            account = session.get(FinancialAccount, alias.account_id)
            if account is not None and account.active:
                return AccountDetection(account=account, confidence=0.95, reason=f"Matched alias {alias.alias_type}:{alias.alias_value}")

    joined_hints = " ".join(hints)
    combined = " ".join([filename, text, joined_hints])
    for needle, account_name in DEFAULT_FILENAME_HINTS:
        if needle in combined:
            account = _find_account_by_name(session, account_name)
            if account is not None and account.active:
                return AccountDetection(account=account, confidence=0.8, reason=f"Matched default hint {needle}")

    return AccountDetection(account=None, confidence=0, reason="No account alias or default hint matched")
