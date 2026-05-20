from __future__ import annotations

import json
from datetime import date

from sqlmodel import Session, select

from ..models import FinanceImportRun, ImportedTransactionRaw, utc_now


DEMO_FINANCE_REVIEW_FILENAME = "[Demo] mobile finance review.csv"

DEMO_REVIEW_ROWS = [
    ("demo-finance-review-coffee-v1", "[Demo] Coffee shop", -4.50, "debit"),
    ("demo-finance-review-grocery-v1", "[Demo] Grocery", -87.32, "debit"),
    ("demo-finance-review-transit-v1", "[Demo] Transit pass", -12.00, "debit"),
    ("demo-finance-review-payroll-v1", "[Demo] Payroll deposit", 1450.00, "credit"),
]


def seed_demo_finance_review_data(session: Session) -> FinanceImportRun:
    run = session.exec(select(FinanceImportRun).where(FinanceImportRun.original_filename == DEMO_FINANCE_REVIEW_FILENAME)).first()
    if run is None:
        run = FinanceImportRun(
            original_filename=DEMO_FINANCE_REVIEW_FILENAME,
            stored_filename="demo-mobile-finance-review.csv",
            file_extension=".csv",
            status="needs_review",
            detected_institution="Demo Bank",
            detected_format="demo_csv",
            parser_name="demo_finance_review_seed",
            rows_found=len(DEMO_REVIEW_ROWS),
            rows_needing_review=len(DEMO_REVIEW_ROWS),
            requires_review=True,
            started_at=utc_now(),
            finished_at=utc_now(),
        )
        session.add(run)
        session.commit()
        session.refresh(run)

    existing_hashes = {
        row.source_row_hash
        for row in session.exec(select(ImportedTransactionRaw).where(ImportedTransactionRaw.import_run_id == run.id)).all()
    }
    for source_hash, merchant, amount, transaction_type in DEMO_REVIEW_ROWS:
        if source_hash in existing_hashes:
            continue
        session.add(
            ImportedTransactionRaw(
                import_run_id=run.id or 0,
                raw_row_json=json.dumps(
                    {
                        "date": date.today().isoformat(),
                        "description": merchant,
                        "amount": amount,
                        "currency": "CAD",
                    }
                ),
                raw_text=f"{merchant} ${abs(amount):.2f}",
                parsed_date=date.today(),
                parsed_description=merchant,
                parsed_merchant=merchant,
                parsed_amount=amount,
                parsed_currency="CAD",
                parsed_transaction_type=transaction_type,
                confidence_score=0.55,
                source_row_hash=source_hash,
                status="needs_review",
                error_message="Demo row for mobile finance review QA.",
            )
        )

    run.status = "needs_review"
    run.rows_found = len(DEMO_REVIEW_ROWS)
    run.rows_needing_review = len(DEMO_REVIEW_ROWS)
    run.requires_review = True
    run.finished_at = utc_now()
    session.add(run)
    session.commit()
    session.refresh(run)
    return run
