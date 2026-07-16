"""Imports screen: tile picker, file/worksheet selection, preview, import, results."""

from pathlib import Path
from tkinter import filedialog, ttk

import customtkinter as ctk

from importer.bank_importer import BankImporter
from importer.customer_creditnote_importer import CustomerCreditNoteImporter
from importer.customer_invoice_importer import CustomerInvoiceImporter
from importer.supplier_invoice_importer import SupplierInvoiceImporter

IMPORT_TILES = [
    ("Import Bank Statements", "Bank statement transactions exported from your bank.", BankImporter),
    ("Import Customer Invoices", "Sales invoices raised to customers (e.g. Xero export).", CustomerInvoiceImporter),
    ("Import Customer Credit Notes", "Credit notes issued to customers.", CustomerCreditNoteImporter),
    ("Import Supplier Invoices", "Purchase invoices received from suppliers.", SupplierInvoiceImporter),
]

STATUS_COLORS = {
    "success": "#3fa66c",
    "completed_with_errors": "#d9a441",
    "failed": "#e05555",
}


class WorksheetDialog(ctk.CTkToplevel):
    def __init__(self, master, sheets):
        super().__init__(master)
        self.title("Select Worksheet")
        self.geometry("380x180")
        self.resizable(False, False)
        self.selected = None

        ctk.CTkLabel(
            self,
            text="This workbook has multiple worksheets.\nSelect the one to import:",
            justify="left",
        ).pack(padx=20, pady=(20, 10), anchor="w")

        self.option_var = ctk.StringVar(value=sheets[0])
        ctk.CTkOptionMenu(self, values=sheets, variable=self.option_var).pack(padx=20, pady=10, fill="x")

        button_frame = ctk.CTkFrame(self, fg_color="transparent")
        button_frame.pack(pady=(10, 20))
        ctk.CTkButton(button_frame, text="Cancel", fg_color="gray40", command=self._cancel).pack(side="left", padx=8)
        ctk.CTkButton(button_frame, text="OK", command=self._ok).pack(side="left", padx=8)

        self.transient(master)
        self.grab_set()

    def _ok(self):
        self.selected = self.option_var.get()
        self.destroy()

    def _cancel(self):
        self.selected = None
        self.destroy()

    def show(self):
        self.master.wait_window(self)
        return self.selected


class ImportScreen(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.container = ctk.CTkFrame(self, fg_color="transparent")
        self.container.grid(row=0, column=0, sticky="nsew")

        self._show_tiles()

    def _clear(self):
        for widget in self.container.winfo_children():
            widget.destroy()

    # -- Step: tile picker ---------------------------------------------------

    def _show_tiles(self):
        self._clear()

        ctk.CTkLabel(
            self.container, text="Imports", font=ctk.CTkFont(size=22, weight="bold")
        ).pack(anchor="w", padx=24, pady=(24, 16))

        grid = ctk.CTkFrame(self.container, fg_color="transparent")
        grid.pack(fill="both", expand=True, padx=24)
        grid.grid_columnconfigure((0, 1), weight=1)

        for index, (title, subtitle, importer_cls) in enumerate(IMPORT_TILES):
            tile = ctk.CTkFrame(grid, corner_radius=12, border_width=1)
            tile.grid(row=index // 2, column=index % 2, padx=12, pady=12, sticky="nsew")

            ctk.CTkLabel(
                tile, text=title, font=ctk.CTkFont(size=16, weight="bold")
            ).pack(anchor="w", padx=20, pady=(20, 4))
            ctk.CTkLabel(
                tile, text=subtitle, text_color="gray", wraplength=280, justify="left"
            ).pack(anchor="w", padx=20, pady=(0, 16))
            ctk.CTkButton(
                tile, text="Choose File...",
                command=lambda cls=importer_cls, t=title: self._start_import(cls, t),
            ).pack(anchor="w", padx=20, pady=(0, 20))

    # -- Step: file + worksheet selection -------------------------------------

    def _start_import(self, importer_cls, title):
        filepath = filedialog.askopenfilename(
            title=f"Select Excel file — {title}",
            filetypes=[("Excel files", "*.xlsx")],
        )
        if not filepath:
            return

        importer = importer_cls()

        try:
            sheets = importer.list_worksheets(filepath)
        except Exception as exc:
            self._show_error(f"Could not open workbook: {exc}")
            return

        sheet_name = sheets[0]
        if len(sheets) > 1:
            dialog = WorksheetDialog(self, sheets)
            selected = dialog.show()
            if not selected:
                return
            sheet_name = selected

        try:
            preview = importer.build_preview(filepath, sheet_name)
        except Exception as exc:
            self._show_error(f"Could not read file: {exc}")
            return

        self._show_preview(importer, title, filepath, preview)

    def _show_error(self, message):
        top = ctk.CTkToplevel(self)
        top.title("Error")
        top.geometry("380x160")
        top.transient(self)
        top.grab_set()
        ctk.CTkLabel(top, text=message, wraplength=340, justify="left").pack(padx=20, pady=20)
        ctk.CTkButton(top, text="OK", command=top.destroy).pack(pady=(0, 20))

    # -- Step: preview ---------------------------------------------------------

    def _show_preview(self, importer, title, filepath, preview):
        self._clear()

        header = ctk.CTkFrame(self.container, fg_color="transparent")
        header.pack(fill="x", padx=24, pady=(24, 8))
        ctk.CTkLabel(
            header, text=f"{title} — Preview", font=ctk.CTkFont(size=20, weight="bold")
        ).pack(anchor="w")
        ctk.CTkLabel(
            header, text=f"File: {Path(filepath).name}    Worksheet: {preview.worksheet}",
            text_color="gray",
        ).pack(anchor="w", pady=(4, 0))

        info = ctk.CTkFrame(self.container, fg_color="transparent")
        info.pack(fill="x", padx=24, pady=(8, 8))
        ctk.CTkLabel(info, text=f"Rows found: {preview.row_count}").pack(anchor="w")

        mapped_str = ", ".join(f"{raw} → {canon}" for raw, canon in preview.column_mapping.items())
        ctk.CTkLabel(
            info, text=f"Mapped columns: {mapped_str or 'none'}", wraplength=900, justify="left"
        ).pack(anchor="w", pady=(4, 0))

        if preview.missing_required:
            ctk.CTkLabel(
                info,
                text=f"Missing required columns: {', '.join(preview.missing_required)}",
                text_color=STATUS_COLORS["failed"],
            ).pack(anchor="w", pady=(4, 0))

        for warning in preview.warnings:
            if warning.startswith("Missing required"):
                continue
            ctk.CTkLabel(info, text=f"Warning: {warning}", text_color=STATUS_COLORS["completed_with_errors"]).pack(anchor="w")

        table_frame = ctk.CTkFrame(self.container)
        table_frame.pack(fill="both", expand=True, padx=24, pady=8)

        columns = list(dict.fromkeys(preview.column_mapping.values()))
        tree = ttk.Treeview(table_frame, columns=columns, show="headings", height=10)
        for column in columns:
            tree.heading(column, text=column)
            tree.column(column, width=120, anchor="w")
        for row in preview.preview_rows:
            tree.insert("", "end", values=[row.get(c, "") for c in columns])
        tree.pack(fill="both", expand=True, side="left")

        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")

        button_frame = ctk.CTkFrame(self.container, fg_color="transparent")
        button_frame.pack(fill="x", padx=24, pady=(8, 24))
        ctk.CTkButton(
            button_frame, text="Cancel", fg_color="gray40", command=self._show_tiles
        ).pack(side="left", padx=(0, 8))

        import_button = ctk.CTkButton(
            button_frame, text="Import",
            command=lambda: self._run_import(importer, title, filepath, preview.worksheet),
        )
        import_button.pack(side="left")
        if preview.missing_required:
            import_button.configure(state="disabled")

    # -- Step: import + results -------------------------------------------------

    def _run_import(self, importer, title, filepath, sheet_name):
        self.configure(cursor="wait")
        self.update()
        try:
            result = importer.run_import(filepath, sheet_name)
        finally:
            self.configure(cursor="")
        self._show_results(title, result)

    def _show_results(self, title, result):
        self._clear()

        ctk.CTkLabel(
            self.container, text=f"{title} — Results", font=ctk.CTkFont(size=20, weight="bold")
        ).pack(anchor="w", padx=24, pady=(24, 12))

        status_color = STATUS_COLORS.get(result.status, "gray")
        ctk.CTkLabel(
            self.container, text=f"Status: {result.status}",
            text_color=status_color, font=ctk.CTkFont(weight="bold"),
        ).pack(anchor="w", padx=24)

        stats = ctk.CTkFrame(self.container, fg_color="transparent")
        stats.pack(fill="x", padx=24, pady=16)

        def stat_tile(parent, label, value):
            tile = ctk.CTkFrame(parent, corner_radius=10, border_width=1)
            tile.pack(side="left", padx=8, fill="both", expand=True)
            ctk.CTkLabel(tile, text=str(value), font=ctk.CTkFont(size=22, weight="bold")).pack(pady=(16, 0))
            ctk.CTkLabel(tile, text=label, text_color="gray").pack(pady=(0, 16))

        stat_tile(stats, "Records Imported", result.records_imported)
        stat_tile(stats, "Records Skipped", result.records_skipped)
        stat_tile(stats, "Duplicate Records", result.duplicate_records)
        stat_tile(stats, "Duration (s)", result.duration_seconds)

        error_issues = [i for i in result.validation_errors if i.severity == "error"]
        warning_issues = [i for i in result.validation_errors if i.severity == "warning"]

        if error_issues or warning_issues:
            ctk.CTkLabel(
                self.container,
                text=f"Validation Errors ({len(error_issues)})    Warnings ({len(warning_issues)})",
                font=ctk.CTkFont(weight="bold"),
            ).pack(anchor="w", padx=24, pady=(8, 4))

            list_frame = ctk.CTkScrollableFrame(self.container, height=150)
            list_frame.pack(fill="x", padx=24, pady=(0, 16))

            for issue in (error_issues + warning_issues)[:200]:
                if issue.row_number:
                    text = f"Row {issue.row_number}: [{issue.field}] {issue.message}"
                else:
                    text = f"[{issue.field}] {issue.message}"
                color = STATUS_COLORS["failed"] if issue.severity == "error" else STATUS_COLORS["completed_with_errors"]
                ctk.CTkLabel(list_frame, text=text, text_color=color, anchor="w").pack(fill="x", anchor="w")

        button_frame = ctk.CTkFrame(self.container, fg_color="transparent")
        button_frame.pack(fill="x", padx=24, pady=(8, 24))
        ctk.CTkButton(button_frame, text="Import Another", command=self._show_tiles).pack(side="left")
