"""Supplier invoice import service."""

from importer.base_importer import BaseImporter, ValidationIssue, parse_amount, parse_date


class SupplierInvoiceImporter(BaseImporter):
    import_type = "supplier_invoice"
    table_name = "supplier_invoices"
    required_fields = ["invoice_number", "supplier", "date", "amount"]
    optional_fields = ["due_date", "reference", "description", "status"]
    dedupe_field = "invoice_number"

    def validate_row(self, row_number, row):
        issues = []
        if not str(row.get("invoice_number", "") or "").strip():
            issues.append(ValidationIssue(row_number, "invoice_number", "Missing invoice number"))
        if not str(row.get("supplier", "") or "").strip():
            issues.append(ValidationIssue(row_number, "supplier", "Missing supplier name"))
        if parse_date(row.get("date")) is None:
            issues.append(ValidationIssue(row_number, "date", "Invalid or missing date"))
        if parse_amount(row.get("amount")) is None:
            issues.append(ValidationIssue(row_number, "amount", "Invalid or missing amount"))
        return issues

    def is_duplicate(self, connection, row) -> bool:
        invoice_number = str(row.get("invoice_number", "") or "").strip()
        supplier = str(row.get("supplier", "") or "").strip()
        existing = connection.execute(
            """SELECT 1 FROM supplier_invoices si
               JOIN suppliers s ON s.id = si.supplier_id
               WHERE lower(trim(si.invoice_number)) = lower(trim(?))
                 AND lower(trim(s.name)) = lower(trim(?))
               LIMIT 1""",
            (invoice_number, supplier),
        ).fetchone()
        return existing is not None

    def insert_row(self, connection, row):
        supplier_id = self.get_or_create_supplier(connection, str(row.get("supplier")).strip())
        connection.execute(
            """INSERT INTO supplier_invoices
               (supplier_id, invoice_number, invoice_date, due_date, amount, status)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                supplier_id,
                str(row.get("invoice_number")).strip(),
                parse_date(row.get("date")),
                parse_date(row.get("due_date")),
                parse_amount(row.get("amount")),
                str(row.get("status", "") or "unmatched").strip() or "unmatched",
            ),
        )
