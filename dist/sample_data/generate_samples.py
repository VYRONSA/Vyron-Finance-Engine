"""Generates small sample Excel workbooks for exercising the import engine.

Each workbook mixes clean rows with deliberately bad ones (duplicate
reference numbers, missing customer/supplier names, invalid dates/amounts,
a blank row) so the importer's validation and duplicate detection can be
tested immediately after generation.
"""

from pathlib import Path

from openpyxl import Workbook

OUTPUT_DIR = Path(__file__).resolve().parent


def _write_sheet(worksheet, headers, rows):
    worksheet.append(headers)
    for row in rows:
        worksheet.append(row)


def build_bank_statement_sample():
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Statement"
    headers = ["Date", "Description", "Amount", "Type", "Balance"]
    rows = [
        ["2026-01-05", "Payment received - INV-1001", 1200.00, "CR", 11200.00],
        ["2026-01-06", "Office Rent", -800.00, "DR", 10400.00],
        ["2026-01-07", "Payment received - INV-1002", 450.50, "CR", 10850.50],
        ["2026-01-08", "Supplier Payment - ABC Ltd", -300.00, "DR", 10550.50],
        ["2026-01-09", "Bank Charges", -15.00, "DR", 10535.50],
        [None, None, None, None, None],
        ["2026-01-11", "Payment received - INV-1003", "not-a-number", "CR", 10635.50],
        ["not-a-date", "Payment received - INV-1004", 220.00, "CR", 10855.50],
        ["2026-01-13", "Supplier Payment - XYZ", -120.00, "DR", 10735.50],
        ["2026-01-14", "Payment received - INV-1005", 999.99, "CR", 11735.49],
    ]
    _write_sheet(worksheet, headers, rows)

    notes = workbook.create_sheet("Notes")
    notes.append(["Internal notes - not for import"])

    workbook.save(OUTPUT_DIR / "bank_statement_sample.xlsx")


def build_customer_invoices_sample():
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Invoices"
    headers = ["Invoice Number", "Customer", "Date", "Due Date", "Amount", "Reference"]
    rows = [
        ["INV-1001", "Acme Corp", "2026-01-01", "2026-01-31", 1200.00, "PO-501"],
        ["INV-1002", "Beta Industries", "2026-01-02", "2026-02-01", 450.50, "PO-502"],
        ["INV-1003", "Acme Corp", "2026-01-03", "2026-02-02", 875.00, "PO-503"],
        ["INV-1001", "Acme Corp", "2026-01-04", "2026-02-03", 300.00, "PO-504"],
        ["INV-1004", "", "2026-01-05", "2026-02-04", 500.00, "PO-505"],
        ["INV-1005", "Gamma LLC", "not-a-date", "2026-02-05", 610.00, "PO-506"],
        ["INV-1006", "Delta Co", "2026-01-07", "2026-02-06", "not-a-number", "PO-507"],
        [None, None, None, None, None, None],
        ["INV-1007", "Epsilon Partners", "2026-01-09", "2026-02-08", 999.99, "PO-509"],
        ["INV-1008", "Acme Corp", "2026-01-10", "2026-02-09", 150.00, "PO-510"],
    ]
    _write_sheet(worksheet, headers, rows)
    workbook.save(OUTPUT_DIR / "customer_invoices_sample.xlsx")


def build_customer_creditnotes_sample():
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "CreditNotes"
    headers = ["Credit Note Number", "Customer", "Date", "Amount", "Reference"]
    rows = [
        ["CN-2001", "Acme Corp", "2026-01-15", 150.00, "Return"],
        ["CN-2002", "Beta Industries", "2026-01-16", 75.50, "Damaged goods"],
        ["CN-2001", "Acme Corp", "2026-01-17", 50.00, "Return"],
        ["CN-2003", "", "2026-01-18", 40.00, ""],
        ["CN-2004", "Gamma LLC", "not-a-date", 60.00, ""],
        ["CN-2005", "Delta Co", "2026-01-20", "not-a-number", ""],
        [None, None, None, None, None],
        ["CN-2006", "Epsilon Partners", "2026-01-22", 25.00, "Goodwill"],
    ]
    _write_sheet(worksheet, headers, rows)
    workbook.save(OUTPUT_DIR / "customer_creditnotes_sample.xlsx")


def build_supplier_invoices_sample():
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Invoices"
    headers = ["Invoice Number", "Supplier", "Date", "Due Date", "Amount", "Reference"]
    rows = [
        ["SINV-3001", "ABC Ltd", "2026-01-01", "2026-01-31", 300.00, "PO-701"],
        ["SINV-3002", "XYZ Supplies", "2026-01-02", "2026-02-01", 120.00, "PO-702"],
        ["SINV-3001", "ABC Ltd", "2026-01-03", "2026-02-02", 90.00, "PO-703"],
        ["SINV-3003", "", "2026-01-04", "2026-02-03", 200.00, "PO-704"],
        ["SINV-3004", "Global Traders", "not-a-date", "2026-02-04", 150.00, "PO-705"],
        ["SINV-3005", "Prime Vendors", "2026-01-06", "2026-02-05", "not-a-number", "PO-706"],
        [None, None, None, None, None, None],
        ["SINV-3006", "ABC Ltd", "2026-01-08", "2026-02-07", 275.00, "PO-708"],
    ]
    _write_sheet(worksheet, headers, rows)
    workbook.save(OUTPUT_DIR / "supplier_invoices_sample.xlsx")


def main():
    build_bank_statement_sample()
    build_customer_invoices_sample()
    build_customer_creditnotes_sample()
    build_supplier_invoices_sample()
    print("Sample workbooks written to", OUTPUT_DIR)


if __name__ == "__main__":
    main()
