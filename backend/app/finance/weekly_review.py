from __future__ import annotations

from datetime import timedelta

from sqlmodel import Session, select

from ..models import FinanceImportRun, FinancialAccount, ImportedTransactionRaw, StatementTransactionRaw, Transaction, utc_now


def recent_import_exists(session: Session, account_name: str, *, days: int = 7) -> bool:
    cutoff = utc_now() - timedelta(days=days)
    account = session.exec(select(FinancialAccount).where(FinancialAccount.name == account_name)).first()
    runs = session.exec(
        select(FinanceImportRun).where(
            FinanceImportRun.status.in_(["imported", "imported_with_review"]),
            FinanceImportRun.finished_at != None,  # noqa: E711
            FinanceImportRun.finished_at >= cutoff,
        )
    ).all()
    return any(
        (account is not None and run.final_account_id == account.id) or run.detected_account_name == account_name
        for run in runs
    )


def finance_review_counts(session: Session) -> dict[str, int]:
    return {
        "failed_imports": len(list(session.exec(select(FinanceImportRun).where(FinanceImportRun.status == "failed")).all())),
        "needs_mapping": len(list(session.exec(select(FinanceImportRun).where(FinanceImportRun.status == "needs_mapping")).all())),
        "raw_rows_needing_review": len(list(session.exec(select(ImportedTransactionRaw).where(ImportedTransactionRaw.status == "needs_review")).all())),
        "statement_rows_needing_review": len(list(session.exec(select(StatementTransactionRaw).where(StatementTransactionRaw.status == "needs_review")).all())),
        "uncategorized_transactions": len(
            list(session.exec(select(Transaction).where(Transaction.source == "file_import", Transaction.category_id == None)).all())  # noqa: E711
        ),
    }
