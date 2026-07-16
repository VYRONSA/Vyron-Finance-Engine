"""Aged Debtors / Aged Creditors.

These are subledger reports by nature — they need per-invoice due dates
and per-invoice outstanding balances, detail the GL deliberately doesn't
carry (the GL only holds the Debtors/Creditors control account's
aggregate postings; that's the whole point of a control account). So this
reads customer_invoices/supplier_invoices + allocations, the same
subledger source of truth used throughout matching. Balance Validation's
"Control equals Ledger" checks are what keep this and the GL provably in
agreement.

Buckets follow the spec's 5 labels (Current, 30 Days, 60 Days, 90 Days,
120+) using standard 30-day increments for the first four; "120+" is used
as the label for the final catch-all bucket (everything over 90 days
overdue) since the spec names only 5 buckets total, not 6.
"""

from datetime import date, datetime

from database.database import Database

EPSILON = 0.005
BUCKET_KEYS = ["current", "30_days", "60_days", "90_days", "120_plus"]
BUCKET_LABELS = {
    "current": "Current", "30_days": "30 Days", "60_days": "60 Days",
    "90_days": "90 Days", "120_plus": "120+",
}


def _as_date(value) -> date:
    if isinstance(value, date):
        return value
    return datetime.fromisoformat(str(value)).date()


def _bucket_for(days_overdue: int) -> str:
    if days_overdue <= 0:
        return "current"
    if days_overdue <= 30:
        return "30_days"
    if days_overdue <= 60:
        return "60_days"
    if days_overdue <= 90:
        return "90_days"
    return "120_plus"


def _empty_totals():
    totals = {key: 0.0 for key in BUCKET_KEYS}
    totals["total"] = 0.0
    return totals


class AgedBalances:
    def __init__(self, db: Database = None):
        self.db = db or Database()

    def _generate(self, invoice_table, party_table, party_fk, source_type, number_field, as_of_date=None):
        as_of = _as_date(as_of_date) if as_of_date else date.today()

        query = f"""
            SELECT inv.id, inv.{number_field} AS number, inv.invoice_date, inv.due_date, inv.amount,
                   p.id AS party_id, p.name AS party_name,
                   inv.amount - IFNULL((
                       SELECT SUM(a.allocated_amount) FROM allocations a
                       WHERE a.source_type = ? AND a.source_id = inv.id
                   ), 0) AS outstanding
            FROM {invoice_table} inv
            JOIN {party_table} p ON p.id = inv.{party_fk}
        """
        with self.db.connection() as connection:
            rows = connection.execute(query, (source_type,)).fetchall()

        lines = []
        for row in rows:
            outstanding = row["outstanding"]
            if outstanding <= EPSILON:
                continue
            reference_date = row["due_date"] or row["invoice_date"]
            days_overdue = (as_of - _as_date(reference_date)).days
            bucket = _bucket_for(days_overdue)
            lines.append({
                "party_id": row["party_id"], "party_name": row["party_name"], "number": row["number"],
                "invoice_date": row["invoice_date"], "due_date": row["due_date"],
                "outstanding": outstanding, "days_overdue": days_overdue, "bucket": bucket,
            })

        by_party = {}
        for line in lines:
            totals = by_party.setdefault(line["party_name"], _empty_totals())
            totals[line["bucket"]] += line["outstanding"]
            totals["total"] += line["outstanding"]

        grand_totals = _empty_totals()
        for totals in by_party.values():
            for key in grand_totals:
                grand_totals[key] += totals[key]

        return {"as_of_date": as_of.isoformat(), "lines": lines, "by_party": by_party, "totals": grand_totals}

    def generate_aged_debtors(self, as_of_date: str = None) -> dict:
        return self._generate(
            "customer_invoices", "customers", "customer_id", "customer_invoice", "invoice_number", as_of_date
        )

    def generate_aged_creditors(self, as_of_date: str = None) -> dict:
        return self._generate(
            "supplier_invoices", "suppliers", "supplier_id", "supplier_invoice", "invoice_number", as_of_date
        )
