from __future__ import annotations

import os
import shutil
from collections.abc import Generator
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.database import get_session
from app.finance_imports.cleanup import cleanup_archives
from app.finance_imports.file_utils import ensure_import_folders
from app.finance_imports.import_service import (
    approve_raw_transaction,
    exclude_raw_transaction,
    get_default_source,
    get_import_settings,
    process_file,
    scan_inbox,
)
from app.finance_imports.parsers.amex_pdf import AmexPdfParser
from app.finance_imports.parsers.td_csv import TDCsvParser
from app.finance_imports.parsers.td_ofx_qfx import TDOfxQfxParser
from app.dashboard.weekly_review_service import get_weekly_review_dashboard
from app.main import app, get_finance_dashboard, seed_default_finance_import_data, seed_default_schedule_data
from app.models import (
    Bill,
    FinanceImportRun,
    FinancialAccount,
    ImportedTransactionRaw,
    ReviewItem,
    ScheduleRequest,
    StatementTransactionRaw,
    Transaction,
    TransactionCategory,
    TransactionImportRule,
)


FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def session(tmp_path: Path) -> Generator[Session, None, None]:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as db_session:
        seed_default_schedule_data(db_session)
        seed_default_finance_import_data(db_session)
        settings = get_import_settings(db_session)
        settings.default_watch_folder = str(tmp_path / "finance-imports")
        db_session.add(settings)
        db_session.commit()
        get_default_source(db_session, settings)
        yield db_session


@pytest.fixture
def client(tmp_path: Path) -> Generator[TestClient, None, None]:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as db_session:
        seed_default_schedule_data(db_session)
        seed_default_finance_import_data(db_session)
        settings = get_import_settings(db_session)
        settings.default_watch_folder = str(tmp_path / "finance-imports")
        db_session.add(settings)
        db_session.commit()
        get_default_source(db_session, settings)

    def get_test_session() -> Generator[Session, None, None]:
        with Session(test_engine) as db_session:
            yield db_session

    app.dependency_overrides[get_session] = get_test_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def copy_fixture(name: str, target: Path) -> Path:
    shutil.copy(FIXTURES / name, target)
    return target


def test_folder_creation(tmp_path: Path) -> None:
    folders = ensure_import_folders(tmp_path / "imports")

    assert folders.inbox.exists()
    assert folders.processing.exists()
    assert folders.archive.exists()
    assert folders.duplicates.exists()
    assert folders.failed.exists()


def test_ignores_incomplete_downloads(session: Session) -> None:
    settings = get_import_settings(session)
    folders = ensure_import_folders(settings.default_watch_folder)
    (folders.inbox / "td_chequing.csv.part").write_text("still downloading")

    processed, ignored = scan_inbox(session, stable_seconds=0)

    assert processed == []
    assert ignored == ["td_chequing.csv.part"]


def test_td_chequing_csv_parsing() -> None:
    result = TDCsvParser().parse(FIXTURES / "td_chequing_sample.csv")

    assert len(result.transactions) == 3
    assert result.transactions[0].parsed_amount == -54.32
    assert result.transactions[1].parsed_amount == 1500.00
    assert result.transactions[0].parsed_currency == "CAD"


def test_td_credit_card_csv_parsing() -> None:
    result = TDCsvParser().parse(FIXTURES / "td_infinite_sample.csv")

    assert result.transactions[0].parsed_amount == -6.45
    assert result.transactions[1].parsed_amount == 250.00
    assert result.transactions[2].parsed_transaction_type == "fee"


def test_td_usd_credit_card_currency_handling() -> None:
    result = TDCsvParser().parse(FIXTURES / "td_usd_visa_sample.csv")

    assert all(row.parsed_currency == "USD" for row in result.transactions)
    assert result.transactions[0].parsed_amount == -45.67


def test_finance_audit_td_chequing_negative_debit_keeps_expense_sign() -> None:
    result = TDCsvParser().parse(FIXTURES / "finance_audit" / "td_chequing_edge_cases.csv")

    assert result.transactions[0].parsed_amount == -5.0
    assert result.transactions[1].parsed_amount == -18.99
    assert result.transactions[2].parsed_amount == 12.34


def test_finance_audit_ofx_uses_curdef_currency() -> None:
    result = TDOfxQfxParser().parse(FIXTURES / "finance_audit" / "td_usd_multicurrency.ofx")

    assert len(result.transactions) == 2
    assert {row.parsed_currency for row in result.transactions} == {"USD"}


def test_finance_audit_csv_date_and_header_variations() -> None:
    mixed_dates = TDCsvParser().parse(FIXTURES / "finance_audit" / "generic_mixed_dates.csv")
    blank_footer = TDCsvParser().parse(FIXTURES / "finance_audit" / "generic_blank_rows_footer.csv")

    assert mixed_dates.transactions[2].parsed_date == date(2026, 5, 22)
    assert len(blank_footer.transactions) == 2
    assert [row.parsed_description for row in blank_footer.transactions] == ["[Demo] Hardware Store", "[Demo] Refund"]


def test_finance_audit_malformed_csv_fails_clearly(session: Session) -> None:
    settings = get_import_settings(session)
    folders = ensure_import_folders(settings.default_watch_folder)
    file_path = copy_fixture("finance_audit/generic_malformed.csv", folders.inbox / "generic_malformed.csv")

    run = process_file(session, file_path, stable_seconds=0)

    assert run.status == "failed"
    assert run.rows_found == 0
    assert run.error_message is not None
    assert "csv parse error" in run.error_message.lower()


def test_ofx_qfx_basic_parser(tmp_path: Path) -> None:
    file_path = tmp_path / "td_chequing.ofx"
    file_path.write_text(
        "<OFX><BANKMSGSRSV1><STMTTRN>"
        "<TRNTYPE>DEBIT<DTPOSTED>20260501120000<TRNAMT>-12.34<FITID>fit-1"
        "<NAME>Coffee Shop<MEMO>Latte"
        "</STMTTRN></BANKMSGSRSV1></OFX>"
    )

    result = TDOfxQfxParser().parse(file_path)

    assert result.transactions[0].parsed_date == date(2026, 5, 1)
    assert result.transactions[0].parsed_amount == -12.34
    assert result.transactions[0].external_transaction_key == "fit-1"


def test_amex_pdf_detection_with_mocked_text() -> None:
    text = (FIXTURES / "amex_statement_text_sample.txt").read_text()

    confidence = AmexPdfParser().can_parse(Path("statement.pdf"), extracted_text=text, filename="statement.pdf")

    assert confidence >= 0.9


def test_successful_file_moves_to_archive(session: Session) -> None:
    settings = get_import_settings(session)
    folders = ensure_import_folders(settings.default_watch_folder)
    file_path = copy_fixture("td_chequing_sample.csv", folders.inbox / "td_chequing_sample.csv")

    run = process_file(session, file_path, stable_seconds=0)

    assert run.status == "imported"
    assert run.rows_imported == 3
    assert run.archived_file_path is not None
    assert "/archive/" in run.archived_file_path
    assert "/duplicates/" not in run.archived_file_path
    assert Path(run.archived_file_path).exists()


def test_file_hash_duplicate_detection_and_duplicate_archive_move(session: Session) -> None:
    settings = get_import_settings(session)
    folders = ensure_import_folders(settings.default_watch_folder)
    first = copy_fixture("td_chequing_sample.csv", folders.inbox / "td_chequing_first.csv")
    first_run = process_file(session, first, stable_seconds=0)
    assert first_run.status == "imported"

    second = copy_fixture("td_chequing_sample.csv", folders.inbox / "td_chequing_second.csv")
    duplicate_run = process_file(session, second, stable_seconds=0)

    assert duplicate_run.status == "duplicate"
    assert duplicate_run.archived_file_path is not None
    assert "/archive/duplicates/" in duplicate_run.archived_file_path
    assert Path(duplicate_run.archived_file_path).exists()


def test_row_hash_duplicate_detection(session: Session) -> None:
    settings = get_import_settings(session)
    folders = ensure_import_folders(settings.default_watch_folder)
    first = copy_fixture("td_chequing_sample.csv", folders.inbox / "td_chequing_first.csv")
    process_file(session, first, stable_seconds=0)

    changed_file = folders.inbox / "td_chequing_changed.csv"
    changed_file.write_text(
        "Date,Description,Debit,Credit,Balance,Currency\n"
        "2026-05-01,Grocery Store,54.32,,1200.00,CAD\n"
        "2026-05-07,Book Shop,20.00,,1180.00,CAD\n"
    )
    run = process_file(session, changed_file, stable_seconds=0)

    assert run.rows_skipped_duplicate == 1
    assert run.rows_imported == 1
    duplicate_rows = session.exec(
        select(ImportedTransactionRaw).where(
            ImportedTransactionRaw.import_run_id == run.id,
            ImportedTransactionRaw.status == "duplicate",
        )
    ).all()
    assert len(duplicate_rows) == 1


def test_failed_file_moves_to_failed_folder(session: Session) -> None:
    settings = get_import_settings(session)
    folders = ensure_import_folders(settings.default_watch_folder)
    invalid_pdf = folders.inbox / "amex_statement.pdf"
    invalid_pdf.write_text("not a real pdf")

    run = process_file(session, invalid_pdf, stable_seconds=0)

    assert run.status == "failed"
    assert run.archived_file_path is not None
    assert "/failed/" in run.archived_file_path
    assert Path(run.archived_file_path).exists()
    assert run.review_item_id is not None
    review = session.get(ReviewItem, run.review_item_id)
    assert review is not None
    assert review.source_module == "finance"
    assert "failed" in review.title.lower()


def test_account_mapping_required_creates_review_item(session: Session) -> None:
    settings = get_import_settings(session)
    folders = ensure_import_folders(settings.default_watch_folder)
    unknown_file = folders.inbox / "mystery_export.csv"
    unknown_file.write_text("Date,Description,Amount,Currency\n2026-05-04,Unknown Store,-12.34,CAD\n")

    run = process_file(session, unknown_file, stable_seconds=0)

    assert run.status == "needs_mapping"
    assert run.review_item_id is not None
    review = session.get(ReviewItem, run.review_item_id)
    assert review is not None
    assert "map finance import account" in review.title.lower()
    raw = session.exec(select(ImportedTransactionRaw).where(ImportedTransactionRaw.import_run_id == run.id)).first()
    assert raw is not None
    assert raw.account_id is None


def test_selected_account_overrides_generic_filename(session: Session) -> None:
    settings = get_import_settings(session)
    folders = ensure_import_folders(settings.default_watch_folder)
    account = session.exec(select(FinancialAccount).where(FinancialAccount.name == "TD Chequing")).first()
    assert account is not None
    file_path = copy_fixture("td_chequing_sample.csv", folders.inbox / "activity.csv")

    run = process_file(session, file_path, stable_seconds=0, account_hint_id=account.id, account_mode="selected")

    assert run.selected_account_id == account.id
    assert run.selected_account_name == "TD Chequing"
    assert run.final_account_id == account.id
    assert run.account_resolution_status == "selected"
    assert run.status == "imported"
    rows = session.exec(select(ImportedTransactionRaw).where(ImportedTransactionRaw.import_run_id == run.id)).all()
    assert rows
    assert {row.account_id for row in rows} == {account.id}
    assert {row.final_account_id for row in rows} == {account.id}


def test_selected_td_usd_preserves_usd_with_generic_filename(session: Session) -> None:
    settings = get_import_settings(session)
    folders = ensure_import_folders(settings.default_watch_folder)
    account = session.exec(select(FinancialAccount).where(FinancialAccount.name == "TD USD Visa")).first()
    assert account is not None
    file_path = folders.inbox / "activity.csv"
    file_path.write_text("Date,Description,Amount\n2026-05-04,US Grocery,45.67\n")

    run = process_file(session, file_path, stable_seconds=0, account_hint_id=account.id, account_mode="selected")

    transaction = session.exec(select(Transaction).where(Transaction.import_run_id == run.id)).first()
    raw = session.exec(select(ImportedTransactionRaw).where(ImportedTransactionRaw.import_run_id == run.id)).first()
    assert run.final_account_id == account.id
    assert transaction is not None
    assert transaction.currency == "USD"
    assert transaction.amount == -45.67
    assert raw is not None
    assert raw.parsed_currency == "USD"


def test_selected_account_contradictory_file_creates_mismatch_review_item(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    text = (FIXTURES / "amex_statement_text_sample.txt").read_text()
    monkeypatch.setattr(AmexPdfParser, "extract_text", lambda self, file_path: text)
    settings = get_import_settings(session)
    folders = ensure_import_folders(settings.default_watch_folder)
    selected = session.exec(select(FinancialAccount).where(FinancialAccount.name == "TD Chequing")).first()
    assert selected is not None
    file_path = folders.inbox / "statement.pdf"
    file_path.write_bytes(b"%PDF-1.4 fake test fixture")

    run = process_file(session, file_path, stable_seconds=0, account_hint_id=selected.id, account_mode="selected")

    assert run.status == "needs_review"
    assert run.account_resolution_status == "mismatch"
    assert run.selected_account_id == selected.id
    assert run.final_account_id == selected.id
    assert run.detected_account_name == "American Express"
    assert run.review_item_id is not None
    review = session.get(ReviewItem, run.review_item_id)
    assert review is not None
    assert "account mismatch" in review.title.lower()


def test_row_hash_dedupe_uses_final_account_id(session: Session) -> None:
    settings = get_import_settings(session)
    folders = ensure_import_folders(settings.default_watch_folder)
    chequing = session.exec(select(FinancialAccount).where(FinancialAccount.name == "TD Chequing")).first()
    amex = session.exec(select(FinancialAccount).where(FinancialAccount.name == "American Express")).first()
    assert chequing is not None
    assert amex is not None

    first = copy_fixture("td_chequing_sample.csv", folders.inbox / "first.csv")
    process_file(session, first, stable_seconds=0, account_hint_id=chequing.id, account_mode="selected")
    second = folders.inbox / "second.csv"
    second.write_text((FIXTURES / "td_chequing_sample.csv").read_text() + "\n")
    run = process_file(session, second, stable_seconds=0, account_hint_id=amex.id, account_mode="selected")

    assert run.final_account_id == amex.id
    assert run.rows_skipped_duplicate == 0
    assert run.rows_imported == 3


def test_amex_due_date_creates_bill_and_payment_schedule_request(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    text = (FIXTURES / "amex_statement_text_sample.txt").read_text()
    monkeypatch.setattr(AmexPdfParser, "extract_text", lambda self, file_path: text)
    settings = get_import_settings(session)
    folders = ensure_import_folders(settings.default_watch_folder)
    amex_file = folders.inbox / "amex_statement.pdf"
    amex_file.write_bytes(b"%PDF-1.4 fake test fixture")

    run = process_file(session, amex_file, stable_seconds=0)

    assert run.status == "needs_review"
    bill = session.exec(select(Bill).where(Bill.name == "Pay Amex")).first()
    assert bill is not None
    assert bill.due_date == date(2026, 6, 1)
    request = session.exec(
        select(ScheduleRequest).where(
            ScheduleRequest.source_module == "finance",
            ScheduleRequest.source_object_type == "bill",
            ScheduleRequest.source_object_id == bill.id,
        )
    ).first()
    assert request is not None
    assert request.title == "Pay Amex"
    assert request.latest_date == date(2026, 5, 29)
    statement_rows = session.exec(select(StatementTransactionRaw).where(StatementTransactionRaw.import_run_id == run.id)).all()
    assert statement_rows
    assert all(row.status == "needs_review" for row in statement_rows)


def test_import_rule_applies_category_suggestion(session: Session) -> None:
    settings = get_import_settings(session)
    folders = ensure_import_folders(settings.default_watch_folder)
    category = TransactionCategory(name="Coffee", category_type="expense")
    session.add(category)
    session.flush()
    session.add(
        TransactionImportRule(
            name="Coffee rule",
            description_contains="Coffee",
            category_id=category.id,
            transaction_type="expense",
            active=True,
        )
    )
    session.commit()
    file_path = folders.inbox / "td_chequing_coffee.csv"
    file_path.write_text("Date,Description,Debit,Credit,Balance,Currency\n2026-05-08,Coffee Shop,5.25,,100.00,CAD\n")

    run = process_file(session, file_path, stable_seconds=0)

    transaction = session.exec(select(Transaction).where(Transaction.import_run_id == run.id)).first()
    raw = session.exec(select(ImportedTransactionRaw).where(ImportedTransactionRaw.import_run_id == run.id)).first()
    assert transaction is not None
    assert transaction.category_id == category.id
    assert raw is not None
    assert raw.suggested_category_id == category.id


def test_finance_dashboard_returns_latest_import_status(session: Session) -> None:
    settings = get_import_settings(session)
    folders = ensure_import_folders(settings.default_watch_folder)
    file_path = copy_fixture("td_chequing_sample.csv", folders.inbox / "td_chequing_dashboard.csv")
    run = process_file(session, file_path, stable_seconds=0)

    summary = get_finance_dashboard(month="2026-05", session=session)

    assert summary.latest_successful_import_date == run.finished_at
    assert summary.latest_td_chequing_import_date == run.finished_at
    assert summary.uncategorized_imported_transactions >= 3


def test_weekly_review_detects_missing_finance_import(session: Session) -> None:
    summary = get_weekly_review_dashboard(session, date.today())

    assert summary.finance_summary["td_chequing_imported_last_7_days"] is False
    assert summary.finance_summary["td_infinite_imported_last_7_days"] is False
    assert summary.finance_summary["td_usd_visa_imported_last_7_days"] is False
    assert summary.finance_summary["amex_imported_last_7_days"] is False


def test_cleanup_deletes_only_old_archived_files(tmp_path: Path) -> None:
    folders = ensure_import_folders(tmp_path / "imports")
    archived = folders.archive / "2026" / "01"
    duplicate = folders.duplicates / "2026" / "01"
    failed = folders.failed / "2026" / "01"
    for folder in [archived, duplicate, failed]:
        folder.mkdir(parents=True, exist_ok=True)
    old_csv = archived / "old.csv"
    old_pdf = archived / "old.pdf"
    old_duplicate = duplicate / "old.csv"
    old_failed = failed / "old.csv"
    old_inbox = folders.inbox / "old.csv"
    recent_archive = archived / "recent.csv"
    for path in [old_csv, old_pdf, old_duplicate, old_failed, old_inbox, recent_archive]:
        path.write_text("test")
    old_time = (datetime.now() - timedelta(days=500)).timestamp()
    for path in [old_csv, old_pdf, old_duplicate, old_failed, old_inbox]:
        path.touch()
        path.chmod(0o600)
        os.utime(path, (old_time, old_time))

    deleted = cleanup_archives(
        folders.base,
        archive_retention_days=90,
        pdf_retention_days=365,
        duplicate_retention_days=30,
    )

    assert deleted == 3
    assert not old_csv.exists()
    assert not old_pdf.exists()
    assert not old_duplicate.exists()
    assert old_failed.exists()
    assert old_inbox.exists()
    assert recent_archive.exists()


def test_transaction_review_approval_creates_transaction(session: Session) -> None:
    account = session.exec(select(FinancialAccount).where(FinancialAccount.name == "TD Chequing")).first()
    run = FinanceImportRun(original_filename="manual.csv", file_extension=".csv", status="needs_review")
    session.add(run)
    session.flush()
    raw = ImportedTransactionRaw(
        import_run_id=run.id,
        account_id=account.id if account else None,
        parsed_date=date(2026, 5, 1),
        parsed_description="Manual Review Coffee",
        parsed_amount=-4.5,
        parsed_currency="CAD",
        parsed_transaction_type="expense",
        status="needs_review",
    )
    session.add(raw)
    session.commit()
    session.refresh(raw)

    transaction = approve_raw_transaction(session, raw.id)

    assert transaction.id is not None
    assert transaction.description == "Manual Review Coffee"
    assert session.get(Transaction, transaction.id) is not None


def test_transaction_exclusion_does_not_create_transaction(session: Session) -> None:
    account = session.exec(select(FinancialAccount).where(FinancialAccount.name == "TD Chequing")).first()
    run = FinanceImportRun(original_filename="manual.csv", file_extension=".csv", status="needs_review")
    session.add(run)
    session.flush()
    raw = ImportedTransactionRaw(
        import_run_id=run.id,
        account_id=account.id if account else None,
        parsed_date=date(2026, 5, 2),
        parsed_description="Exclude Me",
        parsed_amount=-1.0,
        parsed_currency="CAD",
        parsed_transaction_type="expense",
        status="needs_review",
    )
    session.add(raw)
    session.commit()
    session.refresh(raw)

    excluded = exclude_raw_transaction(session, raw.id)
    transactions = session.exec(select(Transaction).where(Transaction.description == "Exclude Me")).all()

    assert excluded.status == "excluded"
    assert transactions == []


def test_finance_demo_review_rows_seed_is_local_and_idempotent(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "local")

    first = client.post("/finance/demo-data/review-rows")
    second = client.post("/finance/demo-data/review-rows")

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    review_rows = client.get("/finance/imports/review").json()["raw_transactions"]
    demo_rows = [row for row in review_rows if (row.get("raw_text") or "").startswith("[Demo]")]
    assert len(demo_rows) == 4
    assert all(row["status"] == "needs_review" for row in demo_rows)
    assert {"[Demo] Coffee shop", "[Demo] Grocery"}.issubset({row["parsed_merchant"] for row in demo_rows})


def test_bulk_approve_import_rows_returns_summary(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "local")
    client.post("/finance/demo-data/review-rows")
    rows = client.get("/finance/imports/review").json()["raw_transactions"]
    demo_rows = [row for row in rows if (row.get("raw_text") or "").startswith("[Demo]")]
    row_ids = [row["id"] for row in demo_rows[:2]]

    response = client.post("/finance/imports/raw/bulk/approve", json={"item_ids": row_ids})
    audit_rows = client.get("/core/audit-log", params={"module": "finance", "limit": 20}).json()

    assert response.status_code == 200
    assert response.json()["resolved"] == 2
    assert response.json()["failed"] == []
    assert any(row["action"] == "bulk_approve_imported_transaction_raw_import_rows" for row in audit_rows)


def test_bulk_exclude_import_rows_partial_failure_and_idempotent(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "local")
    client.post("/finance/demo-data/review-rows")
    rows = client.get("/finance/imports/review").json()["raw_transactions"]
    row = next(row for row in rows if (row.get("raw_text") or "").startswith("[Demo]"))

    first = client.post("/finance/imports/raw/bulk/exclude", json={"item_ids": [row["id"], 999999]})
    second = client.post("/finance/imports/raw/bulk/exclude", json={"item_ids": [row["id"]]})

    assert first.status_code == 200
    assert first.json()["resolved"] == 1
    assert first.json()["failed"] == [{"item_id": 999999, "reason": "Raw transaction not found"}]
    assert second.status_code == 200
    assert second.json()["resolved"] == 1


def test_finance_demo_review_rows_rejected_in_production(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("AUTH_REQUIRED", "false")

    response = client.post("/finance/demo-data/review-rows")

    assert response.status_code == 403
