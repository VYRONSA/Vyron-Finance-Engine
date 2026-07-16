"""Customer invoice import service."""

from importer.base_importer import BaseImporter, ValidationIssue, parse_amount, parse_date


class CustomerInvoiceImporter(BaseImporter):
    import_type = "customer_invoice"
    table_name = "customer_invoices"
    required_fields = ["invoice_number", "customer", "date", "amount"]
    optional_fields = ["due_date", "reference", "description", "status"]
    dedupe_field = "invoice_number"

    def validate_row(self, row_number, row):
        issues = []
        if not str(row.get("invoice_number", "") or "").strip():
            issues.append(ValidationIssue(row_number, "invoice_number", "Missing invoice number"))
        if not str(row.get("customer", "") or "").strip():
            issues.append(ValidationIssue(row_number, "customer", "Missing customer name"))
        if parse_date(row.get("date")) is None:
            issues.append(ValidationIssue(row_number, "date", "Invalid or missing date"))
        if parse_amount(row.get("amount")) is None:
            issues.append(ValidationIssue(row_number, "amount", "Invalid or missing amount"))
        return issues

    def is_duplicate(self, connection, row) -> bool:
        invoice_number = str(row.get("invoice_number", "") or "").strip()
        customer = str(row.get("customer", "") or "").strip()
        existing = connection.execute(
            """SELECT 1 FROM customer_invoices ci
               JOIN customers c ON c.id = ci.customer_id
               WHERE lower(trim(ci.invoice_number)) = lower(trim(?))
                 AND lower(trim(c.name)) = lower(trim(?))
               LIMIT 1""",
            (invoice_number, customer),
        ).fetchone()
        return existing is not None

    def insert_row(self, connection, row):
        customer_id = self.get_or_create_customer(connection, str(row.get("customer")).strip())
        connection.execute(
            """INSERT INTO customer_invoices
               (customer_id, invoice_number, invoice_date, due_date, amount, status)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                customer_id,
                str(row.get("invoice_number")).strip(),
                parse_date(row.get("date")),
                parse_date(row.get("due_date")),
                parse_amount(row.get("amount")),
                str(row.get("status", "") or "unmatched").strip() or "unmatched",
            ),
        )
