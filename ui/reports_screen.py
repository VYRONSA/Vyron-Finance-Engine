"""Reports screen — categorized financial reports, all read-only views
generated from the General Ledger (plus the subledger for the two aged
balance reports, which need per-invoice detail the GL doesn't carry)."""

from tkinter import ttk

import customtkinter as ctk

from accounting.aged_balances import AgedBalances
from accounting.balance_validation import BalanceValidation
from accounting.bank_reconciliation import BankReconciliation
from accounting.financial_statements import FinancialStatements
from accounting.trial_balance import TrialBalance
from accounting.vat_engine import VATEngine
from database.database import Database
from reports.excel_exporter import ExcelExporter

PASS_COLOR = "#3fa66c"
FAIL_COLOR = "#e05555"

REPORT_CATEGORIES = [
    ("Financial Statements", [
        ("income_statement", "Income Statement"),
        ("balance_sheet", "Balance Sheet"),
        ("trial_balance", "Trial Balance"),
        ("general_ledger", "General Ledger"),
    ]),
    ("VAT", [("vat_report", "VAT Report")]),
    ("Bank Reconciliation", [("bank_reconciliation", "Bank Reconciliation")]),
    ("Customers", [("aged_debtors", "Aged Debtors")]),
    ("Supplier", [("aged_creditors", "Aged Creditors")]),
    ("Validation", [("balance_validation", "Balance Validation")]),
]


class ReportsScreen(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.db = Database()
        self.exporter = ExcelExporter(self.db)
        self.nav_buttons = {}
        self.active_report = "income_statement"

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._build_sidebar()
        self._build_content_area()

        self._show_report(self.active_report)

    # -- layout ---------------------------------------------------------------

    def _build_sidebar(self):
        sidebar = ctk.CTkScrollableFrame(self, width=220)
        sidebar.grid(row=0, column=0, sticky="nsew", padx=(24, 12), pady=24)

        ctk.CTkLabel(sidebar, text="Reports", font=ctk.CTkFont(size=20, weight="bold")).pack(anchor="w", pady=(0, 12))

        for category_label, reports in REPORT_CATEGORIES:
            ctk.CTkLabel(
                sidebar, text=category_label, font=ctk.CTkFont(weight="bold"), text_color="gray"
            ).pack(anchor="w", pady=(12, 4))
            for key, label in reports:
                button = ctk.CTkButton(
                    sidebar, text=label, anchor="w", fg_color="transparent",
                    command=lambda k=key: self._show_report(k),
                )
                button.pack(fill="x", pady=2)
                self.nav_buttons[key] = button

    def _build_content_area(self):
        self.content_container = ctk.CTkFrame(self, fg_color="transparent")
        self.content_container.grid(row=0, column=1, sticky="nsew", padx=(0, 24), pady=24)

    def _show_report(self, key):
        self.active_report = key
        for report_key, button in self.nav_buttons.items():
            button.configure(fg_color="gray30" if report_key == key else "transparent")

        for widget in self.content_container.winfo_children():
            widget.destroy()

        getattr(self, f"_render_{key}")()

    # -- shared helpers ------------------------------------------------------

    def _header(self, title, export_command=None, export_label="Export"):
        header = ctk.CTkFrame(self.content_container, fg_color="transparent")
        header.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(header, text=title, font=ctk.CTkFont(size=20, weight="bold")).pack(side="left")
        if export_command:
            ctk.CTkButton(header, text=export_label, command=export_command).pack(side="right")

    def _line_table(self, parent, rows, bold_rows=None):
        bold_rows = bold_rows or set()
        frame = ctk.CTkFrame(parent)
        frame.pack(fill="x", pady=(0, 12))
        for label, value in rows:
            row = ctk.CTkFrame(frame, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=4)
            font = ctk.CTkFont(weight="bold") if label in bold_rows else None
            ctk.CTkLabel(row, text=label, font=font).pack(side="left")
            value_text = f"{value:,.2f}" if isinstance(value, (int, float)) else str(value)
            ctk.CTkLabel(row, text=value_text, font=font).pack(side="right")
        return frame

    def _show_message(self, message):
        top = ctk.CTkToplevel(self)
        top.title("Notice")
        top.geometry("420x200")
        top.transient(self)
        top.grab_set()
        ctk.CTkLabel(top, text=message, wraplength=380, justify="left").pack(padx=20, pady=20)
        ctk.CTkButton(top, text="OK", command=top.destroy).pack(pady=(0, 20))

    # -- Income Statement --------------------------------------------------------

    def _render_income_statement(self):
        self._header("Income Statement", export_command=self._export_income_statement)
        result = FinancialStatements(self.db).generate_income_statement()
        rows = [
            ("Revenue", result["revenue"]),
            ("Less Cost of Sales", -result["cost_of_sales"]),
            ("Gross Profit", result["gross_profit"]),
            ("Operating Expenses", -result["operating_expenses"]),
            ("Operating Profit", result["operating_profit"]),
            ("Other Income", result["other_income"]),
            ("Finance Costs", -result["finance_costs"]),
            ("Net Profit Before Tax", result["net_profit_before_tax"]),
            ("Taxation", -result["taxation"]),
            ("Net Profit After Tax", result["net_profit_after_tax"]),
        ]
        bold = {"Gross Profit", "Operating Profit", "Net Profit Before Tax", "Net Profit After Tax"}
        self._line_table(self.content_container, rows, bold_rows=bold)

    def _export_income_statement(self):
        path = self.exporter.export_income_statement()
        self._show_message(f"Report saved to:\n{path}")

    # -- Balance Sheet -------------------------------------------------------------

    def _render_balance_sheet(self):
        self._header("Balance Sheet", export_command=self._export_balance_sheet)
        result = FinancialStatements(self.db).generate_balance_sheet()

        ctk.CTkLabel(self.content_container, text="Assets", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        self._line_table(self.content_container, [
            ("Current Assets", result["current_assets"]),
            ("Non Current Assets", result["non_current_assets"]),
            ("Total Assets", result["total_assets"]),
        ], bold_rows={"Total Assets"})

        ctk.CTkLabel(self.content_container, text="Liabilities", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        self._line_table(self.content_container, [
            ("Current Liabilities", result["current_liabilities"]),
            ("Long Term Liabilities", result["long_term_liabilities"]),
            ("Total Liabilities", result["total_liabilities"]),
        ], bold_rows={"Total Liabilities"})

        ctk.CTkLabel(self.content_container, text="Equity", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        self._line_table(self.content_container, [
            ("Retained Income", result["equity"]),
            ("Total Equity", result["equity"]),
        ], bold_rows={"Total Equity"})

        status_color = PASS_COLOR if result["is_balanced"] else FAIL_COLOR
        equality = "=" if result["is_balanced"] else "≠"
        ctk.CTkLabel(
            self.content_container,
            text=f"Balance Check: Assets {result['total_assets']:,.2f} {equality} "
                 f"Equity + Liabilities {result['total_equity_and_liabilities']:,.2f}",
            text_color=status_color, font=ctk.CTkFont(weight="bold"),
        ).pack(anchor="w", pady=(8, 0))

    def _export_balance_sheet(self):
        path = self.exporter.export_balance_sheet()
        self._show_message(f"Report saved to:\n{path}")

    # -- Trial Balance ---------------------------------------------------------------

    def _render_trial_balance(self):
        self._header("Trial Balance", export_command=self._export_trial_balance)
        result = TrialBalance(self.db).generate()

        status_color = PASS_COLOR if result["is_balanced"] else FAIL_COLOR
        status_text = (
            f"Balanced — Total Debits {result['total_debit']:,.2f} = Total Credits {result['total_credit']:,.2f}"
            if result["is_balanced"] else
            f"OUT OF BALANCE by {result['difference']:,.2f} — "
            f"Total Debits {result['total_debit']:,.2f} vs Total Credits {result['total_credit']:,.2f}"
        )
        ctk.CTkLabel(
            self.content_container, text=status_text, text_color=status_color, font=ctk.CTkFont(weight="bold")
        ).pack(anchor="w", pady=(0, 8))

        columns = ("code", "description", "debit", "credit", "difference")
        tree = ttk.Treeview(self.content_container, columns=columns, show="headings", height=16)
        for col, text, width in [
            ("code", "Account Code", 100), ("description", "Description", 220),
            ("debit", "Debit", 110), ("credit", "Credit", 110), ("difference", "Difference", 110),
        ]:
            tree.heading(col, text=text)
            tree.column(col, width=width, anchor="w")
        for line in result["lines"]:
            tree.insert("", "end", values=(
                line["account_code"], line["description"],
                f"{line['debit']:,.2f}" if line["debit"] else "",
                f"{line['credit']:,.2f}" if line["credit"] else "",
                f"{line['difference']:,.2f}",
            ))
        tree.pack(fill="both", expand=True)

    def _export_trial_balance(self):
        path = self.exporter.export_trial_balance()
        self._show_message(f"Report saved to:\n{path}")

    # -- General Ledger (summary) ---------------------------------------------------

    def _render_general_ledger(self):
        self._header("General Ledger — Account Balances", export_command=self._export_general_ledger)
        ctk.CTkLabel(
            self.content_container,
            text="For full transaction-level detail with running balances, use the General Ledger screen.",
            text_color="gray",
        ).pack(anchor="w", pady=(0, 8))

        columns = ("code", "description", "debit", "credit", "balance")
        tree = ttk.Treeview(self.content_container, columns=columns, show="headings", height=16)
        for col, text, width in [
            ("code", "Account Code", 100), ("description", "Description", 240),
            ("debit", "Debit Total", 110), ("credit", "Credit Total", 110), ("balance", "Balance", 110),
        ]:
            tree.heading(col, text=text)
            tree.column(col, width=width, anchor="w")

        with self.db.connection() as connection:
            rows = connection.execute(
                """SELECT coa.account_code, coa.description, coa.normal_balance,
                          IFNULL(SUM(gl.debit), 0) AS total_debit, IFNULL(SUM(gl.credit), 0) AS total_credit
                   FROM chart_of_accounts coa
                   LEFT JOIN gl_transactions gl ON gl.account_id = coa.id
                   WHERE coa.is_active = 1
                   GROUP BY coa.id ORDER BY coa.account_code"""
            ).fetchall()
        for row in rows:
            balance = row["total_debit"] - row["total_credit"]
            if row["normal_balance"] == "Credit":
                balance = -balance
            tree.insert("", "end", values=(
                row["account_code"], row["description"],
                f"{row['total_debit']:,.2f}" if row["total_debit"] else "",
                f"{row['total_credit']:,.2f}" if row["total_credit"] else "",
                f"{balance:,.2f}",
            ))
        tree.pack(fill="both", expand=True)

    def _export_general_ledger(self):
        path = self.exporter.export_general_ledger()
        self._show_message(f"Report saved to:\n{path}")

    # -- VAT Report --------------------------------------------------------------

    def _render_vat_report(self):
        self._header("VAT Report", export_command=self._export_vat_report)

        filters = ctk.CTkFrame(self.content_container, fg_color="transparent")
        filters.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(filters, text="From:").pack(side="left", padx=(0, 4))
        self.vat_from_var = ctk.StringVar()
        ctk.CTkEntry(filters, width=110, textvariable=self.vat_from_var, placeholder_text="YYYY-MM-DD").pack(
            side="left", padx=(0, 12)
        )
        ctk.CTkLabel(filters, text="To:").pack(side="left", padx=(0, 4))
        self.vat_to_var = ctk.StringVar()
        ctk.CTkEntry(filters, width=110, textvariable=self.vat_to_var, placeholder_text="YYYY-MM-DD").pack(
            side="left", padx=(0, 12)
        )
        ctk.CTkLabel(filters, text="Financial Year:").pack(side="left", padx=(0, 4))
        self.vat_fy_var = ctk.StringVar()
        ctk.CTkEntry(filters, width=90, textvariable=self.vat_fy_var, placeholder_text="FY2027").pack(
            side="left", padx=(0, 12)
        )
        ctk.CTkLabel(filters, text="Period:").pack(side="left", padx=(0, 4))
        self.vat_period_var = ctk.StringVar()
        ctk.CTkEntry(filters, width=70, textvariable=self.vat_period_var, placeholder_text="P02").pack(
            side="left", padx=(0, 12)
        )
        ctk.CTkButton(filters, text="Apply", width=80, command=self._refresh_vat_report).pack(side="left")

        self.vat_result_frame = ctk.CTkFrame(self.content_container, fg_color="transparent")
        self.vat_result_frame.pack(fill="x")
        self._refresh_vat_report()

    def _refresh_vat_report(self):
        for widget in self.vat_result_frame.winfo_children():
            widget.destroy()
        result = VATEngine(self.db).generate_vat_report(
            date_from=self.vat_from_var.get().strip() or None,
            date_to=self.vat_to_var.get().strip() or None,
            financial_year=self.vat_fy_var.get().strip() or None,
            financial_period=self.vat_period_var.get().strip() or None,
        )
        self._line_table(self.vat_result_frame, [
            ("VAT Output", result["vat_output"]),
            ("VAT Input", result["vat_input"]),
            ("VAT Payable", result["vat_payable"]),
            ("VAT Receivable", result["vat_receivable"]),
            ("Net VAT", result["net_vat"]),
        ])

    def _export_vat_report(self):
        path = self.exporter.export_vat_report(
            date_from=self.vat_from_var.get().strip() or None,
            date_to=self.vat_to_var.get().strip() or None,
            financial_year=self.vat_fy_var.get().strip() or None,
            financial_period=self.vat_period_var.get().strip() or None,
        )
        self._show_message(f"Report saved to:\n{path}")

    # -- Bank Reconciliation ------------------------------------------------------

    def _render_bank_reconciliation(self):
        self._header("Bank Reconciliation", export_command=self._export_bank_reconciliation)

        reconciliation = BankReconciliation(self.db)
        summary = reconciliation.get_summary()

        self._line_table(self.content_container, [
            ("Bank GL Balance", summary["bank_gl_balance"]),
            ("Imported Bank Balance", summary["imported_bank_balance"]),
            ("Outstanding Deposits", summary["outstanding_deposits"]),
            ("Outstanding Payments", summary["outstanding_payments"]),
            ("Difference", summary["difference"]),
        ])
        status_color = PASS_COLOR if summary["is_reconciled"] else FAIL_COLOR
        ctk.CTkLabel(
            self.content_container, text="RECONCILED" if summary["is_reconciled"] else "NOT RECONCILED",
            text_color=status_color, font=ctk.CTkFont(weight="bold"),
        ).pack(anchor="w", pady=(0, 12))

        action_frame = ctk.CTkFrame(self.content_container, fg_color="transparent")
        action_frame.pack(fill="x", pady=(0, 8))
        ctk.CTkButton(action_frame, text="Reconcile All", command=self._reconcile_all).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            action_frame, text="Mark Reconciled", fg_color="gray30", command=lambda: self._toggle_reconcile(True)
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            action_frame, text="Unreconcile", fg_color="gray30", command=lambda: self._toggle_reconcile(False)
        ).pack(side="left")

        columns = ("date", "description", "amount", "balance", "reconciled")
        self.recon_tree = ttk.Treeview(self.content_container, columns=columns, show="headings", height=13)
        for col, text, width in [
            ("date", "Date", 90), ("description", "Description", 260), ("amount", "Amount", 100),
            ("balance", "Balance", 100), ("reconciled", "Reconciled", 90),
        ]:
            self.recon_tree.heading(col, text=text)
            self.recon_tree.column(col, width=width, anchor="w")
        self.recon_tree.pack(fill="both", expand=True)

        for row in reconciliation.list_transactions():
            self.recon_tree.insert(
                "", "end", iid=str(row["id"]),
                values=(
                    row["transaction_date"], row["description"], f"{row['amount']:,.2f}",
                    f"{row['balance']:,.2f}" if row["balance"] is not None else "",
                    "Yes" if row["is_reconciled"] else "No",
                ),
            )

    def _toggle_reconcile(self, reconciled):
        selection = self.recon_tree.selection()
        if not selection:
            return
        reconciliation = BankReconciliation(self.db)
        for iid in selection:
            if reconciled:
                reconciliation.mark_reconciled(int(iid))
            else:
                reconciliation.unreconcile(int(iid))
        self._show_report("bank_reconciliation")

    def _reconcile_all(self):
        count = BankReconciliation(self.db).reconcile_all()
        self._show_message(f"Reconciled {count} transaction(s).")
        self._show_report("bank_reconciliation")

    def _export_bank_reconciliation(self):
        path = self.exporter.export_bank_reconciliation()
        self._show_message(f"Report saved to:\n{path}")

    # -- Aged Debtors / Aged Creditors -----------------------------------------------

    def _render_aged_debtors(self):
        self._render_aged("Aged Debtors", AgedBalances(self.db).generate_aged_debtors(), "Customer", self._export_aged_debtors)

    def _render_aged_creditors(self):
        self._render_aged("Aged Creditors", AgedBalances(self.db).generate_aged_creditors(), "Supplier", self._export_aged_creditors)

    def _render_aged(self, title, result, party_label, export_command):
        self._header(title, export_command=export_command)

        columns = ("party", "current", "30", "60", "90", "120plus", "total")
        tree = ttk.Treeview(self.content_container, columns=columns, show="headings", height=14)
        headings = [
            ("party", party_label, 200), ("current", "Current", 90), ("30", "30 Days", 90),
            ("60", "60 Days", 90), ("90", "90 Days", 90), ("120plus", "120+", 90),
            ("total", "Outstanding Balance", 140),
        ]
        for col, text, width in headings:
            tree.heading(col, text=text)
            tree.column(col, width=width, anchor="w")

        for party_name, totals in sorted(result["by_party"].items()):
            tree.insert("", "end", values=(
                party_name, f"{totals['current']:,.2f}", f"{totals['30_days']:,.2f}",
                f"{totals['60_days']:,.2f}", f"{totals['90_days']:,.2f}",
                f"{totals['120_plus']:,.2f}", f"{totals['total']:,.2f}",
            ))
        tree.pack(fill="both", expand=True, pady=(0, 8))

        totals = result["totals"]
        ctk.CTkLabel(
            self.content_container,
            text=f"TOTAL   Current {totals['current']:,.2f}   30 Days {totals['30_days']:,.2f}   "
                 f"60 Days {totals['60_days']:,.2f}   90 Days {totals['90_days']:,.2f}   "
                 f"120+ {totals['120_plus']:,.2f}   Outstanding {totals['total']:,.2f}",
            font=ctk.CTkFont(weight="bold"),
        ).pack(anchor="w")

    def _export_aged_debtors(self):
        path = self.exporter.export_aged_debtors()
        self._show_message(f"Report saved to:\n{path}")

    def _export_aged_creditors(self):
        path = self.exporter.export_aged_creditors()
        self._show_message(f"Report saved to:\n{path}")

    # -- Balance Validation -----------------------------------------------------------

    def _render_balance_validation(self):
        self._header("Balance Validation", export_command=self._export_balance_validation)
        checks = BalanceValidation(self.db).run()

        for check in checks:
            row = ctk.CTkFrame(self.content_container, corner_radius=8, border_width=1)
            row.pack(fill="x", pady=4)
            color = PASS_COLOR if check["passed"] else FAIL_COLOR
            header_row = ctk.CTkFrame(row, fg_color="transparent")
            header_row.pack(fill="x", padx=12, pady=(8, 0))
            ctk.CTkLabel(header_row, text=check["check"], font=ctk.CTkFont(weight="bold")).pack(side="left")
            ctk.CTkLabel(
                header_row, text="PASS" if check["passed"] else "FAIL", text_color=color,
                font=ctk.CTkFont(weight="bold"),
            ).pack(side="right")
            ctk.CTkLabel(
                row, text=check["detail"], text_color="gray", wraplength=700, justify="left"
            ).pack(anchor="w", padx=12, pady=(0, 8))

    def _export_balance_validation(self):
        path = self.exporter.export_balance_validation()
        self._show_message(f"Report saved to:\n{path}")
