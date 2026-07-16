"""Journal persistence: automatic numbering, validation, status workflow,
and generating journals from already-imported/matched transactions.

This creates journals only — it never writes to gl_transactions and never
touches account balances. Posting to the GL is Phase 6.
"""

from database.database import Database
from accounting import journal_builder, posting_rules
from accounting.journal_builder import JournalDraft
from accounting.validation import validate_journal

DRAFT = "Draft"
APPROVED = "Approved"
POSTED = "Posted"
REJECTED = "Rejected"


class JournalValidationError(Exception):
    def __init__(self, errors):
        self.errors = errors
        super().__init__("; ".join(errors))


class JournalEngine:
    def __init__(self, db: Database = None):
        self.db = db or Database()

    # -- numbering / lookups ------------------------------------------------

    def _next_journal_number(self, connection) -> str:
        row = connection.execute(
            "SELECT journal_number FROM journals WHERE journal_number IS NOT NULL ORDER BY id DESC LIMIT 1"
        ).fetchone()
        last_seq = int(row["journal_number"].replace("JR", "")) if row and row["journal_number"] else 0
        return f"JR{last_seq + 1:06d}"

    def _valid_account_codes(self, connection):
        rows = connection.execute("SELECT account_code FROM chart_of_accounts WHERE is_active = 1").fetchall()
        return {row["account_code"] for row in rows}

    # -- creation -------------------------------------------------------------

    def create_journal(self, draft: JournalDraft) -> int:
        with self.db.connection() as connection:
            valid_codes = self._valid_account_codes(connection)
            lines_for_validation = [
                {"account_code": line.account_code, "debit": line.debit, "credit": line.credit}
                for line in draft.lines
            ]
            errors = validate_journal(draft.journal_date, lines_for_validation, valid_codes)
            if errors:
                raise JournalValidationError(errors)

            journal_number = self._next_journal_number(connection)
            total_debit = sum(line.debit for line in draft.lines)
            total_credit = sum(line.credit for line in draft.lines)

            cursor = connection.execute(
                """INSERT INTO journals
                   (journal_number, journal_type, journal_date, reference, description,
                    source_type, source_id, status, total_debit, total_credit)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (journal_number, draft.journal_type, draft.journal_date, draft.reference,
                 draft.description, draft.source_type, draft.source_id, DRAFT,
                 total_debit, total_credit),
            )
            journal_id = cursor.lastrowid

            for order, line in enumerate(draft.lines, start=1):
                connection.execute(
                    """INSERT INTO journal_lines
                       (journal_id, account_code, debit, credit, description, line_order)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (journal_id, line.account_code, line.debit, line.credit, line.description, order),
                )

            return journal_id

    # -- reads -----------------------------------------------------------------

    def list_journals(self, status: str = None):
        query = "SELECT * FROM journals"
        params = ()
        if status:
            query += " WHERE status = ?"
            params = (status,)
        query += " ORDER BY id"
        with self.db.connection() as connection:
            return [dict(row) for row in connection.execute(query, params).fetchall()]

    def get_journal(self, journal_id: int):
        with self.db.connection() as connection:
            row = connection.execute("SELECT * FROM journals WHERE id = ?", (journal_id,)).fetchone()
        return dict(row) if row else None

    def get_journal_lines(self, journal_id: int):
        with self.db.connection() as connection:
            rows = connection.execute(
                """SELECT jl.*, coa.description AS account_description
                   FROM journal_lines jl
                   LEFT JOIN chart_of_accounts coa ON coa.account_code = jl.account_code
                   WHERE jl.journal_id = ? ORDER BY jl.line_order""",
                (journal_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    # -- status workflow ---------------------------------------------------------

    def approve(self, journal_id: int) -> None:
        self._transition(journal_id, DRAFT, APPROVED)

    def reject(self, journal_id: int) -> None:
        self._transition(journal_id, DRAFT, REJECTED)

    def _transition(self, journal_id: int, expected_status: str, new_status: str) -> None:
        with self.db.connection() as connection:
            row = connection.execute("SELECT status FROM journals WHERE id = ?", (journal_id,)).fetchone()
            if not row:
                raise ValueError(f"Journal {journal_id} not found")
            if row["status"] != expected_status:
                raise ValueError(f"Journal is {row['status']}, expected {expected_status}")
            connection.execute("UPDATE journals SET status = ? WHERE id = ?", (new_status, journal_id))

    def delete(self, journal_id: int) -> None:
        with self.db.connection() as connection:
            row = connection.execute("SELECT status FROM journals WHERE id = ?", (journal_id,)).fetchone()
            if not row:
                raise ValueError(f"Journal {journal_id} not found")
            if row["status"] not in (DRAFT, REJECTED):
                raise ValueError("Only Draft or Rejected journals can be deleted")
            connection.execute("DELETE FROM journal_lines WHERE journal_id = ?", (journal_id,))
            connection.execute("DELETE FROM journals WHERE id = ?", (journal_id,))

    # -- generation from existing transactional data -----------------------------

    def generate_pending_journals(self) -> dict:
        """Create a journal for every transaction that doesn't have one yet.
        Idempotent — safe to call repeatedly as new data is imported/matched.
        """
        counts = {
            posting_rules.SALES_INVOICE: self._generate_from_table(
                "customer_invoices", "customer_invoice", posting_rules.SALES_INVOICE,
                number_field="invoice_number", date_field="invoice_date",
            ),
            posting_rules.CUSTOMER_CREDIT_NOTE: self._generate_from_table(
                "customer_credit_notes", "customer_credit_note", posting_rules.CUSTOMER_CREDIT_NOTE,
                number_field="credit_note_number", date_field="credit_note_date",
            ),
            posting_rules.SUPPLIER_INVOICE: self._generate_from_table(
                "supplier_invoices", "supplier_invoice", posting_rules.SUPPLIER_INVOICE,
                number_field="invoice_number", date_field="invoice_date",
            ),
            posting_rules.SUPPLIER_CREDIT_NOTE: self._generate_from_table(
                "supplier_credit_notes", "supplier_credit_note", posting_rules.SUPPLIER_CREDIT_NOTE,
                number_field="credit_note_number", date_field="credit_note_date",
            ),
            posting_rules.CUSTOMER_RECEIPT: self._generate_from_bank(
                "Customer Receipt", "customer_receipt", posting_rules.CUSTOMER_RECEIPT,
                allocation_source_types=("customer_invoice", "customer_deposit"),
            ),
            posting_rules.SUPPLIER_PAYMENT: self._generate_from_bank(
                "Supplier Payment", "supplier_payment", posting_rules.SUPPLIER_PAYMENT,
                allocation_source_types=("supplier_invoice", "supplier_deposit"),
            ),
            posting_rules.BANK_CHARGES: self._generate_from_bank(
                "Bank Charge", "bank_charge", posting_rules.BANK_CHARGES,
            ),
            posting_rules.INTEREST_RECEIVED: self._generate_from_bank(
                "Interest Received", "interest_received", posting_rules.INTEREST_RECEIVED,
            ),
        }
        return counts

    def count_pending_journals(self) -> int:
        """Read-only count of source records that would get a journal if
        generate_pending_journals() were run now. Never creates anything —
        used by recovery status checks (Dashboard, Wizard).
        """
        table_specs = [
            ("customer_invoices", "customer_invoice", "amount"),
            ("customer_credit_notes", "customer_credit_note", "amount"),
            ("supplier_invoices", "supplier_invoice", "amount"),
            ("supplier_credit_notes", "supplier_credit_note", "amount"),
        ]
        bank_specs = [
            ("Customer Receipt", "customer_receipt", ("customer_invoice", "customer_deposit")),
            ("Supplier Payment", "supplier_payment", ("supplier_invoice", "supplier_deposit")),
            ("Bank Charge", "bank_charge", None),
            ("Interest Received", "interest_received", None),
        ]

        total = 0
        with self.db.connection() as connection:
            for table, source_type, amount_field in table_specs:
                existing_ids = self._already_journaled_ids(connection, source_type)
                rows = connection.execute(f"SELECT id, {amount_field} AS amount FROM {table}").fetchall()
                total += sum(1 for row in rows if row["id"] not in existing_ids and (row["amount"] or 0) > 0)

            for classification, source_type, allocation_source_types in bank_specs:
                existing_ids = self._already_journaled_ids(connection, source_type)
                if allocation_source_types:
                    placeholders = ",".join("?" for _ in allocation_source_types)
                    rows = connection.execute(
                        f"""SELECT DISTINCT bt.id, bt.amount FROM bank_transactions bt
                            LEFT JOIN allocations a ON a.bank_transaction_id = bt.id
                                                     AND a.source_type IN ({placeholders})
                            WHERE bt.classification = ? OR a.id IS NOT NULL""",
                        list(allocation_source_types) + [classification],
                    ).fetchall()
                else:
                    rows = connection.execute(
                        "SELECT id, amount FROM bank_transactions WHERE classification = ?", (classification,)
                    ).fetchall()
                total += sum(1 for row in rows if row["id"] not in existing_ids and abs(row["amount"] or 0) > 0)

        return total

    def _already_journaled_ids(self, connection, source_type) -> set:
        rows = connection.execute(
            "SELECT source_id FROM journals WHERE source_type = ?", (source_type,)
        ).fetchall()
        return {row["source_id"] for row in rows}

    def _generate_from_table(self, table, source_type, journal_type, number_field, date_field):
        with self.db.connection() as connection:
            existing_ids = self._already_journaled_ids(connection, source_type)
            rows = connection.execute(f"SELECT * FROM {table}").fetchall()

        created = 0
        for row in rows:
            if row["id"] in existing_ids:
                continue
            amount = row["amount"] or 0
            if amount <= 0:
                continue
            draft = journal_builder.build(
                journal_type=journal_type,
                journal_date=row[date_field],
                description=f"{journal_type} {row[number_field] or ''}".strip(),
                reference=row[number_field],
                source_type=source_type,
                source_id=row["id"],
                amount=amount,
                vat_amount=0.0,
            )
            self.create_journal(draft)
            created += 1
        return created

    def _generate_from_bank(self, classification, source_type, journal_type, allocation_source_types=None):
        """Bank Charges / Interest Received have no matching concept, so
        classification alone is authoritative for them. Customer Receipt /
        Supplier Payment also match on "has an allocation" — classification
        and actual matchability are deliberately independent judgments (see
        matching/bank_classifier.py), so a transaction the matching engine
        successfully allocated must still be journaled even if its
        classification tag came out as something else (e.g. "Unknown").
        """
        with self.db.connection() as connection:
            existing_ids = self._already_journaled_ids(connection, source_type)
            if allocation_source_types:
                placeholders = ",".join("?" for _ in allocation_source_types)
                rows = connection.execute(
                    f"""SELECT DISTINCT bt.* FROM bank_transactions bt
                        LEFT JOIN allocations a ON a.bank_transaction_id = bt.id
                                                 AND a.source_type IN ({placeholders})
                        WHERE bt.classification = ? OR a.id IS NOT NULL""",
                    list(allocation_source_types) + [classification],
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM bank_transactions WHERE classification = ?", (classification,)
                ).fetchall()

        created = 0
        for row in rows:
            if row["id"] in existing_ids:
                continue
            amount = abs(row["amount"] or 0)
            if amount <= 0:
                continue
            draft = journal_builder.build(
                journal_type=journal_type,
                journal_date=row["transaction_date"],
                description=row["description"] or journal_type,
                reference=None,
                source_type=source_type,
                source_id=row["id"],
                amount=amount,
            )
            self.create_journal(draft)
            created += 1
        return created
