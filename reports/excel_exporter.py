"""Excel export service."""

from pathlib import Path

from openpyxl import Workbook

import settings
from accounting.aged_balances import BUCKET_LABELS, BUCKET_KEYS, AgedBalances
from accounting.balance_validation import BalanceValidation
from accounting.bank_reconciliation import BankReconciliation
from accounting.financial_statements import FinancialStatements
from accounting.trial_balance import TrialBalance
from accounting.vat_engine import VATEngine
from database.database import Database
from matching.customer_matcher import CUSTOMER_PROFILE
from matching.matching_engine import MatchingProfile
from matching.supplier_matcher import SUPPLIER_PROFILE


class ExcelExporter:
    def __init__(self, db: Database = None):
        self.db = db or Database()

    def export_all(self):
        raise NotImplementedError

    def export_customer_allocation_report(self, output_path=None) -> Path:
        return self.export_allocation_report(
            CUSTOMER_PROFILE, output_path=output_path, report_name="Customer Allocation Report.xlsx",
            party_label="Customer",
        )

    def export_supplier_allocation_report(self, output_path=None) -> Path:
        return self.export_allocation_report(
            SUPPLIER_PROFILE, output_path=output_path, report_name="Supplier Allocation Report.xlsx",
            party_label="Supplier",
        )

    def export_allocation_report(
        self, profile: MatchingProfile, output_path=None,
        report_name: str = "Allocation Report.xlsx", party_label: str = "Party",
    ) -> Path:
        output_path = Path(output_path) if output_path else settings.DATA_DIR / report_name
        headers = [
            "Receipt Date", "Receipt Description", "Receipt Amount", party_label,
            "Invoice Number", "Invoice Amount", "Outstanding Balance",
            "Allocated Amount", "Confidence", "Rule", "Manual Override",
        ]

        invoice_query = f"""
            SELECT bt.transaction_date AS receipt_date, bt.description AS receipt_description,
                   bt.amount AS receipt_amount, p.name AS party, inv.{profile.number_field} AS invoice_number,
                   inv.amount AS invoice_amount,
                   inv.amount - IFNULL((
                       SELECT SUM(a2.allocated_amount) FROM allocations a2
                       WHERE a2.source_type = ? AND a2.source_id = inv.id
                   ), 0) AS outstanding_balance,
                   a.allocated_amount, a.match_confidence, a.rule_used, a.manual_override
            FROM allocations a
            JOIN bank_transactions bt ON bt.id = a.bank_transaction_id
            JOIN {profile.invoice_table} inv ON inv.id = a.source_id
            JOIN {profile.party_table} p ON p.id = inv.{profile.party_fk}
            WHERE a.source_type = ?
            ORDER BY bt.transaction_date
        """

        deposit_query = f"""
            SELECT bt.transaction_date AS receipt_date, bt.description AS receipt_description,
                   bt.amount AS receipt_amount, p.name AS party, 'ADVANCE PAYMENT' AS invoice_number,
                   NULL AS invoice_amount, NULL AS outstanding_balance,
                   a.allocated_amount, a.match_confidence, a.rule_used, a.manual_override
            FROM allocations a
            JOIN bank_transactions bt ON bt.id = a.bank_transaction_id
            JOIN {profile.party_table} p ON p.id = a.source_id
            WHERE a.source_type = ?
            ORDER BY bt.transaction_date
        """

        with self.db.connection() as connection:
            invoice_rows = [dict(row) for row in connection.execute(
                invoice_query, (profile.source_type, profile.source_type)
            ).fetchall()]
            deposit_rows = [dict(row) for row in connection.execute(
                deposit_query, (profile.deposit_source_type,)
            ).fetchall()]

        rows = invoice_rows + deposit_rows
        rows.sort(key=lambda row: row["receipt_date"] or "")

        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = "Allocations"
        worksheet.append(headers)

        for row in rows:
            worksheet.append([
                row["receipt_date"], row["receipt_description"], row["receipt_amount"], row["party"],
                row["invoice_number"], row["invoice_amount"], row["outstanding_balance"],
                row["allocated_amount"], row["match_confidence"], row["rule_used"],
                "Yes" if row["manual_override"] else "No",
            ])

        return self._save(workbook, output_path)

    def export_journal_listing(self, output_path=None) -> Path:
        output_path = Path(output_path) if output_path else settings.DATA_DIR / "Journal Listing.xlsx"

        with self.db.connection() as connection:
            rows = connection.execute(
                """SELECT journal_number, journal_date, journal_type, description, reference,
                          total_debit, total_credit, status
                   FROM journals ORDER BY id"""
            ).fetchall()

        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = "Journal Listing"
        worksheet.append([
            "Journal Number", "Date", "Type", "Description", "Reference",
            "Debit Total", "Credit Total", "Status",
        ])
        for row in rows:
            worksheet.append([
                row["journal_number"], row["journal_date"], row["journal_type"], row["description"],
                row["reference"], row["total_debit"], row["total_credit"], row["status"],
            ])

        return self._save(workbook, output_path)

    def export_journal_detail(self, journal_id: int = None, output_path=None) -> Path:
        output_path = Path(output_path) if output_path else settings.DATA_DIR / "Journal Detail.xlsx"

        query = """
            SELECT j.journal_number, j.journal_date, j.journal_type,
                   j.description AS journal_description, j.status,
                   jl.account_code, coa.description AS account_description,
                   jl.description AS line_description, jl.debit, jl.credit
            FROM journal_lines jl
            JOIN journals j ON j.id = jl.journal_id
            LEFT JOIN chart_of_accounts coa ON coa.account_code = jl.account_code
        """
        params = ()
        if journal_id is not None:
            query += " WHERE j.id = ?"
            params = (journal_id,)
        query += " ORDER BY j.id, jl.line_order"

        with self.db.connection() as connection:
            rows = connection.execute(query, params).fetchall()

        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = "Journal Detail"
        worksheet.append([
            "Journal Number", "Date", "Type", "Journal Description", "Status",
            "Account Code", "Account Description", "Line Description", "Debit", "Credit",
        ])
        for row in rows:
            worksheet.append([
                row["journal_number"], row["journal_date"], row["journal_type"], row["journal_description"],
                row["status"], row["account_code"], row["account_description"], row["line_description"],
                row["debit"], row["credit"],
            ])

        return self._save(workbook, output_path)

    def export_general_ledger(self, output_path=None) -> Path:
        output_path = Path(output_path) if output_path else settings.DATA_DIR / "General Ledger.xlsx"

        with self.db.connection() as connection:
            accounts = connection.execute(
                "SELECT id, account_code, description, normal_balance FROM chart_of_accounts "
                "WHERE is_active = 1 ORDER BY account_code"
            ).fetchall()
            gl_rows = connection.execute(
                """SELECT gl.*, j.journal_number FROM gl_transactions gl
                   JOIN journals j ON j.id = gl.journal_id
                   ORDER BY gl.account_id, gl.posting_date, gl.id"""
            ).fetchall()

        rows_by_account = {}
        for row in gl_rows:
            rows_by_account.setdefault(row["account_id"], []).append(row)

        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = "General Ledger"
        worksheet.append([
            "Account Code", "Account Description", "Date", "Journal Reference", "Source Reference",
            "Description", "Debit", "Credit", "Balance",
        ])

        for account in accounts:
            balance = 0.0
            for row in rows_by_account.get(account["id"], []):
                delta = (row["debit"] or 0) - (row["credit"] or 0)
                if account["normal_balance"] == "Credit":
                    delta = -delta
                balance += delta
                worksheet.append([
                    account["account_code"], account["description"], row["posting_date"], row["journal_number"],
                    row["reference"], row["description"], row["debit"], row["credit"], balance,
                ])

        return self._save(workbook, output_path)

    def export_trial_balance(self, output_path=None) -> Path:
        output_path = Path(output_path) if output_path else settings.DATA_DIR / "Trial Balance.xlsx"
        result = TrialBalance(self.db).generate()

        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = "Trial Balance"
        worksheet.append(["Account Code", "Description", "Debit", "Credit", "Difference"])
        for line in result["lines"]:
            worksheet.append([line["account_code"], line["description"], line["debit"], line["credit"], line["difference"]])
        worksheet.append([])
        worksheet.append(["", "TOTAL", result["total_debit"], result["total_credit"], result["difference"]])
        worksheet.append(["", "BALANCED" if result["is_balanced"] else "OUT OF BALANCE"])

        return self._save(workbook, output_path)

    def export_income_statement(self, output_path=None, date_from=None, date_to=None) -> Path:
        output_path = Path(output_path) if output_path else settings.DATA_DIR / "Income Statement.xlsx"
        result = FinancialStatements(self.db).generate_income_statement(date_from, date_to)

        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = "Income Statement"
        worksheet.append(["Line", "Amount"])
        rows = [
            ("Revenue", result["revenue"]),
            ("Less Cost of Sales", result["cost_of_sales"]),
            ("Gross Profit", result["gross_profit"]),
            ("Operating Expenses", result["operating_expenses"]),
            ("Operating Profit", result["operating_profit"]),
            ("Other Income", result["other_income"]),
            ("Finance Costs", result["finance_costs"]),
            ("Net Profit Before Tax", result["net_profit_before_tax"]),
            ("Taxation", result["taxation"]),
            ("Net Profit After Tax", result["net_profit_after_tax"]),
        ]
        for label, amount in rows:
            worksheet.append([label, amount])

        return self._save(workbook, output_path)

    def export_balance_sheet(self, output_path=None, as_of_date=None) -> Path:
        output_path = Path(output_path) if output_path else settings.DATA_DIR / "Balance Sheet.xlsx"
        result = FinancialStatements(self.db).generate_balance_sheet(as_of_date)

        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = "Balance Sheet"
        worksheet.append(["Line", "Amount"])
        rows = [
            ("Current Assets", result["current_assets"]),
            ("Non Current Assets", result["non_current_assets"]),
            ("Total Assets", result["total_assets"]),
            ("Current Liabilities", result["current_liabilities"]),
            ("Long Term Liabilities", result["long_term_liabilities"]),
            ("Total Liabilities", result["total_liabilities"]),
            ("Retained Income (incl. current period earnings)", result["equity"]),
            ("Total Equity", result["equity"]),
            ("Total Equity and Liabilities", result["total_equity_and_liabilities"]),
            ("Balance Check (Assets - Equity - Liabilities)", result["balance_difference"]),
            ("Status", "BALANCED" if result["is_balanced"] else "OUT OF BALANCE"),
        ]
        for label, amount in rows:
            worksheet.append([label, amount])

        return self._save(workbook, output_path)

    def export_vat_report(
        self, output_path=None, date_from=None, date_to=None, financial_year=None, financial_period=None,
    ) -> Path:
        output_path = Path(output_path) if output_path else settings.DATA_DIR / "VAT Report.xlsx"
        result = VATEngine(self.db).generate_vat_report(date_from, date_to, financial_year, financial_period)

        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = "VAT Report"
        worksheet.append(["Line", "Amount"])
        worksheet.append(["VAT Output", result["vat_output"]])
        worksheet.append(["VAT Input", result["vat_input"]])
        worksheet.append(["VAT Payable", result["vat_payable"]])
        worksheet.append(["VAT Receivable", result["vat_receivable"]])
        worksheet.append(["Net VAT", result["net_vat"]])
        worksheet.append([])
        worksheet.append(["Date From", result["date_from"] or ""])
        worksheet.append(["Date To", result["date_to"] or ""])
        worksheet.append(["Financial Year", result["financial_year"] or ""])
        worksheet.append(["Financial Period", result["financial_period"] or ""])

        return self._save(workbook, output_path)

    def export_bank_reconciliation(self, output_path=None) -> Path:
        output_path = Path(output_path) if output_path else settings.DATA_DIR / "Bank Reconciliation.xlsx"
        reconciliation = BankReconciliation(self.db)
        summary = reconciliation.get_summary()
        transactions = reconciliation.list_transactions()

        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = "Summary"
        worksheet.append(["Line", "Amount"])
        worksheet.append(["Bank GL Balance", summary["bank_gl_balance"]])
        worksheet.append(["Imported Bank Balance", summary["imported_bank_balance"]])
        worksheet.append(["Outstanding Deposits", summary["outstanding_deposits"]])
        worksheet.append(["Outstanding Payments", summary["outstanding_payments"]])
        worksheet.append(["Difference", summary["difference"]])
        worksheet.append(["Status", "RECONCILED" if summary["is_reconciled"] else "NOT RECONCILED"])

        detail = workbook.create_sheet("Transactions")
        detail.append(["Date", "Description", "Amount", "Balance", "Classification", "Reconciled"])
        for row in transactions:
            detail.append([
                row["transaction_date"], row["description"], row["amount"], row["balance"],
                row["classification"], "Yes" if row["is_reconciled"] else "No",
            ])

        return self._save(workbook, output_path)

    def export_aged_debtors(self, output_path=None, as_of_date=None) -> Path:
        return self._export_aged_balances(
            AgedBalances(self.db).generate_aged_debtors(as_of_date),
            output_path or settings.DATA_DIR / "Aged Debtors.xlsx", "Customer",
        )

    def export_aged_creditors(self, output_path=None, as_of_date=None) -> Path:
        return self._export_aged_balances(
            AgedBalances(self.db).generate_aged_creditors(as_of_date),
            output_path or settings.DATA_DIR / "Aged Creditors.xlsx", "Supplier",
        )

    def _export_aged_balances(self, result: dict, output_path, party_label: str) -> Path:
        output_path = Path(output_path)
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = "Aged Balances"
        worksheet.append([party_label] + [BUCKET_LABELS[key] for key in BUCKET_KEYS] + ["Outstanding Balance"])
        for party_name, totals in sorted(result["by_party"].items()):
            worksheet.append(
                [party_name] + [totals[key] for key in BUCKET_KEYS] + [totals["total"]]
            )
        worksheet.append(
            ["TOTAL"] + [result["totals"][key] for key in BUCKET_KEYS] + [result["totals"]["total"]]
        )

        return self._save(workbook, output_path)

    def export_balance_validation(self, output_path=None) -> Path:
        output_path = Path(output_path) if output_path else settings.DATA_DIR / "Balance Validation.xlsx"
        checks = BalanceValidation(self.db).run()

        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = "Balance Validation"
        worksheet.append(["Check", "Result", "Detail"])
        for check in checks:
            worksheet.append([check["check"], "PASS" if check["passed"] else "FAIL", check["detail"]])

        return self._save(workbook, output_path)

    @staticmethod
    def _save(workbook, output_path: Path) -> Path:
        worksheet = workbook.active
        for column_cells in worksheet.columns:
            length = max((len(str(cell.value)) if cell.value is not None else 0) for cell in column_cells)
            worksheet.column_dimensions[column_cells[0].column_letter].width = min(max(length + 2, 10), 40)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        workbook.save(output_path)
        return output_path
