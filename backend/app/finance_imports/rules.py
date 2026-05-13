from __future__ import annotations

from sqlmodel import Session, select

from ..models import TransactionImportRule


def apply_import_rules(
    session: Session,
    *,
    merchant: str | None,
    description: str | None,
    amount: float | None,
    account_id: int | None,
) -> tuple[int | None, str | None]:
    merchant_text = (merchant or "").lower()
    description_text = (description or "").lower()
    rules = list(
        session.exec(
            select(TransactionImportRule)
            .where(TransactionImportRule.active == True)  # noqa: E712
            .order_by(TransactionImportRule.created_at)
        ).all()
    )
    for rule in rules:
        if rule.account_id is not None and rule.account_id != account_id:
            continue
        if rule.amount_min is not None and (amount is None or amount < rule.amount_min):
            continue
        if rule.amount_max is not None and (amount is None or amount > rule.amount_max):
            continue
        if rule.merchant_contains and rule.merchant_contains.lower() not in merchant_text:
            continue
        if rule.description_contains and rule.description_contains.lower() not in description_text:
            continue
        return rule.category_id, rule.transaction_type
    return None, None
