# Vyron Finance Recovery Tool

**Version:** v1.0.0
**Platform:** Windows (desktop)

## Purpose

The Vyron Finance Recovery Tool reconstructs a complete financial year
from exported accounting data. Given a set of Excel exports — bank
statements, customer invoices and credit notes, supplier invoices — it
imports and validates the data, automatically matches bank transactions
against open invoices, generates and posts double-entry journals, and
produces a full set of financial reports: General Ledger, Trial Balance,
Income Statement, Balance Sheet, VAT Report, Bank Reconciliation, Aged
Debtors, Aged Creditors, and supporting allocation/journal reports.

It is a standalone, single-user, offline desktop tool — a local SQLite
database, no authentication, no network services, no multi-user
functionality. This is **not** part of the Vyron Finance SaaS product.

## Features

- **Import** — bank statements, customer invoices, customer credit notes,
  and supplier invoices from Excel, with alias-based column mapping,
  per-row validation, duplicate detection, and a persisted import history.
- **Bank transaction classification** — every imported bank line is
  automatically tagged (Customer Receipt, Supplier Payment, Bank Charge,
  Interest Received, Transfer, Cash Withdrawal, Cash Deposit, Salary,
  Loan, or Unknown).
- **Matching engine** — an 8-level rule cascade (exact invoice number,
  customer/supplier name + exact amount, amount tolerance, amount + date
  similarity, multi-invoice FIFO allocation, partial payment, advance
  payment, unknown) with confidence scoring and a manual review screen
  (Accept / Reject / Manual Allocation / Split Receipt). Customer and
  supplier matching share one generic engine — no duplicated logic.
- **Journal engine** — 10 journal types (Sales Invoice, Customer Credit
  Note, Customer Receipt, Supplier Invoice, Supplier Credit Note, Supplier
  Payment, Bank Charges, Interest Received, Opening Balance, Manual
  Journal) with automatic numbering, full validation (must balance, valid
  accounts, valid dates, positive amounts), and a Draft → Approved /
  Rejected → Posted workflow.
- **Chart of accounts** — a seeded default chart (Bank, Debtors,
  Creditors, Sales, Sales Returns, Purchases, VAT Input, VAT Output,
  Interest Received, Bank Charges, Retained Income, Suspense), open to
  future expansion.
- **General Ledger posting** — only Approved journals can be posted;
  posting is batched (with a posting batch number, journal count,
  transaction count) and fully audited (posted_by, posted_datetime,
  financial year/period on every GL line). Reversals create a new
  reversing journal rather than deleting anything.
- **Reporting** — Trial Balance, Income Statement, Balance Sheet, VAT
  Report, Bank Reconciliation, Aged Debtors, Aged Creditors, Customer/
  Supplier Allocation Reports, Journal Listing, Journal Detail, and
  Balance Validation, all exportable to Excel.
- **Recovery Dashboard** — live progress across 12 checkpoints (imports,
  matching, journals, posting, Trial Balance, VAT, bank reconciliation,
  financial statements), with completion %, warnings, outstanding tasks,
  and errors.
- **Recovery Wizard** — an 8-step guided workflow (Import → Match →
  Review Exceptions → Generate Journals → Approve → Post → Reconcile →
  Report) that unlocks each step only once the previous one is complete.
- **Diagnostics & Data Safety** — database status, import history,
  journal/posting status, live validation results, and a log file viewer;
  plus Backup / Restore / Export Database, Clear Imported Data, and Reset
  Recovery Project, each requiring confirmation.
- **Final Validation** — a one-click check across 9 rules (unmatched
  mandatory transactions, unposted approved journals, unbalanced
  journals, Trial Balance, Balance Sheet, GL balances, Debtors/Creditors
  control accounts, VAT control, bank reconciliation), each reported
  individually as PASS/FAIL with detail.
- **Generate Complete Financial Year** — one click produces all 13 Excel
  reports plus a PDF `Recovery Summary.pdf`.
- Indexed SQLite schema, validated against a synthetic 300,000-row
  dataset (100,000+ bank transactions, 50,000+ invoices/customers/
  suppliers) with all key queries under 250ms.

## Installation

### Running the packaged executable (no Python required)

The release package (`dist/`) contains everything needed to run the tool
without installing Python:

```
VyronFinanceRecoveryTool.exe
README.md
sample_data/
data/
    logs/
    backups/
```

Copy the whole `dist/` folder anywhere and double-click
`VyronFinanceRecoveryTool.exe`. On first launch it creates its SQLite
database and log file inside `data/`, next to the executable — nothing is
written outside that folder.

### Running from source

Requires Python 3.12+.

```
cd finance_recovery_tool
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

On first run the application creates its local SQLite database and all
required tables automatically under `data/`.

### Building the executable yourself

```
pip install pyinstaller
pyinstaller --onefile --windowed --name "VyronFinanceRecoveryTool" --collect-data customtkinter app.py
```

The built executable is written to `dist/`. Copy `README.md` and
`sample_data/` alongside it, and create empty `data/logs/` and
`data/backups/` folders, to match the packaged release layout above.

## Sample Data

`sample_data/` contains small Excel workbooks for each supported import
type (bank statement, customer invoices, customer credit notes, supplier
invoices), each deliberately mixing valid rows with a duplicate reference
number, a missing customer/supplier name, an invalid date, an invalid
amount, and a blank row — so the import validation and duplicate
detection can be exercised immediately after installation. Run
`python sample_data/generate_samples.py` to regenerate them.

## Folder Structure

```
finance_recovery_tool/
    app.py                  Application entry point
    settings.py              App-wide configuration and paths
    requirements.txt
    README.md
    CHANGELOG.md

    database/                 SQLite connection, schema, migrations, indexes
    ui/                        CustomTkinter screens and navigation
    importer/                  Excel import services (bank, invoices, credit notes)
    matching/                  Customer/supplier matching engine and bank classification
    accounting/                Journals, posting, General Ledger, Trial Balance,
                                financial statements, VAT, bank reconciliation, aged balances
    reports/                   Excel export
    recovery/                  Dashboard/Wizard status, final validation, data safety, final output
    models/                    Data model classes
    utils/                     Logging, Excel reading, fuzzy matching helpers
    sample_data/               Sample import workbooks
```

## Known Limitations

- VAT amounts are not captured during import (no VAT/tax column is
  mapped for invoices), so journals auto-generated from imported invoices
  post at the gross amount with no VAT split. VAT posting is fully
  supported by the journal engine — it just needs to be entered via a
  Manual Journal, or invoices need VAT capture added to the importer, to
  produce non-zero VAT Report figures.
- Supplier Credit Note import is a placeholder (not implemented); the
  posting rule and reporting for supplier credit notes exist and are
  tested, but there is no import path for them yet.
- There is no year-end closing journal. The current period's net profit
  is folded into Equity for Balance Sheet purposes rather than closed to
  Retained Income through a formal closing entry.
- Bank Reconciliation compares the posted Bank GL balance against the
  imported statement's own closing balance. Without an Opening Balance
  journal to align the two, the first period after going live will
  correctly show as unreconciled — this is expected, not a defect.
- The financial year start month is fixed at March
  (`accounting/period_manager.py`); changing it requires editing that one
  constant, it is not exposed in the UI.
- Matching relies on fuzzy name matching (RapidFuzz) against bank
  description text; ambiguous or unusual descriptions may need manual
  review rather than auto-matching.
- Single-user, local SQLite only — not designed for concurrent access by
  multiple users.

## Release Notes

**v1.0.0 — Initial Production Release.** The full 8-phase build: project
foundation, import engine, customer and supplier matching, double-entry
journals, General Ledger posting, accounting reports and reconciliation,
and the recovery workflow/dashboard/packaging. See `CHANGELOG.md` for the
complete phase-by-phase history.
