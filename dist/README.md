# Vyron Finance Recovery Tool

Standalone Windows desktop utility for internal use only. Reconstructs a
complete financial year from exported accounting data (bank statements,
customer invoices/credit notes, supplier invoices/credit notes), matches
transactions, generates double-entry journals, and produces a General
Ledger, Trial Balance, Income Statement, and Balance Sheet — exported back
to Excel.

This is **not** part of the Vyron Finance SaaS product. It is a single-user,
offline desktop tool with a local SQLite database — no authentication, no
network services, no multi-user functionality.

## Tech Stack

- Python 3.12+
- CustomTkinter (desktop UI)
- Pandas / OpenPyXL (Excel import/export)
- RapidFuzz (fuzzy matching)
- SQLite (local file database)

## Project Status

**Phase 1 of 8 — Project Foundation (complete)**

Project structure, placeholder screens, empty service classes, and the
SQLite schema have been created. No import, matching, or accounting logic
has been implemented yet.

## Setup

```
cd finance_recovery_tool
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

On first run the application creates its local SQLite database and all
required tables automatically under `data/`.

## Folder Structure

```
finance_recovery_tool/
    app.py                  Application entry point
    settings.py             App-wide configuration and paths
    requirements.txt
    README.md

    database/                Local SQLite database setup and schema
    ui/                       CustomTkinter screens and navigation
    importer/                 Excel import services (bank, invoices, credit notes)
    matching/                 Customer/supplier matching and bank classification
    accounting/               Journal, General Ledger, Trial Balance, financial statements
    reports/                  Excel export
    models/                   Data model classes
    utils/                    Logging, Excel reading, fuzzy matching helpers
```

## Roadmap

1. Project foundation *(this phase)*
2. Excel import (bank, customer invoices/credit notes, supplier invoices/credit notes)
3. Customer receipt matching
4. Supplier payment matching
5. Double-entry journal generation
6. General Ledger and Trial Balance
7. Income Statement and Balance Sheet
8. Excel export and polish
