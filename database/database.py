"""SQLite connection management for the Vyron Finance Recovery Tool."""

import sqlite3
from contextlib import contextmanager

import settings
from database.schema import COLUMN_MIGRATIONS, DEFAULT_CHART_OF_ACCOUNTS, INDEX_STATEMENTS, SCHEMA_STATEMENTS


class Database:
    def __init__(self, db_path=None):
        self.db_path = str(db_path or settings.DATABASE_PATH)

    def get_connection(self):
        connection = sqlite3.connect(self.db_path)
        connection.execute("PRAGMA foreign_keys = ON;")
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def connection(self):
        connection = self.get_connection()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize_database(self):
        with self.connection() as connection:
            for statement in SCHEMA_STATEMENTS:
                connection.execute(statement)
            self._apply_column_migrations(connection)
            # Indexes run after migrations since several target columns
            # (e.g. gl_transactions.account_id) only exist on older
            # databases once the migration above has added them.
            for statement in INDEX_STATEMENTS:
                connection.execute(statement)
            self._seed_chart_of_accounts(connection)

    def _apply_column_migrations(self, connection):
        for table, columns in COLUMN_MIGRATIONS.items():
            existing = {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}
            for column_name, column_type in columns:
                if column_name not in existing:
                    connection.execute(f"ALTER TABLE {table} ADD COLUMN {column_name} {column_type}")

    def _seed_chart_of_accounts(self, connection):
        for account in DEFAULT_CHART_OF_ACCOUNTS:
            connection.execute(
                """INSERT OR IGNORE INTO chart_of_accounts
                   (account_code, description, account_type, category, normal_balance, is_control_account)
                   VALUES (:account_code, :description, :account_type, :category, :normal_balance, :is_control_account)""",
                account,
            )
