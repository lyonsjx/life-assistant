from __future__ import annotations

import csv
import json
import shutil
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.finance_imports.file_utils import ensure_import_folders  # noqa: E402
from app.finance_imports.import_service import (  # noqa: E402
    _extract_pdf_text_if_possible,
    _select_parser,
    get_default_source,
    get_import_settings,
    process_file,
)
from app.main import seed_default_finance_import_data, seed_default_schedule_data  # noqa: E402
from app.models import (  # noqa: E402
    ImportedTransactionRaw,
    StatementTransactionRaw,
)


FIXTURE_DIR = BACKEND_ROOT / "tests" / "fixtures" / "finance_audit"
REPORT_PATH = REPO_ROOT / "docs" / "finance-import-audit.md"


@dataclass(frozen=True)
class ExpectedRow:
    parsed_date: str | None = None
    amount: float | None = None
    description_contains: str | None = None
    currency: str | None = None


@dataclass(frozen=True)
class FixtureSpec:
    filename: str
    title: str
    content: str | bytes
    expected_account: str | None
    expected_rows: list[ExpectedRow] = field(default_factory=list)
    expected_to_import: bool = True
    notes: str = ""


@dataclass
class RowResult:
    parsed_date: str | None
    amount: float | None
    description: str | None
    currency: str | None
    confidence: float
    status: str


@dataclass
class FixtureResult:
    spec: FixtureSpec
    run_status: str
    parser_name: str | None
    parser_confidence: float | None
    run_error: str | None
    rows_found: int
    raw_rows: int
    statement_rows: int
    detected_account: str | None
    final_account: str | None
    account_resolution_status: str
    row_results: list[RowResult]
    checks: list[str]


def _csv_text(rows: list[list[str]]) -> str:
    from io import StringIO

    output = StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerows(rows)
    return output.getvalue()


def _escape_pdf_text(value: str) -> str:
    return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _minimal_text_pdf(lines: list[str]) -> bytes:
    content_lines = ["BT", "/F1 10 Tf", "50 760 Td"]
    for index, line in enumerate(lines):
        if index:
            content_lines.append("0 -14 Td")
        content_lines.append(f"({_escape_pdf_text(line)}) Tj")
    content_lines.append("ET")
    content = "\n".join(content_lines).encode("latin-1")
    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n"
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        b"5 0 obj\n<< /Length " + str(len(content)).encode("ascii") + b" >>\nstream\n" + content + b"\nendstream\nendobj\n",
    ]
    data = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for obj in objects:
        offsets.append(len(data))
        data.extend(obj)
    xref_offset = len(data)
    data.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for offset in offsets:
        data.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    data.extend(f"trailer\n<< /Root 1 0 R /Size {len(objects) + 1} >>\nstartxref\n{xref_offset}\n%%EOF\n".encode("ascii"))
    return bytes(data)


def _fixture_specs() -> list[FixtureSpec]:
    return [
        FixtureSpec(
            filename="td_chequing_normal.csv",
            title="TD chequing CSV with normal transactions",
            content=_csv_text(
                [
                    ["Date", "Description", "Debit", "Credit", "Balance", "Currency"],
                    ["2026-05-01", "[Demo] Grocery Store", "54.32", "", "1200.00", "CAD"],
                    ["2026-05-02", "[Demo] Payroll Deposit", "", "1500.00", "2700.00", "CAD"],
                    ["2026-05-03", "[Demo] Transfer to Savings", "100.00", "", "2600.00", "CAD"],
                ]
            ),
            expected_account="TD Chequing",
            expected_rows=[
                ExpectedRow("2026-05-01", -54.32, "Grocery", "CAD"),
                ExpectedRow("2026-05-02", 1500.0, "Payroll", "CAD"),
                ExpectedRow("2026-05-03", -100.0, "Transfer", "CAD"),
            ],
        ),
        FixtureSpec(
            filename="td_chequing_edge_cases.csv",
            title="TD chequing CSV with negative amounts, foreign currency, and refunds",
            content=_csv_text(
                [
                    ["Date", "Description", "Debit", "Credit", "Balance", "Currency"],
                    ["2026-05-06", "[Demo] Debit adjustment with negative sign", "-5.00", "", "2595.00", "CAD"],
                    ["2026-05-07", "[Demo] US terminal purchase", "18.99", "", "2576.01", "USD"],
                    ["2026-05-08", "[Demo] Store refund", "", "12.34", "2588.35", "CAD"],
                ]
            ),
            expected_account="TD Chequing",
            expected_rows=[
                ExpectedRow("2026-05-06", -5.0, "negative sign", "CAD"),
                ExpectedRow("2026-05-07", -18.99, "US terminal", "USD"),
                ExpectedRow("2026-05-08", 12.34, "refund", "CAD"),
            ],
            notes="Checks sign handling for already-negative debit exports and mixed-currency rows.",
        ),
        FixtureSpec(
            filename="td_infinite_quoted_commas.csv",
            title="TD Visa CSV with merchant text containing commas",
            content=_csv_text(
                [
                    ["Transaction Date", "Posted Date", "Description", "Amount", "Currency"],
                    ["2026-05-10", "2026-05-11", "[Demo] GROCERY, MARKET #123", "87.32", "CAD"],
                    ["2026-05-11", "2026-05-12", "[Demo] Refund, Online Shop", "-12.50", "CAD"],
                ]
            ),
            expected_account="TD Infinite Visa",
            expected_rows=[
                ExpectedRow("2026-05-10", -87.32, "GROCERY, MARKET", "CAD"),
                ExpectedRow("2026-05-11", 12.5, "Refund, Online", "CAD"),
            ],
        ),
        FixtureSpec(
            filename="td_infinite_mixed_case_headers.csv",
            title="TD Visa CSV with mixed-case headers",
            content=_csv_text(
                [
                    ["date", "POSTED DATE", "Merchant", "amount", "currency"],
                    ["2026-05-12", "2026-05-13", "[Demo] Coffee Shop", "4.50", "CAD"],
                    ["2026-05-13", "2026-05-13", "[Demo] Payment Received", "-200.00", "CAD"],
                ]
            ),
            expected_account="TD Infinite Visa",
            expected_rows=[
                ExpectedRow("2026-05-12", -4.5, "Coffee", "CAD"),
                ExpectedRow("2026-05-13", 200.0, "Payment", "CAD"),
            ],
        ),
        FixtureSpec(
            filename="td_usd_multicurrency.ofx",
            title="OFX/QFX with multi-currency account context",
            content=(
                "<OFX><SIGNONMSGSRSV1><SONRS><STATUS><CODE>0</CODE></STATUS></SONRS></SIGNONMSGSRSV1>"
                "<BANKMSGSRSV1><STMTTRNRS><STMTRS><CURDEF>USD</CURDEF><BANKACCTFROM><ACCTID>TD USD Visa</ACCTID></BANKACCTFROM>"
                "<BANKTRANLIST>"
                "<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20260514120000<TRNAMT>-45.67<FITID>usd-1<NAME>[Demo] US Online Store<MEMO>Card purchase</STMTTRN>"
                "<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20260515120000<TRNAMT>100.00<FITID>usd-2<NAME>[Demo] Payment Received</STMTTRN>"
                "</BANKTRANLIST></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>"
            ),
            expected_account="TD USD Visa",
            expected_rows=[
                ExpectedRow("2026-05-14", -45.67, "US Online", "USD"),
                ExpectedRow("2026-05-15", 100.0, "Payment", "USD"),
            ],
            notes="Checks whether CURDEF/account context is carried to row currency.",
        ),
        FixtureSpec(
            filename="td_chequing_missing_fitid_name.qfx",
            title="OFX/QFX with a transaction missing FITID or NAME",
            content=(
                "<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><BANKACCTFROM><ACCTID>TD Chequing</ACCTID></BANKACCTFROM>"
                "<BANKTRANLIST>"
                "<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20260516120000<TRNAMT>-22.10<NAME>[Demo] Transit Fare</STMTTRN>"
                "<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20260517120000<TRNAMT>-31.00<FITID>missing-name-1<MEMO>[Demo] Memo-only Utility</STMTTRN>"
                "<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20260518120000<TRNAMT>-9.99<FITID>missing-name-2</STMTTRN>"
                "</BANKTRANLIST></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>"
            ),
            expected_account="TD Chequing",
            expected_rows=[
                ExpectedRow("2026-05-16", -22.1, "Transit", "CAD"),
                ExpectedRow("2026-05-17", -31.0, "Memo-only", "CAD"),
                ExpectedRow("2026-05-18", -9.99, None, "CAD"),
            ],
            notes="Checks review behavior for missing external IDs and missing descriptions.",
        ),
        FixtureSpec(
            filename="amex_statement_synthetic.pdf",
            title="American Express synthetic PDF statement",
            content=_minimal_text_pdf(
                [
                    "American Express",
                    "Card Ending 1004",
                    "Statement Date May 20, 2026",
                    "Transactions May 1, 2026 - May 20, 2026",
                    "New Balance $321.09",
                    "Minimum Payment Due $25.00",
                    "Payment Due Date June 10, 2026",
                    "May 2 May 3 [Demo] Coffee Shop $4.50",
                    "May 4 May 5 [Demo] Airline Refund ($50.00)",
                    "May 6 May 6 [Demo] Annual Fee $120.00",
                ]
            ),
            expected_account="American Express",
            expected_rows=[
                ExpectedRow("2026-05-02", -4.5, "Coffee", "CAD"),
                ExpectedRow("2026-05-04", 50.0, "Refund", "CAD"),
                ExpectedRow("2026-05-06", -120.0, "Annual Fee", "CAD"),
            ],
        ),
        FixtureSpec(
            filename="generic_mixed_dates.csv",
            title="Generic CSV with mixed date formats",
            content=_csv_text(
                [
                    ["Date", "Description", "Amount", "Currency"],
                    ["05/20/2026", "[Demo] Coffee shop", "-4.50", "CAD"],
                    ["2026-05-21", "[Demo] Grocery", "-87.32", "CAD"],
                    ["22-May-26", "[Demo] Book store", "-19.99", "CAD"],
                ]
            ),
            expected_account=None,
            expected_rows=[
                ExpectedRow("2026-05-20", -4.5, "Coffee", "CAD"),
                ExpectedRow("2026-05-21", -87.32, "Grocery", "CAD"),
                ExpectedRow("2026-05-22", -19.99, "Book", "CAD"),
            ],
        ),
        FixtureSpec(
            filename="generic_extra_columns.csv",
            title="Generic CSV with extra unknown columns",
            content=_csv_text(
                [
                    ["Date", "Description", "Amount", "Currency", "Card Last 4", "Posted By", "Ignored Column"],
                    ["2026-05-22", "[Demo] Pharmacy", "-14.20", "CAD", "1234", "Bank Export", "noise"],
                    ["2026-05-23", "[Demo] Reimbursement", "40.00", "CAD", "1234", "Bank Export", "noise"],
                ]
            ),
            expected_account=None,
            expected_rows=[
                ExpectedRow("2026-05-22", -14.2, "Pharmacy", "CAD"),
                ExpectedRow("2026-05-23", 40.0, "Reimbursement", "CAD"),
            ],
        ),
        FixtureSpec(
            filename="generic_blank_rows_footer.csv",
            title="CSV with leading blank rows and footer text rows",
            content=(
                "\n\n"
                "Date,Description,Amount,Currency\n"
                "2026-05-24,[Demo] Hardware Store,-33.45,CAD\n"
                "2026-05-25,[Demo] Refund,12.00,CAD\n"
                "\n"
                "Downloaded from demo bank on 2026-05-26,,,\n"
                "End of report,,,\n"
            ),
            expected_account=None,
            expected_rows=[
                ExpectedRow("2026-05-24", -33.45, "Hardware", "CAD"),
                ExpectedRow("2026-05-25", 12.0, "Refund", "CAD"),
            ],
        ),
        FixtureSpec(
            filename="generic_empty_headers.csv",
            title="Empty CSV with headers only",
            content="Date,Description,Amount,Currency\n",
            expected_account=None,
            expected_rows=[],
            expected_to_import=False,
        ),
        FixtureSpec(
            filename="generic_malformed.csv",
            title="Malformed CSV with mismatched quote/column count",
            content='Date,Description,Amount,Currency\n2026-05-26,"[Demo] Broken quote,-12.34,CAD\n',
            expected_account=None,
            expected_rows=[],
            expected_to_import=False,
        ),
    ]


def generate_fixtures() -> list[FixtureSpec]:
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    specs = _fixture_specs()
    for spec in specs:
        path = FIXTURE_DIR / spec.filename
        if isinstance(spec.content, bytes):
            path.write_bytes(spec.content)
        else:
            path.write_text(spec.content, encoding="utf-8")
    return specs


def _setup_session(import_root: Path) -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    session = Session(engine)
    seed_default_schedule_data(session)
    seed_default_finance_import_data(session)
    settings = get_import_settings(session)
    settings.default_watch_folder = str(import_root)
    settings.auto_import_csv = False
    settings.auto_import_ofx_qfx = False
    settings.require_review_for_pdf = True
    session.add(settings)
    session.commit()
    get_default_source(session, settings)
    ensure_import_folders(settings.default_watch_folder)
    return session


def _pre_parse(path: Path) -> tuple[str | None, float | None]:
    extracted_text = _extract_pdf_text_if_possible(path)
    parser = _select_parser(path, extracted_text)
    if parser is None:
        return None, None
    try:
        result = parser.parse(path)
    except Exception:
        return parser.parser_name, None
    return result.parser_name, result.confidence_score


def _row_results(raw_rows: list[ImportedTransactionRaw], statement_rows: list[StatementTransactionRaw]) -> list[RowResult]:
    rows: list[RowResult] = []
    for row in raw_rows:
        rows.append(
            RowResult(
                parsed_date=row.parsed_date.isoformat() if row.parsed_date else None,
                amount=row.parsed_amount,
                description=row.parsed_description,
                currency=row.parsed_currency,
                confidence=row.confidence_score,
                status=row.status,
            )
        )
    for row in statement_rows:
        rows.append(
            RowResult(
                parsed_date=row.parsed_date.isoformat() if row.parsed_date else None,
                amount=row.parsed_amount,
                description=row.parsed_description,
                currency=row.parsed_currency,
                confidence=row.confidence_score,
                status=row.status,
            )
        )
    return rows


def _amount_ok(actual: float | None, expected: float | None) -> bool:
    if actual is None or expected is None:
        return actual == expected
    return abs(actual - expected) < 0.01


def _checks_for(spec: FixtureSpec, result: FixtureResult) -> list[str]:
    checks: list[str] = []
    if spec.expected_to_import and result.run_status == "failed":
        checks.append(f"Expected importable file, but run failed: {result.run_error}")
    if not spec.expected_to_import and result.run_status not in {"failed", "needs_mapping", "needs_review"}:
        checks.append(f"Expected empty/malformed file to stay out of normal import, but status was {result.run_status}.")
    if spec.expected_account and result.final_account != spec.expected_account:
        checks.append(f"Expected account {spec.expected_account}, got {result.final_account or 'none'}.")
    if len(result.row_results) != len(spec.expected_rows):
        checks.append(f"Expected {len(spec.expected_rows)} parsed rows, got {len(result.row_results)}.")

    for index, expected in enumerate(spec.expected_rows):
        if index >= len(result.row_results):
            continue
        row = result.row_results[index]
        row_issues: list[str] = []
        if expected.parsed_date and row.parsed_date != expected.parsed_date:
            row_issues.append(f"date {row.parsed_date or 'none'} != {expected.parsed_date}")
        if not _amount_ok(row.amount, expected.amount):
            row_issues.append(f"amount {row.amount} != {expected.amount}")
        if expected.description_contains and expected.description_contains.lower() not in (row.description or "").lower():
            row_issues.append(f"description missing {expected.description_contains!r}")
        if expected.currency and row.currency != expected.currency:
            row_issues.append(f"currency {row.currency or 'none'} != {expected.currency}")
        if row_issues:
            checks.append(f"Row {index + 1}: " + "; ".join(row_issues))
    return checks


def _audit_fixture(session: Session, folders_root: Path, spec: FixtureSpec) -> FixtureResult:
    fixture_path = FIXTURE_DIR / spec.filename
    parser_name, parser_confidence = _pre_parse(fixture_path)
    folders = ensure_import_folders(folders_root)
    target_path = folders.inbox / spec.filename
    if target_path.exists():
        target_path.unlink()
    shutil.copy(fixture_path, target_path)

    run = process_file(session, target_path, stable_seconds=0)
    raw_rows = list(session.exec(select(ImportedTransactionRaw).where(ImportedTransactionRaw.import_run_id == run.id)).all())
    statement_rows = list(session.exec(select(StatementTransactionRaw).where(StatementTransactionRaw.import_run_id == run.id)).all())
    row_results = _row_results(raw_rows, statement_rows)
    result = FixtureResult(
        spec=spec,
        run_status=run.status,
        parser_name=run.parser_name or parser_name,
        parser_confidence=parser_confidence,
        run_error=run.error_message,
        rows_found=run.rows_found,
        raw_rows=len(raw_rows),
        statement_rows=len(statement_rows),
        detected_account=run.detected_account_name,
        final_account=run.final_account_id and _account_name(session, run.final_account_id),
        account_resolution_status=run.account_resolution_status,
        row_results=row_results,
        checks=[],
    )
    result.checks = _checks_for(spec, result)
    return result


def _account_name(session: Session, account_id: int) -> str | None:
    from app.models import FinancialAccount

    account = session.get(FinancialAccount, account_id)
    return account.name if account else None


def run_audit() -> list[FixtureResult]:
    specs = generate_fixtures()
    with TemporaryDirectory(prefix="life-assistant-finance-audit-") as tmp:
        session = _setup_session(Path(tmp) / "imports")
        try:
            return [_audit_fixture(session, Path(tmp) / "imports", spec) for spec in specs]
        finally:
            session.close()


def _fmt(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:.2f}".rstrip("0").rstrip(".")
    return str(value).replace("\n", " ")


def _sample_rows(rows: list[RowResult]) -> str:
    if not rows:
        return "No parsed rows."
    output = []
    for row in rows[:4]:
        output.append(
            f"{row.parsed_date or '?'} · {_fmt(row.amount)} {row.currency or ''} · "
            f"{row.description or '<missing description>'} · {row.status} · confidence {_fmt(row.confidence)}"
        )
    if len(rows) > 4:
        output.append(f"...and {len(rows) - 4} more")
    return "<br>".join(output)


def _ranked_fix_list(results: list[FixtureResult]) -> list[str]:
    checks = "\n".join("\n".join(result.checks) for result in results).lower()
    fixes: list[str] = []
    if "currency cad != usd" in checks:
        fixes.append(
            "High: OFX/QFX parser ignores CURDEF/account currency and hard-codes CAD, causing TD USD Visa imports to require review or use the wrong currency."
        )
    if "amount 5.0 != -5.0" in checks or "amount 5 != -5" in checks:
        fixes.append(
            "High: TD chequing debit/credit sign handling trusts Debit as always positive; already-negative debit exports flip into income."
        )
    if "date none" in checks:
        fixes.append(
            "High: date parsing misses DD-MMM-YY bank-export dates and blank/header-offset CSVs, pushing otherwise readable rows into review."
        )
    if any(result.spec.filename.startswith("generic_") and result.parser_name == "td_csv" for result in results):
        fixes.append(
            "Medium: generic CSV files are often selected by the TD parser because TD CSV scoring accepts any Date+Amount CSV ahead of the generic parser."
        )
    if any("expected 2 parsed rows" in "\n".join(result.checks).lower() for result in results):
        fixes.append(
            "Medium: CSV readers do not skip leading blank rows, footer rows, or bank export notes before/after the real table."
        )
    if any(result.parser_confidence is not None for result in results):
        fixes.append(
            "Low: parser confidence is useful during diagnostics but is not persisted on FinanceImportRun; only row-level confidence survives."
        )
    if not fixes:
        fixes.append("No parser gaps were detected by the synthetic audit fixtures.")
    return fixes


def write_report(results: list[FixtureResult]) -> None:
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    passed = sum(1 for result in results if not result.checks)
    failed = len(results) - passed
    lines = [
        "# Finance Import Audit",
        "",
        f"Date: {date.today().isoformat()}",
        "",
        "Scope: synthetic fixtures for TD CSV, TD OFX/QFX, American Express PDF, and generic CSV variations. "
        "The audit generates committed fixtures under `backend/tests/fixtures/finance_audit/`, copies each into a disposable finance inbox, and runs the real `process_file` import path.",
        "",
        f"Summary: {passed}/{len(results)} fixtures matched expectations; {failed} surfaced parser or workflow gaps.",
        "",
        "## Per-Fixture Results",
        "",
        "| Fixture | Scenario | Parser | Parser confidence | Run status | Rows | Account result | Findings |",
        "| --- | --- | --- | ---: | --- | ---: | --- | --- |",
    ]
    for result in results:
        account = result.final_account or result.detected_account or "none"
        findings = "; ".join(result.checks) if result.checks else "No issues found."
        lines.append(
            "| "
            + " | ".join(
                [
                    f"`{result.spec.filename}`",
                    result.spec.title,
                    result.parser_name or "none",
                    _fmt(result.parser_confidence),
                    result.run_status,
                    str(len(result.row_results)),
                    f"{account} ({result.account_resolution_status})",
                    findings.replace("|", "\\|"),
                ]
            )
            + " |"
        )

    lines.extend(["", "## Row Samples", ""])
    for result in results:
        lines.extend(
            [
                f"### `{result.spec.filename}`",
                "",
                f"- Status: `{result.run_status}`",
                f"- Error/warning: {result.run_error or 'none'}",
                f"- Parsed rows: {_sample_rows(result.row_results)}",
            ]
        )
        if result.spec.notes:
            lines.append(f"- Fixture note: {result.spec.notes}")
        lines.append("")

    lines.extend(["## Ranked Fix List", ""])
    for index, fix in enumerate(_ranked_fix_list(results), start=1):
        lines.append(f"{index}. {fix}")

    lines.extend(
        [
            "",
            "## Phase 1 Notes",
            "",
            "- The fixtures are synthetic and safe to commit; they contain no real financial data.",
            "- The audit deliberately does not fix parser behavior in this phase.",
            "- Phase 2 should use these fixtures as regression inputs for the top parser gaps above.",
            "",
            "## Machine-Readable Snapshot",
            "",
            "```json",
            json.dumps(
                [
                    {
                        "fixture": result.spec.filename,
                        "parser": result.parser_name,
                        "parser_confidence": result.parser_confidence,
                        "status": result.run_status,
                        "rows": len(result.row_results),
                        "account_resolution_status": result.account_resolution_status,
                        "final_account": result.final_account,
                        "checks": result.checks,
                    }
                    for result in results
                ],
                indent=2,
                sort_keys=True,
            ),
            "```",
            "",
        ]
    )
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    results = run_audit()
    write_report(results)
    print(f"Wrote {REPORT_PATH}")
    for result in results:
        status = "ok" if not result.checks else "review"
        print(f"{status:6} {result.spec.filename:38} {result.run_status:20} rows={len(result.row_results)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
