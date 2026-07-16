"""Manual review screen for customer/supplier matching.

The screen itself has no idea what "customer" or "supplier" means beyond a
label and which matcher facade is active — toggling modes just swaps in
CustomerMatcher or SupplierMatcher, both of which drive the exact same
generic engine (see matching/allocation_engine.py PartyMatcher).
"""

from tkinter import ttk

import customtkinter as ctk

from matching.confidence_engine import AUTO_MATCH_THRESHOLD, MANUAL_REVIEW_THRESHOLD
from matching.customer_matcher import CustomerMatcher
from matching.supplier_matcher import SupplierMatcher
from reports.excel_exporter import ExcelExporter

CONFIDENCE_COLORS = {"auto": "#3fa66c", "suggested": "#d9a441", "review": "#e05555"}

MODES = {
    "Customer Matching": {"key": "customer", "matcher": CustomerMatcher, "label": "Customer"},
    "Supplier Matching": {"key": "supplier", "matcher": SupplierMatcher, "label": "Supplier"},
}


def confidence_color(confidence):
    if confidence >= AUTO_MATCH_THRESHOLD:
        return CONFIDENCE_COLORS["auto"]
    if confidence >= MANUAL_REVIEW_THRESHOLD:
        return CONFIDENCE_COLORS["suggested"]
    return CONFIDENCE_COLORS["review"]


class PartySearchDialog(ctk.CTkToplevel):
    def __init__(self, master, parties, label="Customer"):
        super().__init__(master)
        self.title(f"Search {label}")
        self.geometry("420x420")
        self.parties = parties  # list[(id, name)]
        self.selected = None

        ctk.CTkLabel(self, text=f"Search for a {label.lower()}:").pack(padx=20, pady=(20, 6), anchor="w")
        self.search_var = ctk.StringVar()
        entry = ctk.CTkEntry(self, textvariable=self.search_var)
        entry.pack(padx=20, fill="x")
        entry.bind("<KeyRelease>", lambda event: self._refresh())

        self.listbox = ttk.Treeview(self, columns=("name",), show="headings", height=12)
        self.listbox.heading("name", text=label)
        self.listbox.pack(padx=20, pady=12, fill="both", expand=True)
        self.listbox.bind("<Double-1>", lambda event: self._select())

        button_frame = ctk.CTkFrame(self, fg_color="transparent")
        button_frame.pack(pady=(0, 20))
        ctk.CTkButton(button_frame, text="Cancel", fg_color="gray40", command=self._cancel).pack(side="left", padx=8)
        ctk.CTkButton(button_frame, text="Select", command=self._select).pack(side="left", padx=8)

        self._refresh()
        self.transient(master)
        self.grab_set()

    def _refresh(self):
        query = self.search_var.get().strip().lower()
        self.listbox.delete(*self.listbox.get_children())
        for party_id, name in self.parties:
            if not query or query in name.lower():
                self.listbox.insert("", "end", iid=str(party_id), values=(name,))

    def _select(self):
        selection = self.listbox.selection()
        if selection:
            party_id = int(selection[0])
            name = dict(self.parties)[party_id]
            self.selected = (party_id, name)
        self.destroy()

    def _cancel(self):
        self.selected = None
        self.destroy()

    def show(self):
        self.master.wait_window(self)
        return self.selected


class ManualAllocationDialog(ctk.CTkToplevel):
    """Used for both single manual allocation and receipt splitting."""

    def __init__(self, master, receipt, invoices, allow_multiple=False):
        super().__init__(master)
        self.title("Split Receipt" if allow_multiple else "Manual Allocation")
        self.geometry("640x480")
        self.receipt = receipt
        self.invoices = invoices
        self.allow_multiple = allow_multiple
        self.result = None
        self.entries = {}

        ctk.CTkLabel(
            self,
            text=f"Receipt: {receipt.transaction_date}   {receipt.description}   R{receipt.amount:,.2f}",
            font=ctk.CTkFont(weight="bold"),
        ).pack(padx=20, pady=(20, 10), anchor="w")

        scroll = ctk.CTkScrollableFrame(self, height=280)
        scroll.pack(padx=20, pady=10, fill="both", expand=True)

        header = ctk.CTkFrame(scroll, fg_color="transparent")
        header.pack(fill="x")
        for text, width in [("Invoice", 140), ("Date", 100), ("Amount", 90), ("Outstanding", 100), ("Allocate", 90)]:
            ctk.CTkLabel(header, text=text, width=width, font=ctk.CTkFont(weight="bold")).pack(side="left")

        for invoice in invoices:
            row = ctk.CTkFrame(scroll, fg_color="transparent")
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text=invoice.number, width=140, anchor="w").pack(side="left")
            ctk.CTkLabel(row, text=invoice.invoice_date or "", width=100, anchor="w").pack(side="left")
            ctk.CTkLabel(row, text=f"{invoice.amount:,.2f}", width=90, anchor="w").pack(side="left")
            ctk.CTkLabel(row, text=f"{invoice.outstanding:,.2f}", width=100, anchor="w").pack(side="left")
            var = ctk.StringVar(value="")
            ctk.CTkEntry(row, width=90, textvariable=var).pack(side="left")
            self.entries[invoice.id] = var

        self.error_label = ctk.CTkLabel(self, text="", text_color=CONFIDENCE_COLORS["review"])
        self.error_label.pack(padx=20, anchor="w")

        button_frame = ctk.CTkFrame(self, fg_color="transparent")
        button_frame.pack(pady=(0, 20))
        ctk.CTkButton(button_frame, text="Cancel", fg_color="gray40", command=self._cancel).pack(side="left", padx=8)
        ctk.CTkButton(button_frame, text="Confirm", command=self._confirm).pack(side="left", padx=8)

        self.transient(master)
        self.grab_set()

    def _confirm(self):
        splits = []
        for invoice in self.invoices:
            text = self.entries[invoice.id].get().strip()
            if not text:
                continue
            try:
                amount = float(text)
            except ValueError:
                self.error_label.configure(text=f"Invalid amount for {invoice.number}")
                return
            if amount <= 0:
                continue
            if amount > invoice.outstanding + 0.005:
                self.error_label.configure(text=f"Amount exceeds outstanding balance for {invoice.number}")
                return
            splits.append((invoice.id, amount))

        if not splits:
            self.error_label.configure(text="Enter at least one allocation amount")
            return
        if not self.allow_multiple and len(splits) > 1:
            self.error_label.configure(text="Select only one invoice for manual allocation")
            return
        total = sum(amount for _, amount in splits)
        if total > self.receipt.amount + 0.005:
            self.error_label.configure(text="Total allocated exceeds receipt amount")
            return

        self.result = splits
        self.destroy()

    def _cancel(self):
        self.result = None
        self.destroy()

    def show(self):
        self.master.wait_window(self)
        return self.result


class MatchingScreen(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.mode = "customer"
        self.matcher = CustomerMatcher()
        self.results = []
        self.selected_receipt_id = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self._build_header()
        self._build_summary()
        self._build_main_area()

        self.refresh(run_matching=True)

    @property
    def party_label(self):
        return "Customer" if self.mode == "customer" else "Supplier"

    # -- layout ---------------------------------------------------------------

    def _build_header(self):
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(24, 8))
        ctk.CTkLabel(header, text="Matching", font=ctk.CTkFont(size=22, weight="bold")).pack(side="left")

        self.mode_var = ctk.StringVar(value="Customer Matching")
        ctk.CTkSegmentedButton(
            header, values=list(MODES.keys()), variable=self.mode_var, command=self._on_mode_change,
        ).pack(side="left", padx=20)

        ctk.CTkButton(header, text="Re-run Matching", command=lambda: self.refresh(run_matching=True)).pack(side="right")
        self.export_button = ctk.CTkButton(
            header, text="Export Customer Allocation Report", fg_color="gray30", command=self._export_report
        )
        self.export_button.pack(side="right", padx=(0, 8))

    def _build_summary(self):
        self.summary_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.summary_frame.grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 8))

    def _render_summary(self, summary):
        for widget in self.summary_frame.winfo_children():
            widget.destroy()

        def tile(label, value):
            frame = ctk.CTkFrame(self.summary_frame, corner_radius=10, border_width=1)
            frame.pack(side="left", padx=(0, 8), fill="both", expand=True)
            ctk.CTkLabel(frame, text=str(value), font=ctk.CTkFont(size=20, weight="bold")).pack(pady=(12, 0))
            ctk.CTkLabel(frame, text=label, text_color="gray").pack(pady=(0, 12))

        tile("Total Receipts", summary.total_receipts)
        tile("Automatically Matched", summary.auto_matched)
        tile("Manual Review Required", summary.manual_review_required)
        tile("Unmatched", summary.unmatched)
        tile("Average Confidence", summary.average_confidence)

    def _build_main_area(self):
        main = ctk.CTkFrame(self, fg_color="transparent")
        main.grid(row=2, column=0, sticky="nsew", padx=24, pady=(0, 24))
        main.grid_columnconfigure(0, weight=1)
        main.grid_columnconfigure(1, weight=1)
        main.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(main)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        self.receipt_list_label = ctk.CTkLabel(
            left, text="Unmatched Bank Receipts", font=ctk.CTkFont(weight="bold")
        )
        self.receipt_list_label.pack(anchor="w", padx=12, pady=(12, 4))

        self.receipt_tree = ttk.Treeview(
            left, columns=("date", "description", "amount", "confidence"), show="headings", height=16
        )
        for col, text, width in [
            ("date", "Date", 90), ("description", "Description", 220),
            ("amount", "Amount", 90), ("confidence", "Suggestion", 90),
        ]:
            self.receipt_tree.heading(col, text=text)
            self.receipt_tree.column(col, width=width, anchor="w")
        self.receipt_tree.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.receipt_tree.bind("<<TreeviewSelect>>", self._on_select_receipt)

        right = ctk.CTkFrame(main)
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        self.detail_container = ctk.CTkFrame(right, fg_color="transparent")
        self.detail_container.pack(fill="both", expand=True, padx=12, pady=12)

    # -- mode toggle ------------------------------------------------------------

    def _on_mode_change(self, value):
        config = MODES[value]
        self.mode = config["key"]
        self.matcher = config["matcher"]()
        self.receipt_list_label.configure(
            text=f"Unmatched Bank {'Receipts' if self.mode == 'customer' else 'Payments'}"
        )
        self.export_button.configure(text=f"Export {self.party_label} Allocation Report")
        self.refresh(run_matching=True)

    # -- data flow ------------------------------------------------------------

    def refresh(self, run_matching=False):
        if run_matching:
            summary = self.matcher.run_auto_matching()
        else:
            summary = self.matcher.preview_summary()
        self._render_summary(summary)

        self.results = self.matcher.get_review_queue()
        self._render_receipt_list()

        if self.results:
            self.selected_receipt_id = self.results[0].receipt.id
            self.receipt_tree.selection_set(str(self.selected_receipt_id))
        else:
            self.selected_receipt_id = None
        self._render_detail()

    def _render_receipt_list(self):
        self.receipt_tree.delete(*self.receipt_tree.get_children())
        for result in self.results:
            confidence_text = str(result.candidate.confidence) if result.candidate else "-"
            self.receipt_tree.insert(
                "", "end", iid=str(result.receipt.id),
                values=(result.receipt.transaction_date, result.receipt.description,
                        f"{result.receipt.amount:,.2f}", confidence_text),
            )

    def _on_select_receipt(self, event):
        selection = self.receipt_tree.selection()
        if not selection:
            return
        self.selected_receipt_id = int(selection[0])
        self._render_detail()

    def _current_result(self):
        for result in self.results:
            if result.receipt.id == self.selected_receipt_id:
                return result
        return None

    # -- detail panel ------------------------------------------------------

    def _render_detail(self):
        for widget in self.detail_container.winfo_children():
            widget.destroy()

        result = self._current_result()
        if not result:
            ctk.CTkLabel(
                self.detail_container, text="No unmatched receipts remaining.", text_color="gray"
            ).pack(anchor="w")
            return

        receipt = result.receipt
        candidate = result.candidate

        ctk.CTkLabel(
            self.detail_container, text="Suggested Match", font=ctk.CTkFont(size=16, weight="bold")
        ).pack(anchor="w")
        ctk.CTkLabel(
            self.detail_container,
            text=f"{receipt.transaction_date}   {receipt.description}   R{receipt.amount:,.2f}",
            text_color="gray", wraplength=380, justify="left",
        ).pack(anchor="w", pady=(4, 12))

        if candidate:
            ctk.CTkLabel(
                self.detail_container, text=f"Confidence: {candidate.confidence}%  ({candidate.rule})",
                text_color=confidence_color(candidate.confidence), font=ctk.CTkFont(weight="bold"),
            ).pack(anchor="w")
            if candidate.party_name:
                ctk.CTkLabel(self.detail_container, text=f"{self.party_label}: {candidate.party_name}").pack(anchor="w", pady=(4, 0))
            if candidate.notes:
                ctk.CTkLabel(
                    self.detail_container, text=candidate.notes, text_color="gray", wraplength=380, justify="left"
                ).pack(anchor="w", pady=(2, 8))

            if candidate.invoices:
                table = ttk.Treeview(
                    self.detail_container, columns=("invoice", "date", "amount", "outstanding", "alloc"),
                    show="headings", height=min(6, len(candidate.invoices)),
                )
                for col, text in [
                    ("invoice", "Invoice"), ("date", "Date"), ("amount", "Amount"),
                    ("outstanding", "Outstanding"), ("alloc", "Allocated"),
                ]:
                    table.heading(col, text=text)
                    table.column(col, width=90, anchor="w")
                for invoice, amount in zip(candidate.invoices, candidate.allocations):
                    table.insert(
                        "", "end",
                        values=(invoice.number, invoice.invoice_date, f"{invoice.amount:,.2f}",
                                f"{invoice.outstanding:,.2f}", f"{amount:,.2f}"),
                    )
                table.pack(fill="x", pady=(0, 12))
            else:
                ctk.CTkLabel(
                    self.detail_container,
                    text=f"No open invoices — will be recorded as a {self.party_label.lower()} deposit.",
                    text_color="gray",
                ).pack(anchor="w", pady=(0, 12))

            action_frame = ctk.CTkFrame(self.detail_container, fg_color="transparent")
            action_frame.pack(anchor="w", pady=(0, 12))
            ctk.CTkButton(action_frame, text="Accept Match", command=self._accept).pack(side="left", padx=(0, 8))
            ctk.CTkButton(action_frame, text="Reject Match", fg_color="gray40", command=self._reject).pack(side="left", padx=(0, 8))
        else:
            ctk.CTkLabel(
                self.detail_container, text="No automatic suggestion found for this receipt.", text_color="gray"
            ).pack(anchor="w", pady=(0, 12))

        secondary_frame = ctk.CTkFrame(self.detail_container, fg_color="transparent")
        secondary_frame.pack(anchor="w", pady=(0, 12))
        ctk.CTkButton(
            secondary_frame, text=f"Search {self.party_label}", fg_color="gray30", command=self._search_party
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            secondary_frame, text="Manual Allocation", fg_color="gray30",
            command=lambda: self._manual_allocation(split=False),
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            secondary_frame, text="Split Receipt", fg_color="gray30",
            command=lambda: self._manual_allocation(split=True),
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(self.detail_container, text="Next", command=self._next).pack(anchor="w")

    # -- actions ------------------------------------------------------------

    def _accept(self):
        result = self._current_result()
        if result and result.candidate:
            self.matcher.accept_suggestion(result.receipt.id, result.candidate)
        self.refresh()

    def _reject(self):
        self._next()

    def _next(self):
        ids = [r.receipt.id for r in self.results]
        if self.selected_receipt_id in ids:
            next_index = ids.index(self.selected_receipt_id) + 1
            if next_index < len(ids):
                self.selected_receipt_id = ids[next_index]
                self.receipt_tree.selection_set(str(self.selected_receipt_id))
        self._render_detail()

    def _search_party(self):
        parties = self.matcher.list_parties()
        dialog = PartySearchDialog(self, parties, label=self.party_label)
        party = dialog.show()
        if party:
            self._open_manual_allocation(party, split=False)

    def _manual_allocation(self, split):
        result = self._current_result()
        if result and result.candidate and result.candidate.party_id:
            party = (result.candidate.party_id, result.candidate.party_name)
            self._open_manual_allocation(party, split=split)
        else:
            parties = self.matcher.list_parties()
            dialog = PartySearchDialog(self, parties, label=self.party_label)
            party = dialog.show()
            if party:
                self._open_manual_allocation(party, split=split)

    def _open_manual_allocation(self, party, split):
        result = self._current_result()
        if not result:
            return
        invoices = self.matcher.get_open_invoices_for_party(party[0])
        if not invoices:
            self._show_message(f"{party[1]} has no open invoices.")
            return
        dialog = ManualAllocationDialog(self, result.receipt, invoices, allow_multiple=split)
        splits = dialog.show()
        if not splits:
            return
        if split:
            self.matcher.split_receipt(result.receipt.id, splits)
        else:
            invoice_id, amount = splits[0]
            self.matcher.manual_allocate(result.receipt.id, invoice_id, amount)
        self.refresh()

    def _show_message(self, message):
        top = ctk.CTkToplevel(self)
        top.title("Notice")
        top.geometry("360x140")
        top.transient(self)
        top.grab_set()
        ctk.CTkLabel(top, text=message, wraplength=320, justify="left").pack(padx=20, pady=20)
        ctk.CTkButton(top, text="OK", command=top.destroy).pack(pady=(0, 20))

    def _export_report(self):
        exporter = ExcelExporter()
        if self.mode == "customer":
            path = exporter.export_customer_allocation_report()
        else:
            path = exporter.export_supplier_allocation_report()
        self._show_message(f"Report saved to:\n{path}")
