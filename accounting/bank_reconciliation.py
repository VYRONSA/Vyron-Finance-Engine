"""Bank Reconciliation — compares the Bank control account's posted GL
balance against the imported bank statement's own closing balance, and
tracks which imported bank_transactions rows have been ticked off
("reconciled") against that statement.
"""

from datetime import date

from database.database import Database

BANK_ACCOUNT_CODE = "1000"
EPSILON = 0.005


class BankReconciliation:
    def __init__(self, db: Database = None):
        self.db = db or Database()

    def get_summary(self) -> dict:
        with self.db.connection() as connection:
            bank_account = connection.execute(
                "SELECT id FROM chart_of_accounts WHERE account_code = ?", (BANK_ACCOUNT_CODE,)
            ).fetchone()

            bank_gl_balance = 0.0
            if bank_account:
                row = connection.execute(
                    "SELECT IFNULL(SUM(debit) - SUM(credit), 0) AS balance FROM gl_transactions WHERE account_id = ?",
                    (bank_account["id"],),
                ).fetchone()
                bank_gl_balance = row["balance"] or 0.0

            latest = connection.execute(
                "SELECT balance FROM bank_transactions WHERE balance IS NOT NULL "
                "ORDER BY transaction_date DESC, id DESC LIMIT 1"
            ).fetchone()
            imported_bank_balance = latest["balance"] if latest and latest["balance"] is not None else 0.0

            outstanding_deposits = connection.execute(
                "SELECT IFNULL(SUM(amount), 0) AS total FROM bank_transactions WHERE amount > 0 AND is_reconciled = 0"
            ).fetchone()["total"] or 0.0
            outstanding_payments = connection.execute(
                "SELECT IFNULL(SUM(amount), 0) AS total FROM bank_transactions WHERE amount < 0 AND is_reconciled = 0"
            ).fetchone()["total"] or 0.0

        difference = bank_gl_balance - imported_bank_balance

        return {
            "bank_gl_balance": bank_gl_balance,
            "imported_bank_balance": imported_bank_balance,
            "outstanding_deposits": outstanding_deposits,
            "outstanding_payments": abs(outstanding_payments),
            "difference": difference,
            "is_reconciled": abs(difference) <= EPSILON,
        }

    def list_transactions(self, reconciled: bool = None):
        query = "SELECT * FROM bank_transactions"
        params = []
        if reconciled is not None:
            query += " WHERE is_reconciled = ?"
            params.append(1 if reconciled else 0)
        query += " ORDER BY transaction_date, id"
        with self.db.connection() as connection:
            return [dict(row) for row in connection.execute(query, params).fetchall()]

    def mark_reconciled(self, bank_transaction_id: int) -> None:
        with self.db.connection() as connection:
            connection.execute(
                "UPDATE bank_transactions SET is_reconciled = 1, reconciled_date = ? WHERE id = ?",
                (date.today().isoformat(), bank_transaction_id),
            )

    def unreconcile(self, bank_transaction_id: int) -> None:
        with self.db.connection() as connection:
            connection.execute(
                "UPDATE bank_transactions SET is_reconciled = 0, reconciled_date = NULL WHERE id = ?",
                (bank_transaction_id,),
            )

    def reconcile_all(self) -> int:
        with self.db.connection() as connection:
            cursor = connection.execute(
                "UPDATE bank_transactions SET is_reconciled = 1, reconciled_date = ? WHERE is_reconciled = 0",
                (date.today().isoformat(),),
            )
            return cursor.rowcount
