"""Recovery Dashboard and Recovery Wizard status — computed live from the
current database state. Read-only except for one deliberate side effect:
classification is applied to any freshly-imported bank transactions before
they're counted, the same lazy tagging every matching screen already
triggers — without it, transactions imported but never yet matched would
have classification=NULL and silently not count as "needing matching".
"""

from dataclasses import dataclass, field
from typing import List, Optional

from accounting.balance_validation import BalanceValidation
from accounting.bank_reconciliation import BankReconciliation
from accounting.journal_engine import JournalEngine
from accounting.trial_balance import TrialBalance
from database.database import Database
from matching.bank_classifier import BankClassifier
from recovery.final_output import get_last_full_export


@dataclass
class ChecklistItem:
    label: str
    complete: bool
    detail: str = ""


@dataclass
class RecoveryStatusResult:
    items: List[ChecklistItem] = field(default_factory=list)
    completion_percent: float = 0.0
    warnings: List[str] = field(default_factory=list)
    outstanding_tasks: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)


class RecoveryStatus:
    def __init__(self, db: Database = None):
        self.db = db or Database()

    @staticmethod
    def _count(connection, query, params=()):
        return connection.execute(query, params).fetchone()["c"]

    def compute(self) -> RecoveryStatusResult:
        BankClassifier.classify_unclassified(self.db)

        with self.db.connection() as connection:
            import_types = {
                row["import_type"] for row in connection.execute(
                    "SELECT DISTINCT import_type FROM import_history WHERE status != 'failed'"
                ).fetchall()
            }
            customer_receipts_total = self._count(
                connection, "SELECT COUNT(*) AS c FROM bank_transactions WHERE classification = 'Customer Receipt'"
            )
            customer_receipts_unmatched = self._count(
                connection,
                "SELECT COUNT(*) AS c FROM bank_transactions "
                "WHERE classification = 'Customer Receipt' AND status = 'unmatched'",
            )
            supplier_payments_total = self._count(
                connection, "SELECT COUNT(*) AS c FROM bank_transactions WHERE classification = 'Supplier Payment'"
            )
            supplier_payments_unmatched = self._count(
                connection,
                "SELECT COUNT(*) AS c FROM bank_transactions "
                "WHERE classification = 'Supplier Payment' AND status = 'unmatched'",
            )
            journals_total = self._count(connection, "SELECT COUNT(*) AS c FROM journals")
            journals_approved = self._count(connection, "SELECT COUNT(*) AS c FROM journals WHERE status = 'Approved'")
            journals_posted = self._count(connection, "SELECT COUNT(*) AS c FROM journals WHERE status = 'Posted'")
            journals_rejected = self._count(connection, "SELECT COUNT(*) AS c FROM journals WHERE status = 'Rejected'")
            gl_count = self._count(connection, "SELECT COUNT(*) AS c FROM gl_transactions")
            unknown_bank_count = self._count(
                connection, "SELECT COUNT(*) AS c FROM bank_transactions WHERE classification = 'Unknown'"
            )
            suspense_row = connection.execute(
                """SELECT IFNULL(SUM(gl.debit) - SUM(gl.credit), 0) AS balance FROM gl_transactions gl
                   JOIN chart_of_accounts coa ON coa.id = gl.account_id WHERE coa.account_code = '9999'"""
            ).fetchone()
            suspense_balance = suspense_row["balance"] or 0.0

        pending_journals = JournalEngine(self.db).count_pending_journals()
        trial_balance = TrialBalance(self.db).generate()
        reconciliation = BankReconciliation(self.db).get_summary()
        validation_checks = BalanceValidation(self.db).run()
        vat_check = next((c for c in validation_checks if c["check"] == "VAT Control equals VAT report"), None)

        items = [
            ChecklistItem("Bank Statements Imported", "bank_statement" in import_types),
            ChecklistItem("Customer Invoices Imported", "customer_invoice" in import_types),
            ChecklistItem("Customer Credit Notes Imported", "customer_credit_note" in import_types),
            ChecklistItem("Supplier Invoices Imported", "supplier_invoice" in import_types),
            ChecklistItem(
                "Customer Matching",
                customer_receipts_total > 0 and customer_receipts_unmatched == 0,
                f"{customer_receipts_unmatched} of {customer_receipts_total} customer receipts still unmatched",
            ),
            ChecklistItem(
                "Supplier Matching",
                supplier_payments_total > 0 and supplier_payments_unmatched == 0,
                f"{supplier_payments_unmatched} of {supplier_payments_total} supplier payments still unmatched",
            ),
            ChecklistItem(
                "Journals Generated",
                journals_total > 0 and pending_journals == 0,
                f"{pending_journals} transaction(s) not yet journaled",
            ),
            ChecklistItem(
                "Journals Posted",
                journals_posted > 0 and journals_approved == 0,
                f"{journals_approved} approved journal(s) awaiting posting",
            ),
            ChecklistItem(
                "Trial Balance Balanced",
                gl_count > 0 and trial_balance["is_balanced"],
                "" if trial_balance["is_balanced"] else f"Difference of {trial_balance['difference']:,.2f}",
            ),
            ChecklistItem(
                "VAT Balanced",
                gl_count > 0 and bool(vat_check and vat_check["passed"]),
                "" if not vat_check else vat_check["detail"],
            ),
            ChecklistItem(
                "Bank Reconciled",
                gl_count > 0 and reconciliation["is_reconciled"],
                "" if reconciliation["is_reconciled"] else f"Difference of {reconciliation['difference']:,.2f}",
            ),
            ChecklistItem(
                "Financial Statements Generated",
                gl_count > 0 and trial_balance["is_balanced"],
            ),
        ]

        completion_percent = round(100 * sum(1 for item in items if item.complete) / len(items), 1)

        warnings = []
        if journals_rejected:
            warnings.append(f"{journals_rejected} journal(s) are Rejected and may need to be redone")
        if unknown_bank_count:
            warnings.append(f"{unknown_bank_count} bank transaction(s) could not be classified")
        if abs(suspense_balance) > 0.005:
            warnings.append(f"Suspense account has a non-zero balance ({suspense_balance:,.2f}) — investigate")

        outstanding_tasks = [item.label for item in items if not item.complete]
        errors = [f"{check['check']} — {check['detail']}" for check in validation_checks if not check["passed"]]

        return RecoveryStatusResult(
            items=items, completion_percent=completion_percent,
            warnings=warnings, outstanding_tasks=outstanding_tasks, errors=errors,
        )

    def wizard_steps(self) -> List[ChecklistItem]:
        BankClassifier.classify_unclassified(self.db)

        with self.db.connection() as connection:
            import_count = self._count(
                connection, "SELECT COUNT(*) AS c FROM import_history WHERE status != 'failed'"
            )
            unmatched_mandatory = self._count(
                connection,
                "SELECT COUNT(*) AS c FROM bank_transactions WHERE status = 'unmatched' "
                "AND classification IN ('Customer Receipt', 'Supplier Payment')",
            )
            journals_draft = self._count(connection, "SELECT COUNT(*) AS c FROM journals WHERE status = 'Draft'")
            journals_approved = self._count(connection, "SELECT COUNT(*) AS c FROM journals WHERE status = 'Approved'")

        from matching.customer_matcher import CustomerMatcher
        from matching.supplier_matcher import SupplierMatcher

        review_pending = (
            len(CustomerMatcher(self.db).get_review_queue()) + len(SupplierMatcher(self.db).get_review_queue())
        )
        pending_journals = JournalEngine(self.db).count_pending_journals()
        reconciliation = BankReconciliation(self.db).get_summary()
        last_export = get_last_full_export()

        return [
            ChecklistItem("Import Data", import_count > 0),
            ChecklistItem("Run Matching", unmatched_mandatory == 0, f"{unmatched_mandatory} still unmatched"),
            ChecklistItem("Review Exceptions", review_pending == 0, f"{review_pending} suggestion(s) awaiting review"),
            ChecklistItem("Generate Journals", pending_journals == 0, f"{pending_journals} transaction(s) not yet journaled"),
            ChecklistItem("Approve Journals", journals_draft == 0, f"{journals_draft} journal(s) still in Draft"),
            ChecklistItem("Post Journals", journals_approved == 0, f"{journals_approved} approved journal(s) awaiting posting"),
            ChecklistItem("Bank Reconciliation", reconciliation["is_reconciled"], f"Difference of {reconciliation['difference']:,.2f}" if not reconciliation["is_reconciled"] else ""),
            ChecklistItem("Generate Reports", bool(last_export), f"Last generated: {last_export}" if last_export else "Not yet generated"),
        ]
