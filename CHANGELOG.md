# Changelog

All notable changes to the Vyron Finance Recovery Tool are documented here.

## [v1.0.0] — Initial Production Release

The complete 8-phase build, from project scaffolding to a packaged,
production-ready recovery tool.

### Phase 1 — Project Foundation
Modular project structure, SQLite schema and connection layer, base
CustomTkinter application window and left-hand navigation, empty service
classes for every planned module.

### Phase 2 — Import Engine
Generic Excel import framework (`importer/base_importer.py`,
`excel_importer.py`, `column_mapper.py`) with alias-based header mapping,
duplicate detection, transactional rollback on failure, and a persisted
`import_history`. Concrete importers for bank statements, customer
invoices, customer credit notes, and supplier invoices, each wired to a
tile-based Imports screen (choose file → choose worksheet → preview →
import → results). Supplier credit note import intentionally left as a
placeholder.

### Phase 3 — Customer Receipt Matching Engine
A generic, profile-driven matching engine (`matching/matching_engine.py`,
`allocation_engine.py`, `rules.py`, `confidence_engine.py`) implementing
an 8-level rule cascade: exact invoice number, customer name + exact
amount, amount tolerance, amount + date similarity, multi-invoice FIFO
allocation, partial payment, advance payment, and unknown. Levels 1–3
auto-commit; the rest surface in a two-pane Manual Review screen (Accept,
Reject, Search Customer, Manual Allocation, Split Receipt). Allocations
are fully audited (confidence, rule used, manual override flag).
Customer Allocation Report.xlsx export.

### Phase 4 — Supplier Payment Matching Engine
Supplier matching reuses the exact same generic engine from Phase 3 via
a `PartyMatcher` base class — `supplier_matcher.py` is a ~20-line profile
binding with no duplicated rule logic. Bank transaction classification
expanded from a simple direction check to 10 categories (Customer
Receipt, Supplier Payment, Bank Charge, Interest Received, Transfer,
Cash Withdrawal, Cash Deposit, Salary, Loan, Unknown), stored on every
transaction. Matching screen gained a Customer/Supplier toggle; Dashboard
became a real match-status summary. Supplier Allocation Report.xlsx
export.

### Phase 5 — Double-Entry Journal Engine
Posting-rule templates for all 8 fixed transaction types plus Opening
Balance and Manual Journal (unlimited lines). Full validation (must
balance, valid accounts, valid dates, positive amounts). Automatic
`JR000001`-style numbering, a Draft/Approved/Rejected/Posted status
model, and `generate_pending_journals()` to auto-create journals from
already-imported and matched data — idempotent, never touches the
General Ledger. Chart of accounts expanded (code, description, type,
category, normal balance, control account flag, active flag) and seeded
with a 12-account default chart. Journal Review screen with a Manual
Journal entry dialog. Journal Listing.xlsx and Journal Detail.xlsx
exports.

### Phase 6 — General Ledger & Trial Balance
`gl_transactions` expanded to a fully audited posting record (journal
line, account, posting date, reference, financial year/period,
posted_datetime, posted_by). A posting engine that only posts Approved
journals, batches every posting run (`posting_batches`), and supports
reversal (a new reversing journal with every line swapped, posted
immediately, original never deleted or modified). General Ledger screen
with account/date-range filters and a running balance. Trial Balance
generated entirely from GL transactions. General Ledger.xlsx and Trial
Balance.xlsx exports.

### Phase 7 — Accounting Reporting & Reconciliation
Income Statement and Balance Sheet computed strictly from GL account
balances (current period earnings folded into Equity, since there is no
closing journal). VAT Report with date/financial-year/financial-period
filters. Bank Reconciliation (GL balance vs. imported statement balance,
mark/unreconcile/reconcile-all). Aged Debtors and Aged Creditors (Current
/ 30 / 60 / 90 / 120+ buckets) built from the customer/supplier subledger,
since per-invoice aging detail doesn't exist at the GL control-account
level. Balance Validation — 6 independent cross-checks (Trial Balance,
Balance Sheet, GL balances, Debtors control vs. ledger, Creditors control
vs. ledger, VAT control vs. report). Reports screen rebuilt around report
categories (Financial Statements, VAT, Bank Reconciliation, Customers,
Supplier, Validation). Five new Excel exports.

### Phase 8 — Recovery Workflow & Final Polish
Recovery Dashboard (12 progress checkpoints, completion %, warnings,
outstanding tasks, errors) and an 8-step Recovery Wizard that unlocks
each step only once the previous one is complete. Diagnostics, Data
Safety (Backup / Restore / Export / Clear Imported Data / Reset Recovery
Project, each confirmed), one-click Final Validation (9 checks), and
one-click "Generate Complete Financial Year" (13 Excel reports plus a
PDF Recovery Summary via ReportLab). 18 indexes added across every
hot-path lookup column, validated against a synthetic 300,000-row
dataset. Packaged as a standalone Windows executable via PyInstaller,
with a fix to anchor application data next to the executable rather than
PyInstaller's temporary extraction directory.

Three defects found and fixed by the Phase 8 end-to-end test against
real sample data:
- Dashboard/Wizard readiness checks read `classification`, which is only
  populated lazily by the matching engine — freshly-imported transactions
  were invisible to the checks until classification was proactively
  triggered.
- `restore_database()`'s safety-backup used second-granularity
  timestamps, which could collide with (and silently overwrite) a backup
  taken moments earlier.
- Journal generation for Customer Receipt / Supplier Payment selected
  transactions purely by classification tag, missing any transaction
  that was successfully matched but classified differently — corrupting
  the Debtors/Creditors control-account checks. Fixed to select on either
  signal.
