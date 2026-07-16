"""Customer credit note import service."""

from importer.base_importer import BaseImporter, ValidationIssue, parse_amount, parse_date


class CustomerCreditNoteImporter(BaseImporter):
    import_type = "customer_credit_note"
    table_name = "customer_credit_notes"
    required_fields = ["credit_note_number", "customer", "date", "amount"]
    optional_fields = ["reference", "description", "status"]
    dedupe_field = "credit_note_number"

    def validate_row(self, row_number, row):
        issues = []
        if not str(row.get("credit_note_number", "") or "").strip():
            issues.append(ValidationIssue(row_number, "credit_note_number", "Missing credit note number"))
        if not str(row.get("customer", "") or "").strip():
            issues.append(ValidationIssue(row_number, "customer", "Missing customer name"))
        if parse_date(row.get("date")) is None:
            issues.append(ValidationIssue(row_number, "date", "Invalid or missing date"))
        if parse_amount(row.get("amount")) is None:
            issues.append(ValidationIssue(row_number, "amount", "Invalid or missing amount"))
        return issues

    def is_duplicate(self, connection, row) -> bool:
        credit_note_number = str(row.get("credit_note_number", "") or "").strip()
        customer = str(row.get("customer", "") or "").strip()
        existing = connection.execute(
            """SELECT 1 FROM customer_credit_notes ccn
               JOIN customers c ON c.id = ccn.customer_id
               WHERE lower(trim(ccn.credit_note_number)) = lower(trim(?))
                 AND lower(trim(c.name)) = lower(trim(?))
               LIMIT 1""",
            (credit_note_number, customer),
        ).fetchone()
        return existing is not None

    def insert_row(self, connection, row):
        customer_id = self.get_or_create_customer(connection, str(row.get("customer")).strip())
        connection.execute(
            """INSERT INTO customer_credit_notes
               (customer_id, credit_note_number, credit_note_date, amount, status)
               VALUES (?, ?, ?, ?, ?)""",
            (
                customer_id,
                str(row.get("credit_note_number")).strip(),
                parse_date(row.get("date")),
                parse_amount(row.get("amount")),
                str(row.get("status", "") or "unmatched").strip() or "unmatched",
            ),
        )
