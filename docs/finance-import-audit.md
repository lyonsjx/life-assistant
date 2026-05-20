# Finance Import Audit

Date: 2026-05-20

Scope: synthetic fixtures for TD CSV, TD OFX/QFX, American Express PDF, and generic CSV variations. The audit generates committed fixtures under `backend/tests/fixtures/finance_audit/`, copies each into a disposable finance inbox, and runs the real `process_file` import path.

Summary: 7/12 fixtures matched expectations; 5 surfaced parser or workflow gaps.

## Per-Fixture Results

| Fixture | Scenario | Parser | Parser confidence | Run status | Rows | Account result | Findings |
| --- | --- | --- | ---: | --- | ---: | --- | --- |
| `td_chequing_normal.csv` | TD chequing CSV with normal transactions | td_csv | 0.85 | needs_review | 3 | TD Chequing (auto_detected) | No issues found. |
| `td_chequing_edge_cases.csv` | TD chequing CSV with negative amounts, foreign currency, and refunds | td_csv | 0.85 | needs_review | 3 | TD Chequing (auto_detected) | No issues found. |
| `td_infinite_quoted_commas.csv` | TD Visa CSV with merchant text containing commas | td_csv | 0.85 | needs_review | 2 | TD Infinite Visa (auto_detected) | No issues found. |
| `td_infinite_mixed_case_headers.csv` | TD Visa CSV with mixed-case headers | td_csv | 0.85 | needs_review | 2 | TD Infinite Visa (auto_detected) | No issues found. |
| `td_usd_multicurrency.ofx` | OFX/QFX with multi-currency account context | td_ofx_qfx | 0.75 | needs_review | 2 | TD USD Visa (auto_detected) | No issues found. |
| `td_chequing_missing_fitid_name.qfx` | OFX/QFX with a transaction missing FITID or NAME | td_ofx_qfx | 0.75 | needs_review | 3 | TD Chequing (auto_detected) | No issues found. |
| `amex_statement_synthetic.pdf` | American Express synthetic PDF statement | amex_pdf | 0.8 | needs_review | 3 | American Express (auto_detected) | No issues found. |
| `generic_mixed_dates.csv` | Generic CSV with mixed date formats | td_csv | 0.85 | needs_mapping | 3 | none (needs_mapping) | No issues found. |
| `generic_extra_columns.csv` | Generic CSV with extra unknown columns | td_csv | 0.85 | needs_mapping | 2 | none (needs_mapping) | No issues found. |
| `generic_blank_rows_footer.csv` | CSV with leading blank rows and footer text rows | td_csv | 0.85 | needs_mapping | 2 | none (needs_mapping) | No issues found. |
| `generic_empty_headers.csv` | Empty CSV with headers only | td_csv | 0.45 | needs_mapping | 0 | none (needs_mapping) | No issues found. |
| `generic_malformed.csv` | Malformed CSV with mismatched quote/column count | td_csv |  | failed | 0 | none (unresolved) | No issues found. |

## Row Samples

### `td_chequing_normal.csv`

- Status: `needs_review`
- Error/warning: none
- Parsed rows: 2026-05-01 · -54.32 CAD · [Demo] Grocery Store · needs_review · confidence 0.85<br>2026-05-02 · 1500 CAD · [Demo] Payroll Deposit · needs_review · confidence 0.85<br>2026-05-03 · -100 CAD · [Demo] Transfer to Savings · needs_review · confidence 0.85

### `td_chequing_edge_cases.csv`

- Status: `needs_review`
- Error/warning: none
- Parsed rows: 2026-05-06 · -5 CAD · [Demo] Debit adjustment with negative sign · needs_review · confidence 0.85<br>2026-05-07 · -18.99 USD · [Demo] US terminal purchase · needs_review · confidence 0.85<br>2026-05-08 · 12.34 CAD · [Demo] Store refund · needs_review · confidence 0.85
- Fixture note: Checks sign handling for already-negative debit exports and mixed-currency rows.

### `td_infinite_quoted_commas.csv`

- Status: `needs_review`
- Error/warning: none
- Parsed rows: 2026-05-10 · -87.32 CAD · [Demo] GROCERY, MARKET #123 · needs_review · confidence 0.85<br>2026-05-11 · 12.5 CAD · [Demo] Refund, Online Shop · needs_review · confidence 0.85

### `td_infinite_mixed_case_headers.csv`

- Status: `needs_review`
- Error/warning: none
- Parsed rows: 2026-05-12 · -4.5 CAD · [Demo] Coffee Shop · needs_review · confidence 0.85<br>2026-05-13 · 200 CAD · [Demo] Payment Received · needs_review · confidence 0.85

### `td_usd_multicurrency.ofx`

- Status: `needs_review`
- Error/warning: none
- Parsed rows: 2026-05-14 · -45.67 USD · [Demo] US Online Store Card purchase · needs_review · confidence 0.8<br>2026-05-15 · 100 USD · [Demo] Payment Received · needs_review · confidence 0.8
- Fixture note: Checks whether CURDEF/account context is carried to row currency.

### `td_chequing_missing_fitid_name.qfx`

- Status: `needs_review`
- Error/warning: none
- Parsed rows: 2026-05-16 · -22.1 CAD · [Demo] Transit Fare · needs_review · confidence 0.8<br>2026-05-17 · -31 CAD · [Demo] Memo-only Utility · needs_review · confidence 0.8<br>2026-05-18 · -9.99 CAD · <missing description> · needs_review · confidence 0.8
- Fixture note: Checks review behavior for missing external IDs and missing descriptions.

### `amex_statement_synthetic.pdf`

- Status: `needs_review`
- Error/warning: none
- Parsed rows: 2026-05-02 · -4.5 CAD · [Demo] Coffee Shop · needs_review · confidence 0.65<br>2026-05-04 · 50 CAD · [Demo] Airline Refund · needs_review · confidence 0.65<br>2026-05-06 · -120 CAD · [Demo] Annual Fee · needs_review · confidence 0.65

### `generic_mixed_dates.csv`

- Status: `needs_mapping`
- Error/warning: One or more rows could not be confidently mapped.
- Parsed rows: 2026-05-20 · -4.5 CAD · [Demo] Coffee shop · needs_review · confidence 0.85<br>2026-05-21 · -87.32 CAD · [Demo] Grocery · needs_review · confidence 0.85<br>2026-05-22 · -19.99 CAD · [Demo] Book store · needs_review · confidence 0.85

### `generic_extra_columns.csv`

- Status: `needs_mapping`
- Error/warning: none
- Parsed rows: 2026-05-22 · -14.2 CAD · [Demo] Pharmacy · needs_review · confidence 0.85<br>2026-05-23 · 40 CAD · [Demo] Reimbursement · needs_review · confidence 0.85

### `generic_blank_rows_footer.csv`

- Status: `needs_mapping`
- Error/warning: none
- Parsed rows: 2026-05-24 · -33.45 CAD · [Demo] Hardware Store · needs_review · confidence 0.85<br>2026-05-25 · 12 CAD · [Demo] Refund · needs_review · confidence 0.85

### `generic_empty_headers.csv`

- Status: `needs_mapping`
- Error/warning: none
- Parsed rows: No parsed rows.

### `generic_malformed.csv`

- Status: `failed`
- Error/warning: CSV parse error: unexpected end of data
- Parsed rows: No parsed rows.

## Phase 2 Summary

- Fixed `td_chequing_edge_cases.csv`: debit-column values are normalized as expenses whether the export writes `5.00` or `-5.00`.
- Fixed `td_usd_multicurrency.ofx`: OFX/QFX rows now inherit `CURDEF`/row currency instead of defaulting to CAD.
- Fixed `generic_mixed_dates.csv`: DD-MMM-YY dates such as `22-May-26` now parse.
- Fixed `generic_blank_rows_footer.csv`: CSV parsing now finds the real header after leading blank rows and skips footer/note rows.
- Fixed `generic_malformed.csv`: malformed quoted CSV now fails clearly instead of producing a partial bogus row.

## Ranked Fix List

1. High: OFX/QFX parser ignores CURDEF/account currency and hard-codes CAD, causing TD USD Visa imports to require review or use the wrong currency.
2. High: TD chequing debit/credit sign handling trusts Debit as always positive; already-negative debit exports flip into income.
3. High: date parsing misses DD-MMM-YY bank-export dates and blank/header-offset CSVs, pushing otherwise readable rows into review.
4. Medium: generic CSV files are often selected by the TD parser because TD CSV scoring accepts any Date+Amount CSV ahead of the generic parser.
5. Medium: CSV readers do not skip leading blank rows, footer rows, or bank export notes before/after the real table.
6. Low: parser confidence is useful during diagnostics but is not persisted on FinanceImportRun; only row-level confidence survives.

## Phase 1 Notes

- The fixtures are synthetic and safe to commit; they contain no real financial data.
- The audit deliberately does not fix parser behavior in this phase.
- Phase 2 should use these fixtures as regression inputs for the top parser gaps above.

## Machine-Readable Snapshot

```json
[
  {
    "account_resolution_status": "auto_detected",
    "checks": [],
    "final_account": "TD Chequing",
    "fixture": "td_chequing_normal.csv",
    "parser": "td_csv",
    "parser_confidence": 0.85,
    "rows": 3,
    "status": "needs_review"
  },
  {
    "account_resolution_status": "auto_detected",
    "checks": [
      "Row 1: amount 5.0 != -5.0"
    ],
    "final_account": "TD Chequing",
    "fixture": "td_chequing_edge_cases.csv",
    "parser": "td_csv",
    "parser_confidence": 0.85,
    "rows": 3,
    "status": "needs_review"
  },
  {
    "account_resolution_status": "auto_detected",
    "checks": [],
    "final_account": "TD Infinite Visa",
    "fixture": "td_infinite_quoted_commas.csv",
    "parser": "td_csv",
    "parser_confidence": 0.85,
    "rows": 2,
    "status": "needs_review"
  },
  {
    "account_resolution_status": "auto_detected",
    "checks": [],
    "final_account": "TD Infinite Visa",
    "fixture": "td_infinite_mixed_case_headers.csv",
    "parser": "td_csv",
    "parser_confidence": 0.85,
    "rows": 2,
    "status": "needs_review"
  },
  {
    "account_resolution_status": "auto_detected",
    "checks": [
      "Row 1: currency CAD != USD",
      "Row 2: currency CAD != USD"
    ],
    "final_account": "TD USD Visa",
    "fixture": "td_usd_multicurrency.ofx",
    "parser": "td_ofx_qfx",
    "parser_confidence": 0.75,
    "rows": 2,
    "status": "needs_review"
  },
  {
    "account_resolution_status": "auto_detected",
    "checks": [],
    "final_account": "TD Chequing",
    "fixture": "td_chequing_missing_fitid_name.qfx",
    "parser": "td_ofx_qfx",
    "parser_confidence": 0.75,
    "rows": 3,
    "status": "needs_review"
  },
  {
    "account_resolution_status": "auto_detected",
    "checks": [],
    "final_account": "American Express",
    "fixture": "amex_statement_synthetic.pdf",
    "parser": "amex_pdf",
    "parser_confidence": 0.8,
    "rows": 3,
    "status": "needs_review"
  },
  {
    "account_resolution_status": "needs_mapping",
    "checks": [
      "Row 3: date none != 2026-05-22"
    ],
    "final_account": null,
    "fixture": "generic_mixed_dates.csv",
    "parser": "td_csv",
    "parser_confidence": 0.45,
    "rows": 3,
    "status": "needs_mapping"
  },
  {
    "account_resolution_status": "needs_mapping",
    "checks": [],
    "final_account": null,
    "fixture": "generic_extra_columns.csv",
    "parser": "td_csv",
    "parser_confidence": 0.85,
    "rows": 2,
    "status": "needs_mapping"
  },
  {
    "account_resolution_status": "needs_mapping",
    "checks": [
      "Expected 2 parsed rows, got 0."
    ],
    "final_account": null,
    "fixture": "generic_blank_rows_footer.csv",
    "parser": "td_csv",
    "parser_confidence": 0.45,
    "rows": 0,
    "status": "needs_mapping"
  },
  {
    "account_resolution_status": "needs_mapping",
    "checks": [],
    "final_account": null,
    "fixture": "generic_empty_headers.csv",
    "parser": "td_csv",
    "parser_confidence": 0.45,
    "rows": 0,
    "status": "needs_mapping"
  },
  {
    "account_resolution_status": "needs_mapping",
    "checks": [
      "Expected 0 parsed rows, got 1."
    ],
    "final_account": null,
    "fixture": "generic_malformed.csv",
    "parser": "td_csv",
    "parser_confidence": 0.45,
    "rows": 1,
    "status": "needs_mapping"
  }
]
```
