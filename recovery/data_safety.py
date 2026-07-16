"""Backup / Restore / Export / Clear / Reset — the destructive-action
toolbox. Every function here performs exactly the operation it's named
for and nothing else; the UI is responsible for asking the user to
confirm before calling any of these (see ui/settings_screen.py).
"""

import shutil
from datetime import datetime
from pathlib import Path

import settings
from database.database import Database

BACKUP_DIR = settings.DATA_DIR / "backups"

# Deletion order matters — children before the tables they reference, so
# foreign key constraints never block a clear/reset.
TRANSACTIONAL_TABLES = [
    "gl_transactions", "posting_batches", "journal_lines", "journals",
    "allocations", "import_history", "bank_transactions",
    "customer_invoices", "customer_credit_notes",
    "supplier_invoices", "supplier_credit_notes", "customers", "suppliers",
]


def backup_database() -> Path:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    # Microsecond precision: restore_database() takes a safety backup of
    # the current state immediately before overwriting it, which can land
    # within the same second as a backup taken moments earlier — a
    # second-granularity name would silently overwrite that first backup.
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_path = BACKUP_DIR / f"vyron_finance_recovery_{timestamp}.db"
    shutil.copy2(settings.DATABASE_PATH, backup_path)
    return backup_path


def list_backups() -> list:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    return sorted(BACKUP_DIR.glob("*.db"), key=lambda path: path.stat().st_mtime, reverse=True)


def restore_database(backup_path) -> None:
    backup_path = Path(backup_path)
    if not backup_path.exists():
        raise FileNotFoundError(f"Backup file not found: {backup_path}")
    # Safety-net copy of the current database before it gets overwritten.
    backup_database()
    shutil.copy2(backup_path, settings.DATABASE_PATH)


def export_database(destination) -> Path:
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(settings.DATABASE_PATH, destination)
    return destination


def clear_imported_data(db: Database = None) -> None:
    """Wipes all imported/transactional data but keeps the chart of accounts."""
    db = db or Database()
    with db.connection() as connection:
        for table in TRANSACTIONAL_TABLES:
            connection.execute(f"DELETE FROM {table}")


def reset_recovery_project(db: Database = None) -> None:
    """Wipes everything, including the chart of accounts, then
    re-initializes a fresh default chart — a full reset to a clean
    starting state, as if the project had never been opened.
    """
    db = db or Database()
    clear_imported_data(db)
    with db.connection() as connection:
        connection.execute("DELETE FROM chart_of_accounts")
    db.initialize_database()
