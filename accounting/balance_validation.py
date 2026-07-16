"""Cross-checks that must always hold if the books are internally
consistent. Each check is independent and returns pass/fail + detail so
every imbalance can be highlighted individually rather than just one
overall pass/fail flag.
"""

from accounting.financial_statements import FinancialStatements
from accounting.trial_balance import TrialBalance
from accounting.vat_engine import VAT_INPUT_ACCOUNT_CODE, VAT_OUTPUT_ACCOUNT_CODE, VATEngine
from database.database import Database

EPSILON = 0.005


class BalanceValidation:
    def __init__(self, db: Database = None):
        self.db = db or Database()

    def run(self) -> list:
        return [
            self._check_trial_balance(),
            self._check_balance_sheet(),
            self._check_gl_balances(),
            self._check_control_account(
                "Debtors Control equals Customer Ledger", "1100", "customer_invoices", "customer_invoice",
                credit_note_table="customer_credit_notes",
            ),
            self._check_control_account(
                "Creditors Control equals Supplier Ledger", "2000", "supplier_invoices", "supplier_invoice",
                credit_note_table="supplier_credit_notes",
            ),
            self._check_vat_control(),
        ]

    def _check_trial_balance(self) -> dict:
        tb = TrialBalance(self.db).generate()
        return {
            "check": "Trial Balance balances",
            "passed": tb["is_balanced"],
            "detail": f"Total Debits {tb['total_debit']:,.2f} vs Total Credits {tb['total_credit']:,.2f} "
                      f"(difference {tb['difference']:,.2f})",
        }

    def _check_balance_sheet(self) -> dict:
        bs = FinancialStatements(self.db).generate_balance_sheet()
        return {
            "check": "Balance Sheet balances (Assets = Equity + Liabilities)",
            "passed": bs["is_balanced"],
            "detail": f"Assets {bs['total_assets']:,.2f} vs Equity + Liabilities "
                      f"{bs['total_equity_and_liabilities']:,.2f} (difference {bs['balance_difference']:,.2f})",
        }

    def _check_gl_balances(self) -> dict:
        with self.db.connection() as connection:
            row = connection.execute(
                "SELECT IFNULL(SUM(debit), 0) AS total_debit, IFNULL(SUM(credit), 0) AS total_credit FROM gl_transactions"
            ).fetchone()
        difference = row["total_debit"] - row["total_credit"]
        return {
            "check": "GL balances (sum of all debits = sum of all credits)",
            "passed": abs(difference) <= EPSILON,
            "detail": f"Total Debits {row['total_debit']:,.2f} vs Total Credits {row['total_credit']:,.2f} "
                      f"(difference {difference:,.2f})",
        }

    def _account_balance(self, connection, account_code: str) -> float:
        """Account balance signed to its own normal_balance direction, so
        a credit-normal account (e.g. Creditors) returns credit-debit while
        a debit-normal account (e.g. Debtors) returns debit-credit — both
        expressed as the account's natural positive-outstanding figure.
        """
        account = connection.execute(
            "SELECT id, normal_balance FROM chart_of_accounts WHERE account_code = ?", (account_code,)
        ).fetchone()
        if not account:
            return 0.0
        row = connection.execute(
            "SELECT IFNULL(SUM(debit) - SUM(credit), 0) AS balance FROM gl_transactions WHERE account_id = ?",
            (account["id"],),
        ).fetchone()
        balance = row["balance"] or 0.0
        return -balance if account["normal_balance"] == "Credit" else balance

    def _check_control_account(
        self, label: str, control_account_code: str, invoice_table: str, source_type: str,
        credit_note_table: str = None,
    ) -> dict:
        """Subledger total = open invoice balances minus credit notes.
        Credit notes have no allocation/status workflow of their own in this
        tool (see importer/*_creditnote_importer.py) — once journaled, a
        credit note's full amount reduces the control account directly, so
        it must be netted off here too or this check falsely reports a
        mismatch for any customer/supplier who has ever received one.
        """
        with self.db.connection() as connection:
            control_balance = self._account_balance(connection, control_account_code)
            invoice_total = connection.execute(
                f"""SELECT IFNULL(SUM(outstanding), 0) AS total FROM (
                        SELECT inv.amount - IFNULL((
                            SELECT SUM(a.allocated_amount) FROM allocations a
                            WHERE a.source_type = ? AND a.source_id = inv.id
                        ), 0) AS outstanding
                        FROM {invoice_table} inv
                    )""",
                (source_type,),
            ).fetchone()["total"] or 0.0

            credit_note_total = 0.0
            if credit_note_table:
                credit_note_total = connection.execute(
                    f"SELECT IFNULL(SUM(amount), 0) AS total FROM {credit_note_table}"
                ).fetchone()["total"] or 0.0

        ledger_balance = invoice_total - credit_note_total
        difference = control_balance - ledger_balance
        return {
            "check": label,
            "passed": abs(difference) <= EPSILON,
            "detail": f"Control account {control_balance:,.2f} vs subledger total {ledger_balance:,.2f} "
                      f"(difference {difference:,.2f})",
        }

    def _check_vat_control(self) -> dict:
        vat = VATEngine(self.db).generate_vat_report()
        with self.db.connection() as connection:
            output_balance = self._account_balance(connection, VAT_OUTPUT_ACCOUNT_CODE)
            input_balance = self._account_balance(connection, VAT_INPUT_ACCOUNT_CODE)
        output_diff = output_balance - vat["vat_output"]
        input_diff = input_balance - vat["vat_input"]
        passed = abs(output_diff) <= EPSILON and abs(input_diff) <= EPSILON
        return {
            "check": "VAT Control equals VAT report",
            "passed": passed,
            "detail": f"VAT Output control {output_balance:,.2f} vs report {vat['vat_output']:,.2f}; "
                      f"VAT Input control {input_balance:,.2f} vs report {vat['vat_input']:,.2f}",
        }
