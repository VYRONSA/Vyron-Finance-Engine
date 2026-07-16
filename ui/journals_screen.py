"""Journal Review screen: listing, detail, approve/reject/delete, and
manual journal entry (Manual Journal / Opening Balance)."""

from tkinter import ttk

import customtkinter as ctk

from accounting.journal_builder import build as build_journal
from accounting.journal_engine import APPROVED, DRAFT, JournalEngine, JournalValidationError, POSTED, REJECTED
from accounting.posting_engine import PostingEngine, PostingError
from database.database import Database
from reports.excel_exporter import ExcelExporter

STATUS_COLORS = {
    DRAFT: "#d9a441", APPROVED: "#3fa66c", POSTED: "#4a90d9", REJECTED: "#e05555",
}


class ManualJournalDialog(ctk.CTkToplevel):
    def __init__(self, master, accounts):
        super().__init__(master)
        self.title("New Journal")
        self.geometry("680x580")
        self.accounts = accounts  # list[(code, description)]
        self.account_labels = [f"{code} - {description}" for code, description in accounts]
        self.result = None
        self.row_widgets = []

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=20, pady=(20, 10))

        ctk.CTkLabel(top, text="Journal Type:").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=4)
        self.type_var = ctk.StringVar(value="Manual Journal")
        ctk.CTkOptionMenu(top, values=["Manual Journal", "Opening Balance"], variable=self.type_var).grid(
            row=0, column=1, sticky="w", pady=4
        )

        ctk.CTkLabel(top, text="Date (YYYY-MM-DD):").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=4)
        self.date_var = ctk.StringVar()
        ctk.CTkEntry(top, textvariable=self.date_var, width=140).grid(row=1, column=1, sticky="w", pady=4)

        ctk.CTkLabel(top, text="Description:").grid(row=2, column=0, sticky="w", padx=(0, 8), pady=4)
        self.description_var = ctk.StringVar()
        ctk.CTkEntry(top, textvariable=self.description_var, width=340).grid(row=2, column=1, sticky="w", pady=4)

        self.lines_frame = ctk.CTkScrollableFrame(self, height=240)
        self.lines_frame.pack(fill="both", expand=True, padx=20, pady=10)

        header = ctk.CTkFrame(self.lines_frame, fg_color="transparent")
        header.pack(fill="x")
        for text, width in [("Account", 280), ("Debit", 90), ("Credit", 90)]:
            ctk.CTkLabel(header, text=text, width=width, font=ctk.CTkFont(weight="bold")).pack(side="left")

        self._add_line()
        self._add_line()

        ctk.CTkButton(self, text="+ Add Line", fg_color="gray30", width=100, command=self._add_line).pack(
            anchor="w", padx=20
        )

        self.error_label = ctk.CTkLabel(self, text="", text_color=STATUS_COLORS[REJECTED])
        self.error_label.pack(anchor="w", padx=20, pady=(8, 0))

        button_frame = ctk.CTkFrame(self, fg_color="transparent")
        button_frame.pack(pady=(10, 20))
        ctk.CTkButton(button_frame, text="Cancel", fg_color="gray40", command=self._cancel).pack(side="left", padx=8)
        ctk.CTkButton(button_frame, text="Save as Draft", command=self._save).pack(side="left", padx=8)

        self.transient(master)
        self.grab_set()

    def _add_line(self):
        row = ctk.CTkFrame(self.lines_frame, fg_color="transparent")
        row.pack(fill="x", pady=2)
        account_var = ctk.StringVar(value=self.account_labels[0] if self.account_labels else "")
        ctk.CTkOptionMenu(row, values=self.account_labels, variable=account_var, width=280).pack(side="left")
        debit_var = ctk.StringVar()
        ctk.CTkEntry(row, width=90, textvariable=debit_var).pack(side="left", padx=4)
        credit_var = ctk.StringVar()
        ctk.CTkEntry(row, width=90, textvariable=credit_var).pack(side="left", padx=4)
        ctk.CTkButton(
            row, text="x", width=28, fg_color="gray30", command=lambda: self._remove_line(row)
        ).pack(side="left", padx=4)
        self.row_widgets.append((row, account_var, debit_var, credit_var))

    def _remove_line(self, row):
        self.row_widgets = [entry for entry in self.row_widgets if entry[0] is not row]
        row.destroy()

    def _collect_lines(self):
        lines = []
        for _, account_var, debit_var, credit_var in self.row_widgets:
            label = account_var.get()
            code = label.split(" - ")[0] if label else None
            debit_text = debit_var.get().strip()
            credit_text = credit_var.get().strip()
            debit = float(debit_text) if debit_text else 0.0
            credit = float(credit_text) if credit_text else 0.0
            if debit == 0 and credit == 0:
                continue
            lines.append({
                "account_code": code, "debit": debit, "credit": credit,
                "description": self.description_var.get(),
            })
        return lines

    def _save(self):
        try:
            lines = self._collect_lines()
        except ValueError:
            self.error_label.configure(text="Debit/Credit amounts must be numbers")
            return

        self.result = {
            "journal_type": self.type_var.get(),
            "journal_date": self.date_var.get().strip(),
            "description": self.description_var.get().strip(),
            "lines": lines,
        }
        self.destroy()

    def _cancel(self):
        self.result = None
        self.destroy()

    def show(self):
        self.master.wait_window(self)
        return self.result


class JournalsScreen(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.db = Database()
        self.engine = JournalEngine(self.db)
        self.posting_engine = PostingEngine(self.db)
        self.journals = []
        self.selected_journal_id = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self._build_header()
        self._build_list()
        self._build_detail()

        self.refresh()

    # -- layout ---------------------------------------------------------------

    def _build_header(self):
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(24, 8))
        ctk.CTkLabel(header, text="Journals", font=ctk.CTkFont(size=22, weight="bold")).pack(side="left")

        ctk.CTkButton(header, text="Post Approved Journals", command=self._post_approved).pack(side="right")
        ctk.CTkButton(header, text="Generate Journals", fg_color="gray30", command=self._generate).pack(side="right", padx=8)
        ctk.CTkButton(
            header, text="New Manual Journal", fg_color="gray30", command=self._new_manual_journal
        ).pack(side="right", padx=8)
        ctk.CTkButton(
            header, text="Export Journal Listing", fg_color="gray30", command=self._export_listing
        ).pack(side="right", padx=8)

    def _build_list(self):
        frame = ctk.CTkFrame(self)
        frame.grid(row=1, column=0, sticky="nsew", padx=24, pady=(0, 8))
        ctk.CTkLabel(frame, text="Journal Listing", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=12, pady=(12, 4))

        columns = ("number", "date", "description", "reference", "debit", "credit", "status")
        self.journal_tree = ttk.Treeview(frame, columns=columns, show="headings", height=9)
        headings = [
            ("number", "Journal No.", 90), ("date", "Date", 90), ("description", "Description", 240),
            ("reference", "Reference", 100), ("debit", "Debit Total", 100),
            ("credit", "Credit Total", 100), ("status", "Status", 90),
        ]
        for col, text, width in headings:
            self.journal_tree.heading(col, text=text)
            self.journal_tree.column(col, width=width, anchor="w")
        self.journal_tree.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.journal_tree.bind("<<TreeviewSelect>>", self._on_select_journal)

    def _build_detail(self):
        frame = ctk.CTkFrame(self)
        frame.grid(row=2, column=0, sticky="nsew", padx=24, pady=(0, 24))
        self.detail_container = ctk.CTkFrame(frame, fg_color="transparent")
        self.detail_container.pack(fill="both", expand=True, padx=12, pady=12)

    # -- data flow ------------------------------------------------------------

    def refresh(self):
        self.journals = self.engine.list_journals()
        self._render_list()

        ids = [journal["id"] for journal in self.journals]
        if self.selected_journal_id not in ids:
            self.selected_journal_id = ids[0] if ids else None
        if self.selected_journal_id:
            self.journal_tree.selection_set(str(self.selected_journal_id))
        self._render_detail()

    def _render_list(self):
        self.journal_tree.delete(*self.journal_tree.get_children())
        for journal in self.journals:
            self.journal_tree.insert(
                "", "end", iid=str(journal["id"]),
                values=(
                    journal["journal_number"], journal["journal_date"], journal["description"] or "",
                    journal["reference"] or "", f"{journal['total_debit']:,.2f}",
                    f"{journal['total_credit']:,.2f}", journal["status"],
                ),
            )

    def _on_select_journal(self, event):
        selection = self.journal_tree.selection()
        if not selection:
            return
        self.selected_journal_id = int(selection[0])
        self._render_detail()

    # -- detail panel ------------------------------------------------------

    def _render_detail(self):
        for widget in self.detail_container.winfo_children():
            widget.destroy()

        if not self.selected_journal_id:
            ctk.CTkLabel(self.detail_container, text="No journals yet.", text_color="gray").pack(anchor="w")
            return

        journal = self.engine.get_journal(self.selected_journal_id)
        lines = self.engine.get_journal_lines(self.selected_journal_id)
        if not journal:
            return

        header = ctk.CTkFrame(self.detail_container, fg_color="transparent")
        header.pack(fill="x")
        ctk.CTkLabel(
            header, text=f"{journal['journal_number']}  —  {journal['journal_type']}",
            font=ctk.CTkFont(size=16, weight="bold"),
        ).pack(side="left")
        ctk.CTkLabel(
            header, text=journal["status"], text_color=STATUS_COLORS.get(journal["status"], "gray"),
            font=ctk.CTkFont(weight="bold"),
        ).pack(side="right")

        table = ttk.Treeview(
            self.detail_container, columns=("account", "description", "debit", "credit"),
            show="headings", height=6,
        )
        for col, text, width in [
            ("account", "Account", 220), ("description", "Description", 260),
            ("debit", "Debit", 100), ("credit", "Credit", 100),
        ]:
            table.heading(col, text=text)
            table.column(col, width=width, anchor="w")
        for line in lines:
            account_label = f"{line['account_code']} - {line['account_description'] or ''}"
            table.insert(
                "", "end",
                values=(
                    account_label, line["description"] or "",
                    f"{line['debit']:,.2f}" if line["debit"] else "",
                    f"{line['credit']:,.2f}" if line["credit"] else "",
                ),
            )
        table.pack(fill="x", pady=(8, 12))

        action_frame = ctk.CTkFrame(self.detail_container, fg_color="transparent")
        action_frame.pack(anchor="w")

        status = journal["status"]

        approve_btn = ctk.CTkButton(action_frame, text="Approve", command=self._approve)
        approve_btn.pack(side="left", padx=(0, 8))
        approve_btn.configure(state="normal" if status == DRAFT else "disabled")

        reject_btn = ctk.CTkButton(action_frame, text="Reject", fg_color="gray40", command=self._reject)
        reject_btn.pack(side="left", padx=(0, 8))
        reject_btn.configure(state="normal" if status == DRAFT else "disabled")

        delete_btn = ctk.CTkButton(action_frame, text="Delete", fg_color="#8a3030", command=self._delete)
        delete_btn.pack(side="left", padx=(0, 8))
        delete_btn.configure(state="normal" if status in (DRAFT, REJECTED) else "disabled")

        reverse_btn = ctk.CTkButton(action_frame, text="Reverse", fg_color="#8a5a20", command=self._reverse)
        reverse_btn.pack(side="left", padx=(0, 8))
        reverse_btn.configure(state="normal" if status == POSTED else "disabled")

        ctk.CTkButton(
            action_frame, text="Export Journal Detail", fg_color="gray30", command=self._export_detail
        ).pack(side="left")

    # -- actions ------------------------------------------------------------

    def _approve(self):
        self._run_action(lambda: self.engine.approve(self.selected_journal_id))

    def _reject(self):
        self._run_action(lambda: self.engine.reject(self.selected_journal_id))

    def _delete(self):
        journal_id = self.selected_journal_id
        self.selected_journal_id = None
        self._run_action(lambda: self.engine.delete(journal_id))

    def _run_action(self, action):
        try:
            action()
        except ValueError as exc:
            self._show_message(str(exc))
        self.refresh()

    def _post_approved(self):
        result = self.posting_engine.post_approved_journals()
        if result["journal_count"] == 0:
            self._show_message("No approved journals to post.")
        else:
            self._show_message(
                f"Posted batch {result['batch_number']}\n"
                f"Journals posted: {result['journal_count']}\n"
                f"GL transactions created: {result['transaction_count']}"
            )
        self.refresh()

    def _reverse(self):
        try:
            reversal_id = self.posting_engine.reverse_journal(self.selected_journal_id)
            reversal = self.engine.get_journal(reversal_id)
            self._show_message(f"Created and posted reversal {reversal['journal_number']}")
        except PostingError as exc:
            self._show_message(str(exc))
        self.refresh()

    def _generate(self):
        counts = self.engine.generate_pending_journals()
        total = sum(counts.values())
        detail = "\n".join(f"{journal_type}: {count}" for journal_type, count in counts.items() if count)
        self._show_message(f"Generated {total} journal(s).\n\n{detail or 'Nothing new to journal.'}")
        self.refresh()

    def _new_manual_journal(self):
        with self.db.connection() as connection:
            accounts = [
                (row["account_code"], row["description"]) for row in connection.execute(
                    "SELECT account_code, description FROM chart_of_accounts WHERE is_active = 1 ORDER BY account_code"
                ).fetchall()
            ]

        dialog = ManualJournalDialog(self, accounts)
        result = dialog.show()
        if not result:
            return

        try:
            draft = build_journal(
                journal_type=result["journal_type"], journal_date=result["journal_date"],
                description=result["description"], lines=result["lines"],
            )
            self.engine.create_journal(draft)
        except (JournalValidationError, ValueError) as exc:
            message = "\n".join(exc.errors) if isinstance(exc, JournalValidationError) else str(exc)
            self._show_message("Could not save journal:\n" + message)
            return

        self.refresh()

    def _export_listing(self):
        exporter = ExcelExporter(self.db)
        path = exporter.export_journal_listing()
        self._show_message(f"Report saved to:\n{path}")

    def _export_detail(self):
        if not self.selected_journal_id:
            return
        exporter = ExcelExporter(self.db)
        path = exporter.export_journal_detail(self.selected_journal_id)
        self._show_message(f"Report saved to:\n{path}")

    def _show_message(self, message):
        top = ctk.CTkToplevel(self)
        top.title("Notice")
        top.geometry("420x220")
        top.transient(self)
        top.grab_set()
        ctk.CTkLabel(top, text=message, wraplength=380, justify="left").pack(padx=20, pady=20)
        ctk.CTkButton(top, text="OK", command=top.destroy).pack(pady=(0, 20))
