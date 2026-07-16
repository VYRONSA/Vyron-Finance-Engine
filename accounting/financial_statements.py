"""Income Statement and Balance Sheet — built entirely from gl_transactions.

Nothing here reads journals, journal_lines, or imported transaction tables
directly; every figure is a sum over posted GL rows grouped by chart of
accounts category. Categories with no accounts yet (e.g. "Non-Current
Asset", "Finance Cost") simply contribute 0 — the chart is designed to
grow (see database/schema.py DEFAULT_CHART_OF_ACCOUNTS).
"""

from database.database import Database

EPSILON = 0.005


class FinancialStatements:
    def __init__(self, db: Database = None):
        self.db = db or Database()

    # -- shared account balance query ------------------------------------------

    def _account_balances(self, date_from: str = None, date_to: str = None):
        join_clause = "LEFT JOIN gl_transactions gl ON gl.account_id = coa.id"
        params = []
        if date_from:
            join_clause += " AND gl.posting_date >= ?"
            params.append(date_from)
        if date_to:
            join_clause += " AND gl.posting_date <= ?"
            params.append(date_to)

        query = f"""
            SELECT coa.account_code, coa.description, coa.account_type, coa.category, coa.normal_balance,
                   IFNULL(SUM(gl.debit), 0) AS total_debit, IFNULL(SUM(gl.credit), 0) AS total_credit
            FROM chart_of_accounts coa
            {join_clause}
            WHERE coa.is_active = 1
            GROUP BY coa.id
            ORDER BY coa.account_code
        """
        with self.db.connection() as connection:
            rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def _category_total(rows, categories, direction):
        """direction='credit' nets credit-debit (revenue-like accounts);
        direction='debit' nets debit-credit (expense-like accounts)."""
        matched = [row for row in rows if row["category"] in categories]
        if direction == "credit":
            total = sum(row["total_credit"] - row["total_debit"] for row in matched)
        else:
            total = sum(row["total_debit"] - row["total_credit"] for row in matched)
        return total, matched

    @staticmethod
    def _type_total(rows, account_type, categories=None):
        matched = [
            row for row in rows
            if row["account_type"] == account_type and (categories is None or row["category"] in categories)
        ]
        if account_type in ("Asset", "Expense"):
            total = sum(row["total_debit"] - row["total_credit"] for row in matched)
        else:
            total = sum(row["total_credit"] - row["total_debit"] for row in matched)
        return total, matched

    # -- Income Statement --------------------------------------------------------

    def generate_income_statement(self, date_from: str = None, date_to: str = None) -> dict:
        rows = self._account_balances(date_from, date_to)

        revenue, revenue_accounts = self._category_total(rows, {"Operating Income"}, "credit")
        cost_of_sales, cost_of_sales_accounts = self._category_total(rows, {"Cost of Sales"}, "debit")
        gross_profit = revenue - cost_of_sales

        operating_expenses, operating_expense_accounts = self._category_total(rows, {"Operating Expense"}, "debit")
        operating_profit = gross_profit - operating_expenses

        other_income, other_income_accounts = self._category_total(rows, {"Other Income"}, "credit")
        finance_costs, finance_cost_accounts = self._category_total(rows, {"Finance Cost"}, "debit")
        net_profit_before_tax = operating_profit + other_income - finance_costs

        taxation, taxation_accounts = self._category_total(rows, {"Taxation"}, "debit")
        net_profit_after_tax = net_profit_before_tax - taxation

        return {
            "revenue": revenue,
            "cost_of_sales": cost_of_sales,
            "gross_profit": gross_profit,
            "operating_expenses": operating_expenses,
            "operating_profit": operating_profit,
            "other_income": other_income,
            "finance_costs": finance_costs,
            "net_profit_before_tax": net_profit_before_tax,
            "taxation": taxation,
            "net_profit_after_tax": net_profit_after_tax,
            "detail": {
                "revenue": revenue_accounts,
                "cost_of_sales": cost_of_sales_accounts,
                "operating_expenses": operating_expense_accounts,
                "other_income": other_income_accounts,
                "finance_costs": finance_cost_accounts,
                "taxation": taxation_accounts,
            },
        }

    # -- Balance Sheet -------------------------------------------------------------

    def generate_balance_sheet(self, as_of_date: str = None) -> dict:
        rows = self._account_balances(date_to=as_of_date)

        current_assets, current_asset_accounts = self._type_total(rows, "Asset", {"Current Asset"})
        non_current_assets, non_current_asset_accounts = self._type_total(rows, "Asset", {"Non-Current Asset"})
        total_assets, _ = self._type_total(rows, "Asset")

        current_liabilities, current_liability_accounts = self._type_total(rows, "Liability", {"Current Liability"})
        long_term_liabilities, long_term_liability_accounts = self._type_total(rows, "Liability", {"Long-Term Liability"})
        total_liabilities, _ = self._type_total(rows, "Liability")

        # Equity includes every Equity-type account (Retained Income, Suspense, ...)
        # by account_type rather than category, so a non-zero Suspense balance
        # still lands in the balance sheet (Balance Validation flags it
        # separately as something to investigate) instead of silently
        # vanishing from the equation.
        equity_accounts_total, equity_accounts = self._type_total(rows, "Equity")

        # Income/Expense accounts aren't closed off to Retained Income by a
        # year-end journal in this tool, so the current period's net profit
        # is folded into equity here — otherwise the balance sheet could
        # never actually balance while the financial year is still open.
        income_statement = self.generate_income_statement(date_to=as_of_date)
        equity = equity_accounts_total + income_statement["net_profit_after_tax"]

        total_equity_and_liabilities = equity + total_liabilities
        balance_difference = total_assets - total_equity_and_liabilities

        return {
            "current_assets": current_assets,
            "non_current_assets": non_current_assets,
            "total_assets": total_assets,
            "current_liabilities": current_liabilities,
            "long_term_liabilities": long_term_liabilities,
            "total_liabilities": total_liabilities,
            "equity": equity,
            "retained_income_before_current_earnings": equity_accounts_total,
            "current_period_earnings": income_statement["net_profit_after_tax"],
            "total_equity_and_liabilities": total_equity_and_liabilities,
            "balance_difference": balance_difference,
            "is_balanced": abs(balance_difference) <= EPSILON,
            "detail": {
                "current_assets": current_asset_accounts,
                "non_current_assets": non_current_asset_accounts,
                "current_liabilities": current_liability_accounts,
                "long_term_liabilities": long_term_liability_accounts,
                "equity": equity_accounts,
            },
        }
