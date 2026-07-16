"""One-click Final Validation — the complete pre-handover check. Combines
every accounting balance check from Phase 7 (accounting/balance_validation.py)
with the workflow-completeness checks specific to closing out a recovery
project (nothing left unmatched, unapproved-and-posted, or unbalanced).
"""

from accounting.balance_validation import BalanceValidation
from accounting.bank_reconciliation import BankReconciliation
from database.database import Database

EPSILON = 0.005


class FinalValidation:
    def __init__(self, db: Database = None):
        self.db = db or Database()

    def run(self) -> dict:
        checks = [
            self._check_unmatched_mandatory(),
            self._check_unposted_approved(),
            self._check_unbalanced_journals(),
        ]
        checks.extend(BalanceValidation(self.db).run())
        checks.append(self._check_bank_reconciles())

        return {"checks": checks, "passed": all(check["passed"] for check in checks)}

    def _check_unmatched_mandatory(self) -> dict:
        with self.db.connection() as connection:
            count = connection.execute(
                "SELECT COUNT(*) AS c FROM bank_transactions "
                "WHERE status = 'unmatched' AND classification IN ('Customer Receipt', 'Supplier Payment')"
            ).fetchone()["c"]
        return {
            "check": "No unmatched mandatory transactions",
            "passed": count == 0,
            "detail": f"{count} customer receipt/supplier payment transaction(s) still unmatched" if count
                      else "All customer receipts and supplier payments are matched",
        }

    def _check_unposted_approved(self) -> dict:
        with self.db.connection() as connection:
            count = connection.execute("SELECT COUNT(*) AS c FROM journals WHERE status = 'Approved'").fetchone()["c"]
        return {
            "check": "No unposted approved journals",
            "passed": count == 0,
            "detail": f"{count} approved journal(s) still awaiting posting" if count
                      else "No approved journals are waiting to be posted",
        }

    def _check_unbalanced_journals(self) -> dict:
        with self.db.connection() as connection:
            rows = connection.execute(
                """SELECT j.journal_number, IFNULL(SUM(jl.debit), 0) AS total_debit,
                          IFNULL(SUM(jl.credit), 0) AS total_credit
                   FROM journals j JOIN journal_lines jl ON jl.journal_id = j.id
                   GROUP BY j.id
                   HAVING ABS(total_debit - total_credit) > ?""",
                (EPSILON,),
            ).fetchall()
        unbalanced = [row["journal_number"] for row in rows]
        return {
            "check": "No unbalanced journals",
            "passed": len(unbalanced) == 0,
            "detail": f"Unbalanced journal(s): {', '.join(unbalanced)}" if unbalanced else "Every journal is balanced",
        }

    def _check_bank_reconciles(self) -> dict:
        summary = BankReconciliation(self.db).get_summary()
        return {
            "check": "Bank reconciles",
            "passed": summary["is_reconciled"],
            "detail": (
                f"Difference of {summary['difference']:,.2f} between the Bank GL balance and the imported statement balance"
                if not summary["is_reconciled"] else
                "Bank GL balance matches the imported statement balance"
            ),
        }
