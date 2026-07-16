"""SQLite schema definitions for the Vyron Finance Recovery Tool.

Each entry is a CREATE TABLE statement, applied idempotently on startup.
No business logic lives here — structure only.
"""

SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS customers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        account_code TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS suppliers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        account_code TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS customer_invoices (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_id INTEGER REFERENCES customers(id),
        invoice_number TEXT,
        invoice_date TEXT,
        due_date TEXT,
        amount REAL,
        status TEXT DEFAULT 'unmatched',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS customer_credit_notes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_id INTEGER REFERENCES customers(id),
        credit_note_number TEXT,
        credit_note_date TEXT,
        amount REAL,
        status TEXT DEFAULT 'unmatched',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS supplier_invoices (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        supplier_id INTEGER REFERENCES suppliers(id),
        invoice_number TEXT,
        invoice_date TEXT,
        due_date TEXT,
        amount REAL,
        status TEXT DEFAULT 'unmatched',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS supplier_credit_notes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        supplier_id INTEGER REFERENCES suppliers(id),
        credit_note_number TEXT,
        credit_note_date TEXT,
        amount REAL,
        status TEXT DEFAULT 'unmatched',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS bank_transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        transaction_date TEXT,
        description TEXT,
        amount REAL,
        transaction_type TEXT,
        balance REAL,
        reference TEXT,
        bank_account TEXT,
        status TEXT DEFAULT 'unmatched',
        classification TEXT,
        is_reconciled INTEGER DEFAULT 0,
        reconciled_date TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS allocations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bank_transaction_id INTEGER REFERENCES bank_transactions(id),
        source_type TEXT,
        source_id INTEGER,
        allocated_amount REAL,
        allocation_date TEXT,
        match_confidence REAL,
        rule_used TEXT,
        manual_override INTEGER DEFAULT 0,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS posting_batches (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        batch_number TEXT UNIQUE,
        posting_date TEXT,
        journal_count INTEGER DEFAULT 0,
        transaction_count INTEGER DEFAULT 0,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS journals (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        journal_number TEXT UNIQUE,
        journal_type TEXT,
        journal_date TEXT,
        reference TEXT,
        description TEXT,
        source_type TEXT,
        source_id INTEGER,
        status TEXT DEFAULT 'Draft',
        total_debit REAL DEFAULT 0,
        total_credit REAL DEFAULT 0,
        posting_batch_id INTEGER REFERENCES posting_batches(id),
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS journal_lines (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        journal_id INTEGER REFERENCES journals(id),
        account_code TEXT,
        debit REAL DEFAULT 0,
        credit REAL DEFAULT 0,
        description TEXT,
        line_order INTEGER,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS gl_transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        journal_id INTEGER REFERENCES journals(id),
        journal_line_id INTEGER REFERENCES journal_lines(id),
        account_id INTEGER REFERENCES chart_of_accounts(id),
        posting_date TEXT,
        reference TEXT,
        description TEXT,
        debit REAL DEFAULT 0,
        credit REAL DEFAULT 0,
        financial_year TEXT,
        financial_period TEXT,
        posted_datetime TEXT,
        posted_by TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS chart_of_accounts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_code TEXT UNIQUE,
        description TEXT,
        account_type TEXT,
        category TEXT,
        normal_balance TEXT,
        is_control_account INTEGER DEFAULT 0,
        is_active INTEGER DEFAULT 1,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS import_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        import_type TEXT,
        filename TEXT,
        worksheet TEXT,
        import_date TEXT,
        records_imported INTEGER DEFAULT 0,
        records_skipped INTEGER DEFAULT 0,
        duplicate_count INTEGER DEFAULT 0,
        status TEXT,
        duration_seconds REAL
    );
    """,
]

# Applied after SCHEMA_STATEMENTS. Keeps lookups fast (matching, reporting,
# aging) as data grows toward the target scale — 100,000+ bank
# transactions, 50,000+ invoices/customers/suppliers.
INDEX_STATEMENTS = [
    "CREATE INDEX IF NOT EXISTS idx_bank_transactions_status ON bank_transactions(status);",
    "CREATE INDEX IF NOT EXISTS idx_bank_transactions_classification ON bank_transactions(classification);",
    "CREATE INDEX IF NOT EXISTS idx_bank_transactions_dedupe_key "
    "ON bank_transactions(transaction_date, amount, bank_account, reference);",
    "CREATE INDEX IF NOT EXISTS idx_customer_invoices_customer_id ON customer_invoices(customer_id);",
    "CREATE INDEX IF NOT EXISTS idx_customer_invoices_status ON customer_invoices(status);",
    "CREATE INDEX IF NOT EXISTS idx_customer_credit_notes_customer_id ON customer_credit_notes(customer_id);",
    "CREATE INDEX IF NOT EXISTS idx_supplier_invoices_supplier_id ON supplier_invoices(supplier_id);",
    "CREATE INDEX IF NOT EXISTS idx_supplier_invoices_status ON supplier_invoices(status);",
    "CREATE INDEX IF NOT EXISTS idx_supplier_credit_notes_supplier_id ON supplier_credit_notes(supplier_id);",
    "CREATE INDEX IF NOT EXISTS idx_allocations_bank_transaction_id ON allocations(bank_transaction_id);",
    "CREATE INDEX IF NOT EXISTS idx_allocations_source ON allocations(source_type, source_id);",
    "CREATE INDEX IF NOT EXISTS idx_journals_status ON journals(status);",
    "CREATE INDEX IF NOT EXISTS idx_journals_source ON journals(source_type, source_id);",
    "CREATE INDEX IF NOT EXISTS idx_journal_lines_journal_id ON journal_lines(journal_id);",
    "CREATE INDEX IF NOT EXISTS idx_gl_transactions_account_id ON gl_transactions(account_id);",
    "CREATE INDEX IF NOT EXISTS idx_gl_transactions_journal_id ON gl_transactions(journal_id);",
    "CREATE INDEX IF NOT EXISTS idx_gl_transactions_journal_line_id ON gl_transactions(journal_line_id);",
    "CREATE INDEX IF NOT EXISTS idx_gl_transactions_posting_date ON gl_transactions(posting_date);",
    "CREATE INDEX IF NOT EXISTS idx_customers_name ON customers(name);",
    "CREATE INDEX IF NOT EXISTS idx_suppliers_name ON suppliers(name);",
]

# Columns added to existing tables after their initial release. Applied via
# ALTER TABLE for databases created before the column existed; CREATE TABLE
# IF NOT EXISTS above already includes them for fresh installs.
COLUMN_MIGRATIONS = {
    "allocations": [
        ("allocation_date", "TEXT"),
        ("rule_used", "TEXT"),
        ("manual_override", "INTEGER DEFAULT 0"),
    ],
    "bank_transactions": [
        ("classification", "TEXT"),
        ("is_reconciled", "INTEGER DEFAULT 0"),
        ("reconciled_date", "TEXT"),
        ("reference", "TEXT"),
        ("bank_account", "TEXT"),
    ],
    "import_history": [
        ("duplicate_count", "INTEGER DEFAULT 0"),
    ],
    "journals": [
        ("journal_number", "TEXT"),
        ("journal_type", "TEXT"),
        ("status", "TEXT DEFAULT 'Draft'"),
        ("total_debit", "REAL DEFAULT 0"),
        ("total_credit", "REAL DEFAULT 0"),
        ("posting_batch_id", "INTEGER"),
    ],
    "chart_of_accounts": [
        ("description", "TEXT"),
        ("category", "TEXT"),
        ("normal_balance", "TEXT"),
        ("is_control_account", "INTEGER DEFAULT 0"),
        ("is_active", "INTEGER DEFAULT 1"),
    ],
    "gl_transactions": [
        ("journal_line_id", "INTEGER"),
        ("account_id", "INTEGER"),
        ("posting_date", "TEXT"),
        ("reference", "TEXT"),
        ("financial_year", "TEXT"),
        ("financial_period", "TEXT"),
        ("posted_datetime", "TEXT"),
        ("posted_by", "TEXT"),
    ],
}

# Seeded once (idempotent, keyed on account_code) whenever the database is
# initialized. "Allow future expansion" — more accounts can simply be
# inserted into chart_of_accounts later; nothing here assumes this is the
# complete chart.
DEFAULT_CHART_OF_ACCOUNTS = [
    {"account_code": "1000", "description": "Bank", "account_type": "Asset",
     "category": "Current Asset", "normal_balance": "Debit", "is_control_account": 0},
    {"account_code": "1100", "description": "Debtors", "account_type": "Asset",
     "category": "Current Asset", "normal_balance": "Debit", "is_control_account": 1},
    {"account_code": "2000", "description": "Creditors", "account_type": "Liability",
     "category": "Current Liability", "normal_balance": "Credit", "is_control_account": 1},
    {"account_code": "2100", "description": "VAT Input", "account_type": "Asset",
     "category": "Current Asset", "normal_balance": "Debit", "is_control_account": 0},
    {"account_code": "2200", "description": "VAT Output", "account_type": "Liability",
     "category": "Current Liability", "normal_balance": "Credit", "is_control_account": 0},
    {"account_code": "3000", "description": "Retained Income", "account_type": "Equity",
     "category": "Equity", "normal_balance": "Credit", "is_control_account": 0},
    {"account_code": "4000", "description": "Sales", "account_type": "Income",
     "category": "Operating Income", "normal_balance": "Credit", "is_control_account": 0},
    {"account_code": "4100", "description": "Sales Returns", "account_type": "Income",
     "category": "Operating Income", "normal_balance": "Debit", "is_control_account": 0},
    {"account_code": "5000", "description": "Purchases", "account_type": "Expense",
     "category": "Cost of Sales", "normal_balance": "Debit", "is_control_account": 0},
    {"account_code": "6100", "description": "Bank Charges", "account_type": "Expense",
     "category": "Operating Expense", "normal_balance": "Debit", "is_control_account": 0},
    {"account_code": "6200", "description": "Interest Received", "account_type": "Income",
     "category": "Other Income", "normal_balance": "Credit", "is_control_account": 0},
    {"account_code": "9999", "description": "Suspense", "account_type": "Equity",
     "category": "Suspense", "normal_balance": "Debit", "is_control_account": 0},
]
