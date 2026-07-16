"""Bank statement import service."""

from importer.base_importer import BaseImporter, ValidationIssue, parse_amount, parse_date


class BankImporter(BaseImporter):
    import_type = "bank_statement"
    table_name = "bank_transactions"
    required_fields = ["date", "amount"]
    optional_fields = ["description", "reference", "transaction_type", "balance"]
    dedupe_field = None

    def validate_row(self, row_number, row):
        issues = []
        if parse_date(row.get("date")) is None:
            issues.append(ValidationIssue(row_number, "date", "Invalid or missing date"))
        if parse_amount(row.get("amount")) is None:
            issues.append(ValidationIssue(row_number, "amount", "Invalid or missing amount"))
        return issues

    def is_duplicate(self, connection, row) -> bool:
        date = parse_date(row.get("date"))
        amount = parse_amount(row.get("amount"))
        description = str(row.get("description", "") or "").strip()
        existing = connection.execute(
            """SELECT 1 FROM bank_transactions
               WHERE transaction_date = ? AND amount = ? AND IFNULL(description, '') = ?
               LIMIT 1""",
            (date, amount, description),
        ).fetchone()
        return existing is not None

    def insert_row(self, connection, row):
        connection.execute(
            """INSERT INTO bank_transactions
               (transaction_date, description, amount, transaction_type, balance, status)
               VALUES (?, ?, ?, ?, ?, 'unmatched')""",
            (
                parse_date(row.get("date")),
                str(row.get("description", "") or "").strip() or None,
                parse_amount(row.get("amount")),
                str(row.get("transaction_type", "") or "").strip() or None,
                parse_amount(row.get("balance")),
            ),
        )
