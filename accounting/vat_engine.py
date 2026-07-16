"""VAT Report — built entirely from gl_transactions against the VAT
Output (2200) and VAT Input (2100) control accounts. Supports filtering
by date range, financial year, or financial period.
"""

from database.database import Database

VAT_OUTPUT_ACCOUNT_CODE = "2200"
VAT_INPUT_ACCOUNT_CODE = "2100"


class VATEngine:
    def __init__(self, db: Database = None):
        self.db = db or Database()

    def _filters(self, date_from=None, date_to=None, financial_year=None, financial_period=None):
        clauses = []
        params = []
        if date_from:
            clauses.append("gl.posting_date >= ?")
            params.append(date_from)
        if date_to:
            clauses.append("gl.posting_date <= ?")
            params.append(date_to)
        if financial_year:
            clauses.append("gl.financial_year = ?")
            params.append(financial_year)
        if financial_period:
            clauses.append("gl.financial_period = ?")
            params.append(financial_period)
        return (" AND " + " AND ".join(clauses)) if clauses else "", params

    def _account_net(self, connection, account_code, direction, filter_sql, filter_params):
        row = connection.execute(
            f"""SELECT IFNULL(SUM(gl.debit), 0) AS total_debit, IFNULL(SUM(gl.credit), 0) AS total_credit
                FROM gl_transactions gl
                JOIN chart_of_accounts coa ON coa.id = gl.account_id
                WHERE coa.account_code = ? {filter_sql}""",
            [account_code] + filter_params,
        ).fetchone()
        if direction == "credit":
            return row["total_credit"] - row["total_debit"]
        return row["total_debit"] - row["total_credit"]

    def generate_vat_report(
        self, date_from: str = None, date_to: str = None,
        financial_year: str = None, financial_period: str = None,
    ) -> dict:
        filter_sql, filter_params = self._filters(date_from, date_to, financial_year, financial_period)

        with self.db.connection() as connection:
            vat_output = self._account_net(connection, VAT_OUTPUT_ACCOUNT_CODE, "credit", filter_sql, filter_params)
            vat_input = self._account_net(connection, VAT_INPUT_ACCOUNT_CODE, "debit", filter_sql, filter_params)

        net_vat = vat_output - vat_input
        vat_payable = max(net_vat, 0.0)
        vat_receivable = max(-net_vat, 0.0)

        return {
            "vat_output": vat_output,
            "vat_input": vat_input,
            "vat_payable": vat_payable,
            "vat_receivable": vat_receivable,
            "net_vat": net_vat,
            "date_from": date_from,
            "date_to": date_to,
            "financial_year": financial_year,
            "financial_period": financial_period,
        }
