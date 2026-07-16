"""Bank statement import service."""

from importer.base_importer import BaseImporter, ValidationIssue, parse_amount, parse_date

_DEBIT_INDICATORS = {"dr", "debit", "d", "payment", "withdrawal", "out"}
_CREDIT_INDICATORS = {"cr", "credit", "c", "receipt", "deposit", "in"}


def resolve_signed_amount(amount, transaction_type) -> float:
    """Some bank exports give an unsigned amount plus a separate Dr/Cr
    (debit/credit) indicator column instead of a signed amount. Matching
    relies entirely on the sign of bank_transactions.amount to tell
    receipts from payments (positive = Customer Receipt candidate,
    negative = Supplier Payment candidate), so that sign has to be applied
    here at import time when a recognizable indicator is present. If the
    indicator is missing or unrecognized, the amount is trusted as-is —
    this only corrects the specific unsigned-amount case, it never flips
    an already-signed value.
    """
    if amount is None:
        return amount
    indicator = str(transaction_type or "").strip().lower()
    if indicator in _DEBIT_INDICATORS:
        return -abs(amount)
    if indicator in _CREDIT_INDICATORS:
        return abs(amount)
    return amount


class BankImporter(BaseImporter):
    import_type = "bank_statement"
    table_name = "bank_transactions"
    required_fields = ["date", "amount"]
    optional_fields = ["description", "reference", "transaction_type", "balance", "bank_account"]
    dedupe_field = None

    def validate_row(self, row_number, row):
        issues = []
        if parse_date(row.get("date")) is None:
            issues.append(ValidationIssue(row_number, "date", "Invalid or missing date"))
        if parse_amount(row.get("amount")) is None:
            issues.append(ValidationIssue(row_number, "amount", "Invalid or missing amount"))
        return issues

    def _signed_amount(self, row):
        return resolve_signed_amount(parse_amount(row.get("amount")), row.get("transaction_type"))

    def is_duplicate(self, connection, row) -> bool:
        # Duplicate key: Bank Account + Date + Reference + Amount + Description
        date = parse_date(row.get("date"))
        amount = self._signed_amount(row)
        description = str(row.get("description", "") or "").strip()
        reference = str(row.get("reference", "") or "").strip()
        bank_account = str(row.get("bank_account", "") or "").strip()
        existing = connection.execute(
            """SELECT 1 FROM bank_transactions
               WHERE IFNULL(bank_account, '') = ? AND transaction_date = ? AND IFNULL(reference, '') = ?
                 AND amount = ? AND IFNULL(description, '') = ?
               LIMIT 1""",
            (bank_account, date, reference, amount, description),
        ).fetchone()
        return existing is not None

    def insert_row(self, connection, row):
        connection.execute(
            """INSERT INTO bank_transactions
               (transaction_date, description, amount, transaction_type, balance,
                reference, bank_account, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'unmatched')""",
            (
                parse_date(row.get("date")),
                str(row.get("description", "") or "").strip() or None,
                self._signed_amount(row),
                str(row.get("transaction_type", "") or "").strip() or None,
                parse_amount(row.get("balance")),
                str(row.get("reference", "") or "").strip() or None,
                str(row.get("bank_account", "") or "").strip() or None,
            ),
        )
