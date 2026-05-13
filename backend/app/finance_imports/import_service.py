from __future__ import annotations

import json
from pathlib import Path

from sqlmodel import Session, select

from ..config import finance_file_watcher_enabled, finance_import_dir, is_production
from ..core.audit_log import record_audit_log
from ..core.review_queue import create_finance_import_failure_review, create_review_item
from ..core.system_log import record_system_log
from ..models import (
    Bill,
    FinanceImportRun,
    FinanceImportSettings,
    FinanceImportSource,
    FinancialAccount,
    FinancialStatement,
    ImportedTransactionRaw,
    StatementTransactionRaw,
    Transaction,
    utc_now,
)
from ..finance.scheduling_hooks import create_amex_payment_request, create_uncategorized_transactions_review_request
from .account_detection import detect_account
from .dedupe import is_duplicate_transaction, make_source_row_hash, successful_file_hash_exists
from .file_utils import (
    ensure_import_folders,
    is_supported_file,
    move_to_archive,
    move_to_failed,
    move_to_processing,
    sha256_file,
    wait_until_stable,
)
from .parsers.amex_pdf import AmexPdfParser
from .parsers.base import FinanceParser, ParsedResult, ParsedTransactionRow
from .parsers.generic_csv import GenericCsvParser
from .parsers.td_csv import TDCsvParser
from .parsers.td_ofx_qfx import TDOfxQfxParser
from .rules import apply_import_rules


PARSERS: list[FinanceParser] = [AmexPdfParser(), TDCsvParser(), TDOfxQfxParser(), GenericCsvParser()]
PROCESSING_PATHS: set[str] = set()


def get_import_settings(session: Session) -> FinanceImportSettings:
    settings = session.exec(select(FinanceImportSettings).order_by(FinanceImportSettings.id)).first()
    if settings is None:
        settings = FinanceImportSettings(default_watch_folder=str(finance_import_dir()), watcher_enabled=finance_file_watcher_enabled())
        session.add(settings)
        session.commit()
        session.refresh(settings)
    elif is_production():
        changed = False
        if settings.default_watch_folder.startswith("~/") or settings.default_watch_folder.startswith("/Users/"):
            settings.default_watch_folder = str(finance_import_dir())
            changed = True
        if settings.watcher_enabled:
            settings.watcher_enabled = False
            changed = True
        if changed:
            settings.updated_at = utc_now()
            session.add(settings)
            session.commit()
            session.refresh(settings)
    ensure_import_folders(settings.default_watch_folder)
    return settings


def get_default_source(session: Session, settings: FinanceImportSettings | None = None) -> FinanceImportSource:
    settings = settings or get_import_settings(session)
    source = session.exec(select(FinanceImportSource).where(FinanceImportSource.name == "Default Finance Inbox")).first()
    inbox = str(ensure_import_folders(settings.default_watch_folder).inbox)
    if source is None:
        source = FinanceImportSource(
            name="Default Finance Inbox",
            source_type="watched_folder",
            watch_folder=inbox,
            enabled=True,
            auto_import_csv=settings.auto_import_csv,
            auto_import_pdf=settings.auto_import_pdf,
            archive_retention_days=settings.archive_retention_days,
            pdf_retention_days=settings.pdf_retention_days,
            delete_duplicate_files_after_days=settings.duplicate_file_retention_days,
        )
    else:
        source.watch_folder = inbox
        source.auto_import_csv = settings.auto_import_csv
        source.auto_import_pdf = settings.auto_import_pdf
        source.archive_retention_days = settings.archive_retention_days
        source.pdf_retention_days = settings.pdf_retention_days
        source.delete_duplicate_files_after_days = settings.duplicate_file_retention_days
    session.add(source)
    session.commit()
    session.refresh(source)
    return source


def scan_inbox(session: Session, *, stable_seconds: int = 10) -> tuple[list[FinanceImportRun], list[str]]:
    settings = get_import_settings(session)
    folders = ensure_import_folders(settings.default_watch_folder)
    processed: list[FinanceImportRun] = []
    ignored: list[str] = []
    for path in sorted(folders.inbox.iterdir()):
        if not is_supported_file(path):
            ignored.append(path.name)
            continue
        if not wait_until_stable(path, stable_seconds=stable_seconds):
            ignored.append(path.name)
            continue
        processed.append(process_file(session, path, stable_seconds=0))
    return processed, ignored


def _selected_account(session: Session, account_id: int | None) -> FinancialAccount | None:
    if account_id is None:
        return None
    account = session.get(FinancialAccount, account_id)
    if account is None or not account.active:
        raise ValueError("Selected finance account was not found or is inactive.")
    return account


def _append_error(existing: str | None, message: str) -> str:
    return f"{existing}; {message}" if existing else message


def _parsed_currencies(result: ParsedResult) -> set[str]:
    currencies = {row.parsed_currency.upper() for row in result.transactions if row.parsed_currency}
    if result.statement and result.statement.currency:
        currencies.add(result.statement.currency.upper())
    return currencies


def _currency_mismatch_reason(account: FinancialAccount, result: ParsedResult) -> str | None:
    currencies = _parsed_currencies(result)
    account_currency = account.currency.upper()
    if currencies and any(currency != account_currency for currency in currencies):
        return f"Selected account currency is {account_currency}, but parsed file currency was {', '.join(sorted(currencies))}."
    return None


def process_file(
    session: Session,
    file_path: str | Path,
    *,
    stable_seconds: int = 10,
    account_hint_id: int | None = None,
    account_mode: str = "auto",
) -> FinanceImportRun:
    settings = get_import_settings(session)
    source = get_default_source(session, settings)
    folders = ensure_import_folders(settings.default_watch_folder)
    original_path = Path(file_path).expanduser()
    selected_account = _selected_account(session, account_hint_id)
    if account_mode not in {"auto", "selected"}:
        raise ValueError("Finance import account_mode must be 'auto' or 'selected'.")
    if account_mode == "selected" and selected_account is None:
        raise ValueError("Choose an active financial account or use auto-detect.")
    path_key = str(original_path.resolve())
    if path_key in PROCESSING_PATHS:
        raise RuntimeError(f"{original_path.name} is already being processed")
    if not is_supported_file(original_path):
        raise ValueError(f"Unsupported or incomplete file: {original_path.name}")

    PROCESSING_PATHS.add(path_key)
    run = FinanceImportRun(
        source_id=source.id,
        original_filename=original_path.name,
        original_file_path=str(original_path),
        file_extension=original_path.suffix.lower(),
        status="processing",
        selected_account_id=selected_account.id if selected_account else None,
        selected_account_name=selected_account.name if selected_account else None,
        final_account_id=selected_account.id if selected_account else None,
        account_resolution_status="selected" if selected_account else "unresolved",
    )
    session.add(run)
    session.commit()
    session.refresh(run)
    record_audit_log(
        session,
        actor="import",
        module="finance",
        action="start_import_run",
        object_type="finance_import_run",
        object_id=run.id,
        after=run.model_dump(),
    )

    processing_path: Path | None = None
    try:
        if not wait_until_stable(original_path, stable_seconds=stable_seconds):
            raise RuntimeError("File did not become stable before processing.")

        processing_path = move_to_processing(original_path, folders)
        run.stored_filename = processing_path.name
        run.processing_file_path = str(processing_path)
        run.file_hash = sha256_file(processing_path)
        session.add(run)
        session.commit()

        if successful_file_hash_exists(session, run.file_hash):
            archived_path = move_to_archive(processing_path, folders, duplicate=True)
            run.status = "duplicate"
            run.archived_file_path = str(archived_path)
            run.finished_at = utc_now()
            session.add(run)
            session.commit()
            session.refresh(run)
            record_audit_log(
                session,
                actor="import",
                module="finance",
                action="archive_duplicate_import_file",
                object_type="finance_import_run",
                object_id=run.id,
                after=run.model_dump(),
            )
            return run

        extracted_text = _extract_pdf_text_if_possible(processing_path)
        parser = _select_parser(processing_path, extracted_text)
        if parser is None:
            raise RuntimeError("No parser could handle this supported file.")

        result = parser.parse(processing_path, account_hint=selected_account.name if selected_account else None)
        run.parser_name = result.parser_name
        run.detected_institution = result.detected_institution
        run.detected_format = result.detected_format
        run.rows_found = len(result.transactions)
        if result.warnings:
            run.error_message = "; ".join(result.warnings)

        detection_text = extracted_text or "\n".join(row.raw_text or "" for row in result.transactions)
        account_detection = detect_account(
            session,
            processing_path,
            extracted_text=detection_text,
            account_hints=result.account_hints,
        )
        detected_account = account_detection.account
        if detected_account is not None:
            run.detected_account_id = detected_account.id
            run.detected_account_name = detected_account.name

        account = selected_account or detected_account
        account_review_reasons: list[str] = []
        if selected_account is not None:
            run.final_account_id = selected_account.id
            run.account_resolution_status = "selected"
            contradictory_detection = detect_account(
                session,
                Path("__uploaded_without_filename__"),
                extracted_text=detection_text,
                account_hints=result.account_hints,
            )
            if (
                contradictory_detection.account is not None
                and contradictory_detection.account.id != selected_account.id
                and contradictory_detection.confidence >= 0.9
            ):
                run.account_resolution_status = "mismatch"
                account_review_reasons.append(
                    f"Selected account is {selected_account.name}, but the file content strongly matched {contradictory_detection.account.name}."
                )
            currency_warning = _currency_mismatch_reason(selected_account, result)
            if currency_warning:
                run.account_resolution_status = "mismatch"
                account_review_reasons.append(currency_warning)
        elif account is not None:
            run.final_account_id = account.id
            run.account_resolution_status = "auto_detected"
        else:
            run.account_resolution_status = "needs_mapping"
            record_system_log(
                session,
                level="warning",
                module="finance",
                message="Finance import account mapping required",
                details={"run_id": run.id, "filename": run.original_filename, "reason": account_detection.reason},
            )

        if account_review_reasons:
            run.error_message = _append_error(run.error_message, "; ".join(account_review_reasons))
            record_system_log(
                session,
                level="warning",
                module="finance",
                message="Finance import account mismatch detected",
                details={"run_id": run.id, "filename": run.original_filename, "reasons": account_review_reasons},
            )

        if processing_path.suffix.lower() == ".pdf":
            _save_statement_result(session, run, result, account_id=account.id if account else None, settings=settings)
        else:
            _save_transaction_rows(
                session,
                run,
                result,
                account_id=account.id if account else None,
                settings=settings,
                selected_account_id=selected_account.id if selected_account else None,
                force_review=bool(account_review_reasons),
            )

        if account_review_reasons:
            run.status = "needs_review"
            run.requires_review = True
        elif account is None:
            run.status = "needs_mapping"
            run.requires_review = True
        elif run.rows_failed:
            run.status = "imported_with_review" if run.rows_imported else "needs_review"
            run.requires_review = True
        elif run.rows_needing_review:
            run.status = "imported_with_review" if run.rows_imported else "needs_review"
            run.requires_review = True
        else:
            run.status = "imported"
            run.requires_review = False

        archived_path = move_to_archive(processing_path, folders)
        run.archived_file_path = str(archived_path)
        run.finished_at = utc_now()
        _sync_statement_archive_path(session, run)
        session.add(run)
        session.commit()
        session.refresh(run)
        _create_attention_review_if_needed(session, run, account_detection_reason=account_detection.reason)
        _create_uncategorized_review_request_if_needed(session)
        record_audit_log(
            session,
            actor="import",
            module="finance",
            action="complete_import_run",
            object_type="finance_import_run",
            object_id=run.id,
            after=run.model_dump(),
        )
        return run
    except Exception as exc:
        if processing_path is not None:
            failed_path = move_to_failed(processing_path, folders)
            run.archived_file_path = str(failed_path)
        run.status = "failed"
        run.error_message = str(exc)
        run.finished_at = utc_now()
        session.add(run)
        session.commit()
        session.refresh(run)
        review = create_finance_import_failure_review(session, run)
        run.review_item_id = review.id
        session.add(run)
        session.commit()
        session.refresh(run)
        record_system_log(
            session,
            level="error",
            module="finance",
            message="Finance import failed",
            details={"run_id": run.id, "filename": run.original_filename, "error": run.error_message},
        )
        record_audit_log(
            session,
            actor="import",
            module="finance",
            action="fail_import_run",
            object_type="finance_import_run",
            object_id=run.id,
            after=run.model_dump(),
        )
        return run
    finally:
        PROCESSING_PATHS.discard(path_key)


def retry_import_run(session: Session, run_id: int) -> FinanceImportRun:
    run = session.get(FinanceImportRun, run_id)
    if run is None:
        raise ValueError("Import run not found")
    source_path = run.archived_file_path or run.processing_file_path or run.original_file_path
    if not source_path or not Path(source_path).exists():
        raise FileNotFoundError("Import file is no longer available for retry")
    return process_file(
        session,
        source_path,
        stable_seconds=0,
        account_hint_id=run.selected_account_id or run.final_account_id,
        account_mode="selected" if (run.selected_account_id or run.final_account_id) else "auto",
    )


def approve_raw_transaction(session: Session, raw_id: int) -> Transaction:
    raw = session.get(ImportedTransactionRaw, raw_id)
    if raw is None:
        raise ValueError("Raw transaction not found")
    transaction = _create_transaction_from_raw(session, raw)
    raw.transaction_id = transaction.id
    raw.status = "imported"
    raw.updated_at = utc_now()
    session.add(raw)
    _recount_run(session, raw.import_run_id)
    session.commit()
    session.refresh(transaction)
    record_audit_log(
        session,
        actor="user",
        module="finance",
        action="approve_imported_transaction_raw",
        object_type="imported_transaction_raw",
        object_id=raw.id,
        after={"transaction_id": transaction.id},
    )
    return transaction


def exclude_raw_transaction(session: Session, raw_id: int) -> ImportedTransactionRaw:
    raw = session.get(ImportedTransactionRaw, raw_id)
    if raw is None:
        raise ValueError("Raw transaction not found")
    raw.status = "excluded"
    raw.updated_at = utc_now()
    session.add(raw)
    _recount_run(session, raw.import_run_id)
    session.commit()
    session.refresh(raw)
    record_audit_log(
        session,
        actor="user",
        module="finance",
        action="exclude_imported_transaction_raw",
        object_type="imported_transaction_raw",
        object_id=raw.id,
        after=raw.model_dump(),
    )
    return raw


def approve_statement_row(session: Session, raw_id: int) -> Transaction:
    raw = session.get(StatementTransactionRaw, raw_id)
    if raw is None:
        raise ValueError("Statement row not found")
    statement = session.get(FinancialStatement, raw.statement_id) if raw.statement_id else None
    transaction = _create_transaction(
        session,
        account_id=statement.account_id if statement else None,
        import_run_id=raw.import_run_id,
        date=raw.parsed_date,
        posted_date=raw.parsed_posted_date,
        description=raw.parsed_description,
        merchant=raw.parsed_description,
        amount=raw.parsed_amount,
        transaction_type=_statement_type_to_transaction_type(raw.parsed_type),
        category_id=None,
        currency=raw.parsed_currency or (statement.currency if statement else "CAD"),
        source_row_hash=raw.source_row_hash,
        reviewed=True,
    )
    raw.transaction_id = transaction.id
    raw.status = "imported"
    raw.updated_at = utc_now()
    session.add(raw)
    _recount_run(session, raw.import_run_id)
    session.commit()
    session.refresh(transaction)
    record_audit_log(
        session,
        actor="user",
        module="finance",
        action="approve_statement_transaction_raw",
        object_type="statement_transaction_raw",
        object_id=raw.id,
        after={"transaction_id": transaction.id},
    )
    return transaction


def exclude_statement_row(session: Session, raw_id: int) -> StatementTransactionRaw:
    raw = session.get(StatementTransactionRaw, raw_id)
    if raw is None:
        raise ValueError("Statement row not found")
    raw.status = "excluded"
    raw.updated_at = utc_now()
    session.add(raw)
    _recount_run(session, raw.import_run_id)
    session.commit()
    session.refresh(raw)
    record_audit_log(
        session,
        actor="user",
        module="finance",
        action="exclude_statement_transaction_raw",
        object_type="statement_transaction_raw",
        object_id=raw.id,
        after=raw.model_dump(),
    )
    return raw


def approve_statement(session: Session, statement_id: int) -> list[Transaction]:
    statement = session.get(FinancialStatement, statement_id)
    if statement is None:
        raise ValueError("Statement not found")
    transactions: list[Transaction] = []
    rows = session.exec(
        select(StatementTransactionRaw).where(
            StatementTransactionRaw.statement_id == statement_id,
            StatementTransactionRaw.status == "needs_review",
        )
    ).all()
    for row in rows:
        transactions.append(approve_statement_row(session, row.id))
    return transactions


def reject_statement(session: Session, statement_id: int) -> FinancialStatement:
    statement = session.get(FinancialStatement, statement_id)
    if statement is None:
        raise ValueError("Statement not found")
    rows = session.exec(select(StatementTransactionRaw).where(StatementTransactionRaw.statement_id == statement_id)).all()
    for row in rows:
        if row.status == "needs_review":
            row.status = "excluded"
            row.updated_at = utc_now()
            session.add(row)
    statement.updated_at = utc_now()
    session.add(statement)
    if statement.import_run_id:
        _recount_run(session, statement.import_run_id)
    session.commit()
    session.refresh(statement)
    return statement


def resolve_import_run_account(
    session: Session,
    run_id: int,
    *,
    final_account_id: int,
    confirm_mismatch: bool = False,
) -> FinanceImportRun:
    run = session.get(FinanceImportRun, run_id)
    if run is None:
        raise ValueError("Import run not found")
    account = _selected_account(session, final_account_id)
    if account is None:
        raise ValueError("Financial account not found")
    if run.account_resolution_status == "mismatch" and account.id == run.selected_account_id and not confirm_mismatch:
        raise ValueError("Confirm the account mismatch before importing with the selected account.")

    before = run.model_dump()
    run.final_account_id = account.id
    run.account_resolution_status = "selected"
    if run.detected_account_name is None and run.detected_account_id == account.id:
        run.detected_account_name = account.name
    if run.status in {"needs_mapping", "failed"}:
        run.status = "needs_review"
    run.requires_review = True
    run.error_message = None if run.account_resolution_status != "mismatch" else run.error_message

    raw_rows = list(session.exec(select(ImportedTransactionRaw).where(ImportedTransactionRaw.import_run_id == run_id)).all())
    for raw in raw_rows:
        raw.account_id = account.id
        raw.final_account_id = account.id
        raw.source_row_hash = make_source_row_hash(
            account.id,
            raw.parsed_date,
            raw.parsed_amount,
            raw.parsed_description,
            raw.parsed_currency,
        )
        if raw.status == "duplicate" and not is_duplicate_transaction(
            session,
            account_id=account.id,
            parsed_date=raw.parsed_date,
            parsed_amount=raw.parsed_amount,
            description=raw.parsed_description,
            source_row_hash=raw.source_row_hash,
        ):
            raw.status = "needs_review"
        raw.updated_at = utc_now()
        session.add(raw)

    statement = session.exec(select(FinancialStatement).where(FinancialStatement.import_run_id == run_id)).first()
    if statement is not None:
        statement.account_id = account.id
        statement.updated_at = utc_now()
        session.add(statement)
        statement_rows = list(session.exec(select(StatementTransactionRaw).where(StatementTransactionRaw.import_run_id == run_id)).all())
        for row in statement_rows:
            row.source_row_hash = make_source_row_hash(
                account.id,
                row.parsed_date,
                row.parsed_amount,
                row.parsed_description,
                row.parsed_currency,
            )
            row.updated_at = utc_now()
            session.add(row)

    _recount_run(session, run_id)
    session.add(run)
    session.commit()
    session.refresh(run)
    record_audit_log(
        session,
        actor="user",
        module="finance",
        action="resolve_import_run_account",
        object_type="finance_import_run",
        object_id=run.id,
        before=before,
        after=run.model_dump(),
    )
    return run


def _select_parser(file_path: Path, extracted_text: str | None) -> FinanceParser | None:
    scored = [(parser.can_parse(file_path, extracted_text=extracted_text, filename=file_path.name), parser) for parser in PARSERS]
    scored.sort(key=lambda item: item[0], reverse=True)
    return scored[0][1] if scored and scored[0][0] > 0 else None


def _extract_pdf_text_if_possible(file_path: Path) -> str | None:
    if file_path.suffix.lower() != ".pdf":
        return None
    try:
        return AmexPdfParser().extract_text(file_path)
    except Exception:
        return None


def _save_transaction_rows(
    session: Session,
    run: FinanceImportRun,
    result: ParsedResult,
    *,
    account_id: int | None,
    settings: FinanceImportSettings,
    selected_account_id: int | None = None,
    force_review: bool = False,
) -> None:
    auto_import_enabled = (
        (run.file_extension == ".csv" and settings.auto_import_csv)
        or (run.file_extension in {".ofx", ".qfx"} and settings.auto_import_ofx_qfx)
    )
    for row in result.transactions:
        category_id, rule_transaction_type = apply_import_rules(
            session,
            merchant=row.parsed_merchant,
            description=row.parsed_description,
            amount=row.parsed_amount,
            account_id=account_id,
        )
        transaction_type = rule_transaction_type or row.parsed_transaction_type or "unknown"
        source_row_hash = make_source_row_hash(
            account_id,
            row.parsed_date,
            row.parsed_amount,
            row.parsed_description,
            row.parsed_currency,
        )
        duplicate = is_duplicate_transaction(
            session,
            account_id=account_id,
            parsed_date=row.parsed_date,
            parsed_amount=row.parsed_amount,
            description=row.parsed_description,
            source_row_hash=source_row_hash,
        )
        raw = ImportedTransactionRaw(
            import_run_id=run.id,
            account_id=account_id,
            selected_account_id=selected_account_id,
            final_account_id=account_id,
            raw_row_json=json.dumps(row.raw_row, sort_keys=True),
            raw_text=row.raw_text,
            parsed_date=row.parsed_date,
            parsed_posted_date=row.parsed_posted_date,
            parsed_description=row.parsed_description,
            parsed_merchant=row.parsed_merchant,
            parsed_amount=row.parsed_amount,
            parsed_currency=row.parsed_currency,
            parsed_balance=row.parsed_balance,
            parsed_transaction_type=transaction_type,
            suggested_category_id=category_id,
            confidence_score=row.confidence_score,
            source_row_hash=source_row_hash,
        )

        can_auto_import = (
            account_id is not None
            and auto_import_enabled
            and not force_review
            and result.confidence_score >= 0.7
            and row.confidence_score >= 0.75
            and row.parsed_date is not None
            and row.parsed_amount is not None
            and row.parsed_description
            and not duplicate
        )
        if duplicate:
            raw.status = "duplicate"
            run.rows_skipped_duplicate += 1
        elif can_auto_import:
            transaction = _create_transaction(
                session,
                account_id=account_id,
                import_run_id=run.id,
                date=row.parsed_date,
                posted_date=row.parsed_posted_date,
                description=row.parsed_description,
                merchant=row.parsed_merchant,
                amount=row.parsed_amount,
                transaction_type=transaction_type,
                category_id=category_id,
                currency=row.parsed_currency or "CAD",
                source_row_hash=source_row_hash,
                source_file_hash=run.file_hash,
                external_transaction_key=row.external_transaction_key,
                reviewed=True,
            )
            raw.transaction_id = transaction.id
            raw.status = "imported"
            run.rows_imported += 1
        else:
            raw.status = "needs_review"
            run.rows_needing_review += 1

        session.add(raw)


def _save_statement_result(
    session: Session,
    run: FinanceImportRun,
    result: ParsedResult,
    *,
    account_id: int | None,
    settings: FinanceImportSettings,
) -> None:
    metadata = result.statement
    statement = FinancialStatement(
        account_id=account_id,
        import_run_id=run.id,
        institution=metadata.institution if metadata else result.detected_institution,
        statement_type=metadata.statement_type if metadata else "unknown_pdf",
        statement_period_start=metadata.statement_period_start if metadata else None,
        statement_period_end=metadata.statement_period_end if metadata else None,
        statement_date=metadata.statement_date if metadata else None,
        payment_due_date=metadata.payment_due_date if metadata else None,
        new_balance=metadata.new_balance if metadata else None,
        minimum_payment_due=metadata.minimum_payment_due if metadata else None,
        account_last4=metadata.account_last4 if metadata else None,
        currency=metadata.currency if metadata else "CAD",
        source_file_hash=run.file_hash,
    )
    session.add(statement)
    session.flush()
    run.statement_id = statement.id

    for row in result.transactions:
        source_row_hash = make_source_row_hash(
            account_id,
            row.parsed_date,
            row.parsed_amount,
            row.parsed_description,
            row.parsed_currency or statement.currency,
        )
        duplicate = is_duplicate_transaction(
            session,
            account_id=account_id,
            parsed_date=row.parsed_date,
            parsed_amount=row.parsed_amount,
            description=row.parsed_description,
            source_row_hash=source_row_hash,
        )
        raw = StatementTransactionRaw(
            statement_id=statement.id,
            import_run_id=run.id,
            raw_text=row.raw_text or "",
            parsed_date=row.parsed_date,
            parsed_posted_date=row.parsed_posted_date,
            parsed_description=row.parsed_description,
            parsed_amount=row.parsed_amount,
            parsed_currency=row.parsed_currency or statement.currency,
            parsed_type=row.parsed_transaction_type or "unknown",
            confidence_score=row.confidence_score,
            source_row_hash=source_row_hash,
            status="duplicate" if duplicate else "needs_review",
        )
        if duplicate:
            run.rows_skipped_duplicate += 1
        else:
            run.rows_needing_review += 1
        session.add(raw)

    if metadata and metadata.payment_due_date and "american express" in (metadata.institution or "").lower():
        _upsert_statement_bill(
            session,
            account_id,
            "Pay Amex",
            metadata.new_balance or 0,
            metadata.payment_due_date,
        )

    if settings.require_review_for_pdf:
        run.requires_review = True


def _create_transaction_from_raw(session: Session, raw: ImportedTransactionRaw) -> Transaction:
    return _create_transaction(
        session,
        account_id=raw.final_account_id or raw.account_id,
        import_run_id=raw.import_run_id,
        date=raw.parsed_date,
        posted_date=raw.parsed_posted_date,
        description=raw.parsed_description,
        merchant=raw.parsed_merchant,
        amount=raw.parsed_amount,
        transaction_type=raw.parsed_transaction_type or "unknown",
        category_id=raw.suggested_category_id,
        currency=raw.parsed_currency or "CAD",
        source_row_hash=raw.source_row_hash,
        reviewed=True,
    )


def _create_transaction(
    session: Session,
    *,
    account_id: int | None,
    import_run_id: int,
    date,
    posted_date,
    description: str | None,
    merchant: str | None,
    amount: float | None,
    transaction_type: str,
    category_id: int | None = None,
    currency: str = "CAD",
    source_row_hash: str | None = None,
    source_file_hash: str | None = None,
    external_transaction_key: str | None = None,
    reviewed: bool = True,
) -> Transaction:
    if date is None or amount is None or not description:
        raise ValueError("Raw transaction needs date, description, and amount before approval.")
    duplicate = is_duplicate_transaction(
        session,
        account_id=account_id,
        parsed_date=date,
        parsed_amount=amount,
        description=description,
        source_row_hash=source_row_hash,
    )
    if duplicate:
        raise ValueError("Transaction already exists.")
    transaction = Transaction(
        account_id=account_id,
        import_run_id=import_run_id,
        date=date,
        posted_date=posted_date,
        description=description,
        merchant=merchant,
        amount=amount,
        transaction_type=transaction_type,
        category_id=category_id,
        currency=currency,
        source="file_import",
        source_file_hash=source_file_hash,
        source_row_hash=source_row_hash,
        external_transaction_key=external_transaction_key,
        pending=False,
        reviewed=reviewed,
    )
    session.add(transaction)
    session.flush()
    return transaction


def _statement_type_to_transaction_type(statement_type: str | None) -> str:
    if statement_type in {"payment", "credit"}:
        return "payment"
    if statement_type in {"refund"}:
        return "refund"
    if statement_type in {"fee", "interest", "purchase"}:
        return "expense"
    return "unknown"


def _upsert_statement_bill(session: Session, account_id: int | None, name: str, amount: float, due_date) -> None:
    bill = session.exec(select(Bill).where(Bill.name == name)).first()
    if bill is None:
        bill = Bill(
            name=name,
            amount=amount,
            due_day=due_date.day,
            due_date=due_date,
            frequency="monthly",
            account_id=account_id,
            reminder_days_before=3,
            active=True,
        )
    else:
        bill.amount = amount
        bill.due_day = due_date.day
        bill.due_date = due_date
        bill.account_id = account_id or bill.account_id
        bill.reminder_days_before = bill.reminder_days_before or 3
        bill.active = True
    session.add(bill)
    session.flush()
    create_amex_payment_request(session, bill, due_date)


def _sync_statement_archive_path(session: Session, run: FinanceImportRun) -> None:
    if run.statement_id is None:
        return
    statement = session.get(FinancialStatement, run.statement_id)
    if statement is None:
        return
    statement.archived_file_path = run.archived_file_path
    statement.updated_at = utc_now()
    session.add(statement)


def _recount_run(session: Session, run_id: int) -> None:
    run = session.get(FinanceImportRun, run_id)
    if run is None:
        return
    transaction_rows = list(session.exec(select(ImportedTransactionRaw).where(ImportedTransactionRaw.import_run_id == run_id)).all())
    statement_rows = list(session.exec(select(StatementTransactionRaw).where(StatementTransactionRaw.import_run_id == run_id)).all())
    all_rows = transaction_rows + statement_rows
    run.rows_found = len(all_rows)
    run.rows_imported = sum(1 for row in all_rows if row.status == "imported")
    run.rows_needing_review = sum(1 for row in all_rows if row.status == "needs_review")
    run.rows_skipped_duplicate = sum(1 for row in all_rows if row.status == "duplicate")
    run.rows_failed = sum(1 for row in all_rows if row.status == "failed")
    if run.rows_needing_review:
        run.status = "imported_with_review" if run.rows_imported else "needs_review"
        run.requires_review = True
    elif run.status in {"needs_review", "imported_with_review"}:
        run.status = "imported"
        run.requires_review = False
    session.add(run)


def _create_attention_review_if_needed(session: Session, run: FinanceImportRun, *, account_detection_reason: str | None = None) -> None:
    if run.account_resolution_status == "mismatch":
        review = create_review_item(
            session,
            source_module="finance",
            source_object_type="finance_import_run",
            source_object_id=run.id,
            title=f"Review finance import account mismatch: {run.original_filename}",
            description=run.error_message or "The selected account conflicts with account or currency evidence found in the file.",
            severity="important",
            action_url="/finances/imports",
        )
    elif run.status == "needs_mapping":
        review = create_review_item(
            session,
            source_module="finance",
            source_object_type="finance_import_run",
            source_object_id=run.id,
            title=f"Map finance import account: {run.original_filename}",
            description=account_detection_reason or "The file could not be confidently mapped to a financial account.",
            severity="important",
            action_url="/finances/imports",
        )
    elif run.status in {"needs_review", "imported_with_review"}:
        review = create_review_item(
            session,
            source_module="finance",
            source_object_type="finance_import_run",
            source_object_id=run.id,
            title=f"Review imported finance rows: {run.original_filename}",
            description=run.error_message or "Some imported rows need review before they become transactions.",
            severity="warning" if run.status == "needs_review" else "info",
            action_url="/finances/imports",
        )
    else:
        return

    run.review_item_id = review.id
    session.add(run)
    session.commit()
    session.refresh(run)


def _create_uncategorized_review_request_if_needed(session: Session) -> None:
    count = len(
        list(
            session.exec(
                select(Transaction).where(
                    Transaction.source == "file_import",
                    Transaction.category_id == None,  # noqa: E711
                )
            ).all()
        )
    )
    if count:
        create_uncategorized_transactions_review_request(session, count=count)
