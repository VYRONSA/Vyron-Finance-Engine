"""Trial Balance — generated entirely from gl_transactions (never from
journals directly), so it only ever reflects what has actually been
posted. There's nothing to "rebuild" beyond calling generate() again:
this holds no cached state.
"""

from database.database import Database

EPSILON = 0.005


class TrialBalance:
    def __init__(self, db: Database = None):
        self.db = db or Database()

    def generate(self, as_of_date: str = None) -> dict:
        if as_of_date:
            query = """
                SELECT coa.account_code, coa.description,
                       IFNULL(SUM(gl.debit), 0) AS total_debit,
                       IFNULL(SUM(gl.credit), 0) AS total_credit
                FROM chart_of_accounts coa
                LEFT JOIN gl_transactions gl ON gl.account_id = coa.id AND gl.posting_date <= ?
                WHERE coa.is_active = 1
                GROUP BY coa.id
                ORDER BY coa.account_code
            """
            params = (as_of_date,)
        else:
            query = """
                SELECT coa.account_code, coa.description,
                       IFNULL(SUM(gl.debit), 0) AS total_debit,
                       IFNULL(SUM(gl.credit), 0) AS total_credit
                FROM chart_of_accounts coa
                LEFT JOIN gl_transactions gl ON gl.account_id = coa.id
                WHERE coa.is_active = 1
                GROUP BY coa.id
                ORDER BY coa.account_code
            """
            params = ()

        with self.db.connection() as connection:
            rows = connection.execute(query, params).fetchall()

        lines = [
            {
                "account_code": row["account_code"],
                "description": row["description"],
                "debit": row["total_debit"],
                "credit": row["total_credit"],
                "difference": row["total_debit"] - row["total_credit"],
            }
            for row in rows
        ]

        total_debit = sum(line["debit"] for line in lines)
        total_credit = sum(line["credit"] for line in lines)
        difference = total_debit - total_credit

        return {
            "lines": lines,
            "total_debit": total_debit,
            "total_credit": total_credit,
            "difference": difference,
            "is_balanced": abs(difference) <= EPSILON,
        }
