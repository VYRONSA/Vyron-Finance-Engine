"""One-click generation of the complete financial year output package —
every Excel report plus a PDF summary. Pure orchestration: every figure
comes from the same engines the individual report screens already use.
"""

import json
from datetime import datetime
from pathlib import Path

import settings
from accounting.balance_validation import BalanceValidation
from accounting.bank_reconciliation import BankReconciliation
from accounting.financial_statements import FinancialStatements
from accounting.trial_balance import TrialBalance
from accounting.vat_engine import VATEngine
from database.database import Database
from reports.excel_exporter import ExcelExporter

STATE_FILE = settings.DATA_DIR / "recovery_state.json"


def generate_complete_financial_year(db: Database = None, output_dir=None) -> dict:
    db = db or Database()
    output_dir = Path(output_dir) if output_dir else settings.DATA_DIR
    output_dir.mkdir(parents=True, exist_ok=True)

    exporter = ExcelExporter(db)
    generated = {
        "General Ledger.xlsx": exporter.export_general_ledger(output_dir / "General Ledger.xlsx"),
        "Trial Balance.xlsx": exporter.export_trial_balance(output_dir / "Trial Balance.xlsx"),
        "Income Statement.xlsx": exporter.export_income_statement(output_dir / "Income Statement.xlsx"),
        "Balance Sheet.xlsx": exporter.export_balance_sheet(output_dir / "Balance Sheet.xlsx"),
        "VAT Report.xlsx": exporter.export_vat_report(output_dir / "VAT Report.xlsx"),
        "Bank Reconciliation.xlsx": exporter.export_bank_reconciliation(output_dir / "Bank Reconciliation.xlsx"),
        "Aged Debtors.xlsx": exporter.export_aged_debtors(output_dir / "Aged Debtors.xlsx"),
        "Aged Creditors.xlsx": exporter.export_aged_creditors(output_dir / "Aged Creditors.xlsx"),
        "Customer Allocation Report.xlsx": exporter.export_customer_allocation_report(
            output_dir / "Customer Allocation Report.xlsx"
        ),
        "Supplier Allocation Report.xlsx": exporter.export_supplier_allocation_report(
            output_dir / "Supplier Allocation Report.xlsx"
        ),
        "Journal Listing.xlsx": exporter.export_journal_listing(output_dir / "Journal Listing.xlsx"),
        "Journal Detail.xlsx": exporter.export_journal_detail(output_path=output_dir / "Journal Detail.xlsx"),
        "Balance Validation.xlsx": exporter.export_balance_validation(output_dir / "Balance Validation.xlsx"),
    }

    generated["Recovery Summary.pdf"] = _generate_summary_pdf(db, output_dir / "Recovery Summary.pdf")

    STATE_FILE.write_text(json.dumps({"last_full_export": datetime.now().isoformat(timespec="seconds")}))

    return generated


def get_last_full_export() -> str:
    if not STATE_FILE.exists():
        return None
    try:
        return json.loads(STATE_FILE.read_text()).get("last_full_export")
    except (ValueError, OSError):
        return None


def _generate_summary_pdf(db: Database, output_path: Path) -> Path:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    from recovery.final_validation import FinalValidation

    income_statement = FinancialStatements(db).generate_income_statement()
    balance_sheet = FinancialStatements(db).generate_balance_sheet()
    vat = VATEngine(db).generate_vat_report()
    trial_balance = TrialBalance(db).generate()
    reconciliation = BankReconciliation(db).get_summary()
    validation = FinalValidation(db).run()

    pdf = canvas.Canvas(str(output_path), pagesize=A4)
    width, height = A4
    y = height - 25 * mm

    def line(text, size=10, bold=False, gap=6):
        nonlocal y
        pdf.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        pdf.drawString(20 * mm, y, text)
        y -= gap * mm

    def ensure_space(margin=25 * mm):
        nonlocal y
        if y < margin:
            pdf.showPage()
            y = height - 25 * mm

    line("Vyron Finance Recovery Tool — Recovery Summary", size=16, bold=True, gap=10)
    line(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}", size=9, gap=10)

    line("Trial Balance", size=12, bold=True, gap=7)
    line(f"Total Debits: {trial_balance['total_debit']:,.2f}   Total Credits: {trial_balance['total_credit']:,.2f}")
    line(f"Status: {'BALANCED' if trial_balance['is_balanced'] else 'OUT OF BALANCE'}", gap=10)

    line("Income Statement", size=12, bold=True, gap=7)
    line(f"Revenue: {income_statement['revenue']:,.2f}")
    line(f"Gross Profit: {income_statement['gross_profit']:,.2f}")
    line(f"Net Profit After Tax: {income_statement['net_profit_after_tax']:,.2f}", gap=10)

    line("Balance Sheet", size=12, bold=True, gap=7)
    line(f"Total Assets: {balance_sheet['total_assets']:,.2f}")
    line(f"Total Equity and Liabilities: {balance_sheet['total_equity_and_liabilities']:,.2f}")
    line(f"Status: {'BALANCED' if balance_sheet['is_balanced'] else 'OUT OF BALANCE'}", gap=10)

    line("VAT", size=12, bold=True, gap=7)
    line(f"VAT Payable: {vat['vat_payable']:,.2f}   VAT Receivable: {vat['vat_receivable']:,.2f}", gap=10)

    line("Bank Reconciliation", size=12, bold=True, gap=7)
    line(f"Status: {'RECONCILED' if reconciliation['is_reconciled'] else 'NOT RECONCILED'}", gap=10)

    line("Final Validation", size=12, bold=True, gap=7)
    line(f"Overall: {'PASS' if validation['passed'] else 'FAIL'}", gap=7)
    for check in validation["checks"]:
        ensure_space()
        status = "PASS" if check["passed"] else "FAIL"
        line(f"  [{status}] {check['check']}", size=9, gap=5)

    pdf.save()
    return output_path
