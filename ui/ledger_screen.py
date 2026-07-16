"""General Ledger screen — select an account and date range, view all
posted transactions with a running balance."""

from tkinter import ttk

import customtkinter as ctk

from accounting.general_ledger import GeneralLedger
from database.database import Database
from reports.excel_exporter import ExcelExporter


class LedgerScreen(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.db = Database()
        self.ledger = GeneralLedger(self.db)
        self.accounts = []
        self.account_labels = []

        self._build_header()
        self._build_filters()
        self._build_table()

        self._reload_accounts()

    # -- layout ---------------------------------------------------------------

    def _build_header(self):
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=24, pady=(24, 8))
        ctk.CTkLabel(header, text="General Ledger", font=ctk.CTkFont(size=22, weight="bold")).pack(side="left")
        ctk.CTkButton(header, text="Refresh Ledger", command=self._load).pack(side="right")
        ctk.CTkButton(
            header, text="Export General Ledger", fg_color="gray30", command=self._export
        ).pack(side="right", padx=8)

    def _build_filters(self):
        filters = ctk.CTkFrame(self, fg_color="transparent")
        filters.pack(fill="x", padx=24, pady=(0, 8))

        ctk.CTkLabel(filters, text="Account:").pack(side="left", padx=(0, 8))
        self.account_var = ctk.StringVar()
        self.account_menu = ctk.CTkOptionMenu(filters, values=[""], variable=self.account_var, width=280)
        self.account_menu.pack(side="left", padx=(0, 16))

        ctk.CTkLabel(filters, text="From:").pack(side="left", padx=(0, 4))
        self.date_from_var = ctk.StringVar()
        ctk.CTkEntry(filters, width=110, textvariable=self.date_from_var, placeholder_text="YYYY-MM-DD").pack(
            side="left", padx=(0, 12)
        )

        ctk.CTkLabel(filters, text="To:").pack(side="left", padx=(0, 4))
        self.date_to_var = ctk.StringVar()
        ctk.CTkEntry(filters, width=110, textvariable=self.date_to_var, placeholder_text="YYYY-MM-DD").pack(
            side="left", padx=(0, 12)
        )

        ctk.CTkButton(filters, text="Apply", width=80, command=self._load).pack(side="left")

        self.balance_label = ctk.CTkLabel(self, text="", font=ctk.CTkFont(weight="bold"))
        self.balance_label.pack(anchor="w", padx=24, pady=(0, 4))

    def _build_table(self):
        frame = ctk.CTkFrame(self)
        frame.pack(fill="both", expand=True, padx=24, pady=(0, 24))

        columns = ("date", "journal_ref", "source_ref", "description", "debit", "credit", "balance")
        self.tree = ttk.Treeview(frame, columns=columns, show="headings", height=18)
        headings = [
            ("date", "Date", 90), ("journal_ref", "Journal Reference", 120),
            ("source_ref", "Source Reference", 130), ("description", "Description", 260),
            ("debit", "Debit", 100), ("credit", "Credit", 100), ("balance", "Balance", 110),
        ]
        for col, text, width in headings:
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width, anchor="w")
        self.tree.pack(fill="both", expand=True, padx=12, pady=12)

    # -- data flow ------------------------------------------------------------

    def _reload_accounts(self):
        self.accounts = self.ledger.list_accounts()
        self.account_labels = [f"{a['account_code']} - {a['description']}" for a in self.accounts]
        if self.account_labels:
            self.account_menu.configure(values=self.account_labels)
            self.account_var.set(self.account_labels[0])
            self._load()

    def _selected_account(self):
        if not self.account_labels:
            return None
        label = self.account_var.get()
        if label not in self.account_labels:
            return None
        return self.accounts[self.account_labels.index(label)]

    def _load(self):
        self.tree.delete(*self.tree.get_children())
        account = self._selected_account()
        if not account:
            self.balance_label.configure(text="")
            return

        rows = self.ledger.get_account_transactions(
            account["id"],
            date_from=self.date_from_var.get().strip() or None,
            date_to=self.date_to_var.get().strip() or None,
        )
        for row in rows:
            self.tree.insert(
                "", "end",
                values=(
                    row["posting_date"], row["journal_number"], row["reference"] or "",
                    row["description"] or "",
                    f"{row['debit']:,.2f}" if row["debit"] else "",
                    f"{row['credit']:,.2f}" if row["credit"] else "",
                    f"{row['running_balance']:,.2f}",
                ),
            )

        closing_balance = rows[-1]["running_balance"] if rows else 0.0
        self.balance_label.configure(
            text=f"{account['account_code']} - {account['description']}   |   "
                 f"{len(rows)} transaction(s)   |   Closing Balance: {closing_balance:,.2f}"
        )

    def _export(self):
        exporter = ExcelExporter(self.db)
        path = exporter.export_general_ledger()
        self._show_message(f"Report saved to:\n{path}")

    def _show_message(self, message):
        top = ctk.CTkToplevel(self)
        top.title("Notice")
        top.geometry("400x180")
        top.transient(self)
        top.grab_set()
        ctk.CTkLabel(top, text=message, wraplength=360, justify="left").pack(padx=20, pady=20)
        ctk.CTkButton(top, text="OK", command=top.destroy).pack(pady=(0, 20))
