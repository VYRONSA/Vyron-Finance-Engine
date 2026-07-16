"""Read-only General Ledger queries — reconstructed entirely from
gl_transactions. Nothing here writes to the database; the ledger is only
ever built by posting_engine.py.
"""

from database.database import Database


class GeneralLedger:
    def __init__(self, db: Database = None):
        self.db = db or Database()

    def list_accounts(self):
        with self.db.connection() as connection:
            rows = connection.execute(
                "SELECT id, account_code, description, normal_balance FROM chart_of_accounts "
                "WHERE is_active = 1 ORDER BY account_code"
            ).fetchall()
        return [dict(row) for row in rows]

    def get_account(self, account_id: int):
        with self.db.connection() as connection:
            row = connection.execute(
                "SELECT * FROM chart_of_accounts WHERE id = ?", (account_id,)
            ).fetchone()
        return dict(row) if row else None

    def get_account_transactions(self, account_id: int, date_from: str = None, date_to: str = None):
        """All posted GL transactions for one account, oldest first, with a
        running balance signed so it grows in the account's normal
        direction (e.g. a debit-normal account's balance increases with
        debits, decreases with credits).
        """
        query = """
            SELECT gl.*, j.journal_number, j.journal_type
            FROM gl_transactions gl
            JOIN journals j ON j.id = gl.journal_id
            WHERE gl.account_id = ?
        """
        params = [account_id]
        if date_from:
            query += " AND gl.posting_date >= ?"
            params.append(date_from)
        if date_to:
            query += " AND gl.posting_date <= ?"
            params.append(date_to)
        query += " ORDER BY gl.posting_date, gl.id"

        with self.db.connection() as connection:
            rows = [dict(row) for row in connection.execute(query, params).fetchall()]

        account = self.get_account(account_id)
        normal_balance = account["normal_balance"] if account else "Debit"

        balance = 0.0
        for row in rows:
            delta = (row["debit"] or 0) - (row["credit"] or 0)
            if normal_balance == "Credit":
                delta = -delta
            balance += delta
            row["running_balance"] = balance

        return rows
