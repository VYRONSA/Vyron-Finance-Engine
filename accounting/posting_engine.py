"""Posts Approved journals into gl_transactions.

This is the ONLY place that ever writes to gl_transactions. The GL is
always fully reconstructable by replaying journal_lines through here —
nothing here updates account balances directly, and posted journals are
never deleted (see journal_engine.delete, which already refuses to delete
anything but Draft/Rejected journals).
"""

import getpass
from datetime import date, datetime

from accounting import journal_builder, period_manager, posting_rules
from accounting.journal_engine import APPROVED, JournalEngine, POSTED
from database.database import Database


class PostingError(Exception):
    pass


class PostingEngine:
    def __init__(self, db: Database = None):
        self.db = db or Database()

    # -- batch numbering -----------------------------------------------------

    def _next_batch_number(self, connection) -> str:
        row = connection.execute(
            "SELECT batch_number FROM posting_batches ORDER BY id DESC LIMIT 1"
        ).fetchone()
        last_seq = int(row["batch_number"].replace("PB", "")) if row and row["batch_number"] else 0
        return f"PB{last_seq + 1:06d}"

    # -- posting a single journal ------------------------------------------------

    def post_journal(self, connection, journal: dict, posted_by: str, posted_datetime: str) -> int:
        """Post one Approved journal's lines into gl_transactions and flip
        its status to Posted. Caller supplies the connection so multiple
        journals can be posted atomically within one batch/transaction.
        """
        if journal["status"] != APPROVED:
            raise PostingError(
                f"Journal {journal['journal_number']} is {journal['status']}; "
                f"only Approved journals can be posted"
            )

        lines = connection.execute(
            "SELECT * FROM journal_lines WHERE journal_id = ? ORDER BY line_order", (journal["id"],)
        ).fetchall()

        financial_year = period_manager.get_financial_year(journal["journal_date"])
        financial_period = period_manager.get_period_label(journal["journal_date"])

        transaction_count = 0
        for line in lines:
            account = connection.execute(
                "SELECT id FROM chart_of_accounts WHERE account_code = ?", (line["account_code"],)
            ).fetchone()
            if not account:
                raise PostingError(f"Account {line['account_code']} not found in chart of accounts")

            connection.execute(
                """INSERT INTO gl_transactions
                   (journal_id, journal_line_id, account_id, posting_date, reference, description,
                    debit, credit, financial_year, financial_period, posted_datetime, posted_by)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (journal["id"], line["id"], account["id"], journal["journal_date"], journal["reference"],
                 line["description"] or journal["description"], line["debit"], line["credit"],
                 financial_year, financial_period, posted_datetime, posted_by),
            )
            transaction_count += 1

        connection.execute("UPDATE journals SET status = ? WHERE id = ?", (POSTED, journal["id"]))
        return transaction_count

    # -- posting a batch of every currently-Approved journal ----------------------

    def post_approved_journals(self) -> dict:
        """Post every Approved journal as one posting batch. Already-Posted
        (and Draft/Rejected) journals are never touched — this only ever
        selects status='Approved', so re-running is always safe.
        """
        posted_by = getpass.getuser()
        posted_datetime = datetime.now().isoformat(timespec="seconds")
        posting_date = date.today().isoformat()

        with self.db.connection() as connection:
            approved = [dict(row) for row in connection.execute(
                "SELECT * FROM journals WHERE status = ?", (APPROVED,)
            ).fetchall()]

            if not approved:
                return {"batch_number": None, "journal_count": 0, "transaction_count": 0}

            batch_number = self._next_batch_number(connection)
            transaction_count = 0
            posted_journal_ids = []

            for journal in approved:
                transaction_count += self.post_journal(connection, journal, posted_by, posted_datetime)
                posted_journal_ids.append(journal["id"])

            connection.execute(
                """INSERT INTO posting_batches (batch_number, posting_date, journal_count, transaction_count)
                   VALUES (?, ?, ?, ?)""",
                (batch_number, posting_date, len(posted_journal_ids), transaction_count),
            )
            batch_id = connection.execute(
                "SELECT id FROM posting_batches WHERE batch_number = ?", (batch_number,)
            ).fetchone()["id"]

            for journal_id in posted_journal_ids:
                connection.execute(
                    "UPDATE journals SET posting_batch_id = ? WHERE id = ?", (batch_id, journal_id)
                )

        return {
            "batch_number": batch_number,
            "journal_count": len(posted_journal_ids),
            "transaction_count": transaction_count,
        }

    # -- reversal ---------------------------------------------------------------

    def reverse_journal(self, journal_id: int) -> int:
        """Create a reversing journal (every line's debit/credit swapped)
        for a Posted journal, then immediately post it. The original
        journal is never modified or deleted — this only adds new rows.
        """
        with self.db.connection() as connection:
            journal = connection.execute("SELECT * FROM journals WHERE id = ?", (journal_id,)).fetchone()
            if not journal:
                raise PostingError(f"Journal {journal_id} not found")
            journal = dict(journal)
            if journal["status"] != POSTED:
                raise PostingError(
                    f"Only Posted journals can be reversed (this one is {journal['status']})"
                )

            already_reversed = connection.execute(
                "SELECT id FROM journals WHERE source_type = 'journal_reversal' AND source_id = ?",
                (journal_id,),
            ).fetchone()
            if already_reversed:
                raise PostingError(f"Journal {journal['journal_number']} has already been reversed")

            lines = [dict(row) for row in connection.execute(
                "SELECT * FROM journal_lines WHERE journal_id = ? ORDER BY line_order", (journal_id,)
            ).fetchall()]

        reversal_lines = [
            {"account_code": line["account_code"], "debit": line["credit"], "credit": line["debit"],
             "description": line["description"]}
            for line in lines
        ]

        draft = journal_builder.build(
            journal_type=posting_rules.JOURNAL_REVERSAL,
            journal_date=date.today().isoformat(),
            description=f"Reversal of {journal['journal_number']}",
            reference=journal["journal_number"],
            source_type="journal_reversal",
            source_id=journal_id,
            lines=reversal_lines,
        )

        journal_engine = JournalEngine(self.db)
        reversal_journal_id = journal_engine.create_journal(draft)
        journal_engine.approve(reversal_journal_id)

        posted_by = getpass.getuser()
        posted_datetime = datetime.now().isoformat(timespec="seconds")

        with self.db.connection() as connection:
            reversal_journal = dict(connection.execute(
                "SELECT * FROM journals WHERE id = ?", (reversal_journal_id,)
            ).fetchone())
            transaction_count = self.post_journal(connection, reversal_journal, posted_by, posted_datetime)

            batch_number = self._next_batch_number(connection)
            connection.execute(
                """INSERT INTO posting_batches (batch_number, posting_date, journal_count, transaction_count)
                   VALUES (?, ?, ?, ?)""",
                (batch_number, date.today().isoformat(), 1, transaction_count),
            )
            batch_id = connection.execute(
                "SELECT id FROM posting_batches WHERE batch_number = ?", (batch_number,)
            ).fetchone()["id"]
            connection.execute(
                "UPDATE journals SET posting_batch_id = ? WHERE id = ?", (batch_id, reversal_journal_id)
            )

        return reversal_journal_id
