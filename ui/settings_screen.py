"""Settings screen — Diagnostics, Data Safety, Final Validation, and
Final Output (the "Generate Complete Financial Year" one-click action)."""

from datetime import datetime
from pathlib import Path
from tkinter import filedialog, ttk

import customtkinter as ctk

import settings
from database.database import Database
from recovery import data_safety
from recovery.final_output import generate_complete_financial_year, get_last_full_export
from recovery.final_validation import FinalValidation

PASS_COLOR = "#3fa66c"
FAIL_COLOR = "#e05555"

CATEGORIES = ["Diagnostics", "Data Safety", "Final Validation", "Final Output"]

DIAGNOSTIC_TABLES = [
    "customers", "suppliers", "customer_invoices", "customer_credit_notes",
    "supplier_invoices", "supplier_credit_notes", "bank_transactions", "allocations",
    "journals", "journal_lines", "gl_transactions", "posting_batches", "chart_of_accounts",
]


class ConfirmDialog(ctk.CTkToplevel):
    def __init__(self, master, title, message):
        super().__init__(master)
        self.title(title)
        self.geometry("440x220")
        self.result = False

        ctk.CTkLabel(self, text=message, wraplength=380, justify="left").pack(padx=20, pady=20)

        button_frame = ctk.CTkFrame(self, fg_color="transparent")
        button_frame.pack(pady=(0, 20))
        ctk.CTkButton(button_frame, text="Cancel", fg_color="gray40", command=self._cancel).pack(side="left", padx=8)
        ctk.CTkButton(button_frame, text="Confirm", fg_color="#8a3030", command=self._confirm).pack(side="left", padx=8)

        self.transient(master)
        self.grab_set()

    def _confirm(self):
        self.result = True
        self.destroy()

    def _cancel(self):
        self.result = False
        self.destroy()

    def show(self):
        self.master.wait_window(self)
        return self.result


class SettingsScreen(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.db = Database()
        self.nav_buttons = {}
        self.active_category = "Diagnostics"

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._build_sidebar()
        self._build_content_area()

        self._show_category(self.active_category)

    # -- layout ---------------------------------------------------------------

    def _build_sidebar(self):
        sidebar = ctk.CTkFrame(self, width=200)
        sidebar.grid(row=0, column=0, sticky="nsew", padx=(24, 12), pady=24)

        ctk.CTkLabel(sidebar, text="Settings", font=ctk.CTkFont(size=20, weight="bold")).pack(anchor="w", padx=12, pady=(16, 12))

        for category in CATEGORIES:
            button = ctk.CTkButton(
                sidebar, text=category, anchor="w", fg_color="transparent",
                command=lambda c=category: self._show_category(c),
            )
            button.pack(fill="x", padx=12, pady=2)
            self.nav_buttons[category] = button

    def _build_content_area(self):
        self.content_container = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.content_container.grid(row=0, column=1, sticky="nsew", padx=(0, 24), pady=24)

    def _show_category(self, category):
        self.active_category = category
        for name, button in self.nav_buttons.items():
            button.configure(fg_color="gray30" if name == category else "transparent")

        for widget in self.content_container.winfo_children():
            widget.destroy()

        {
            "Diagnostics": self._render_diagnostics,
            "Data Safety": self._render_data_safety,
            "Final Validation": self._render_final_validation,
            "Final Output": self._render_final_output,
        }[category]()

    def refresh(self):
        self._show_category(self.active_category)

    def _show_message(self, message):
        top = ctk.CTkToplevel(self)
        top.title("Notice")
        top.geometry("420x200")
        top.transient(self)
        top.grab_set()
        ctk.CTkLabel(top, text=message, wraplength=380, justify="left").pack(padx=20, pady=20)
        ctk.CTkButton(top, text="OK", command=top.destroy).pack(pady=(0, 20))

    def _confirm(self, title, message) -> bool:
        return ConfirmDialog(self, title, message).show()

    # -- Diagnostics --------------------------------------------------------------

    def _render_diagnostics(self):
        ctk.CTkLabel(self.content_container, text="Diagnostics", font=ctk.CTkFont(size=20, weight="bold")).pack(
            anchor="w", pady=(0, 12)
        )

        # -- database status
        ctk.CTkLabel(self.content_container, text="Database Status", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        db_path = Path(settings.DATABASE_PATH)
        size_mb = db_path.stat().st_size / (1024 * 1024) if db_path.exists() else 0
        ctk.CTkLabel(self.content_container, text=f"File: {db_path}", text_color="gray").pack(anchor="w")
        ctk.CTkLabel(self.content_container, text=f"Size: {size_mb:.2f} MB", text_color="gray").pack(anchor="w", pady=(0, 8))

        with self.db.connection() as connection:
            counts = {
                table: connection.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()["c"]
                for table in DIAGNOSTIC_TABLES
            }
        count_text = "   ".join(f"{table}: {count}" for table, count in counts.items())
        ctk.CTkLabel(self.content_container, text=count_text, text_color="gray", wraplength=900, justify="left").pack(
            anchor="w", pady=(0, 16)
        )

        # -- import history
        ctk.CTkLabel(self.content_container, text="Import History", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        with self.db.connection() as connection:
            import_rows = connection.execute(
                "SELECT * FROM import_history ORDER BY id DESC LIMIT 50"
            ).fetchall()
        columns = ("type", "filename", "date", "imported", "skipped", "duplicates", "status")
        tree = ttk.Treeview(self.content_container, columns=columns, show="headings", height=6)
        for col, text, width in [("type", "Type", 130), ("filename", "Filename", 200), ("date", "Date", 130),
                                  ("imported", "Imported", 70), ("skipped", "Skipped", 70),
                                  ("duplicates", "Duplicates", 80), ("status", "Status", 140)]:
            tree.heading(col, text=text)
            tree.column(col, width=width, anchor="w")
        for row in import_rows:
            tree.insert("", "end", values=(row["import_type"], row["filename"], row["import_date"],
                                            row["records_imported"], row["records_skipped"],
                                            row["duplicate_count"], row["status"]))
        tree.pack(fill="x", pady=(4, 16))

        # -- journal status
        ctk.CTkLabel(self.content_container, text="Journal Status", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        with self.db.connection() as connection:
            status_rows = connection.execute(
                "SELECT status, COUNT(*) AS c FROM journals GROUP BY status"
            ).fetchall()
        status_text = "   ".join(f"{row['status']}: {row['c']}" for row in status_rows) or "No journals yet"
        ctk.CTkLabel(self.content_container, text=status_text, text_color="gray").pack(anchor="w", pady=(4, 16))

        # -- posting batches
        ctk.CTkLabel(self.content_container, text="Posting Batches", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        with self.db.connection() as connection:
            batch_rows = connection.execute("SELECT * FROM posting_batches ORDER BY id DESC LIMIT 20").fetchall()
        batch_columns = ("batch", "date", "journals", "transactions")
        batch_tree = ttk.Treeview(self.content_container, columns=batch_columns, show="headings", height=5)
        for col, text, width in [("batch", "Batch Number", 120), ("date", "Posting Date", 110),
                                  ("journals", "Journal Count", 110), ("transactions", "Transaction Count", 140)]:
            batch_tree.heading(col, text=text)
            batch_tree.column(col, width=width, anchor="w")
        for row in batch_rows:
            batch_tree.insert("", "end", values=(row["batch_number"], row["posting_date"],
                                                  row["journal_count"], row["transaction_count"]))
        batch_tree.pack(fill="x", pady=(4, 16))

        # -- validation results
        ctk.CTkLabel(self.content_container, text="Validation Results", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        result = FinalValidation(self.db).run()
        for check in result["checks"]:
            color = PASS_COLOR if check["passed"] else FAIL_COLOR
            ctk.CTkLabel(
                self.content_container, text=f"[{'PASS' if check['passed'] else 'FAIL'}] {check['check']}",
                text_color=color,
            ).pack(anchor="w")
        ctk.CTkLabel(self.content_container, text="").pack(pady=(0, 8))

        # -- log file viewer
        ctk.CTkLabel(self.content_container, text="Log File Viewer", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        log_files = sorted(settings.LOG_DIR.glob("*.log"), key=lambda path: path.stat().st_mtime, reverse=True)
        self.log_var = ctk.StringVar(value=log_files[0].name if log_files else "")
        log_row = ctk.CTkFrame(self.content_container, fg_color="transparent")
        log_row.pack(fill="x", pady=(4, 4))
        if log_files:
            ctk.CTkOptionMenu(
                log_row, values=[path.name for path in log_files], variable=self.log_var,
                command=lambda _: self._load_log(log_files),
            ).pack(side="left")
        self.log_textbox = ctk.CTkTextbox(self.content_container, height=200)
        self.log_textbox.pack(fill="x", pady=(4, 8))
        if log_files:
            self._load_log(log_files)
        else:
            self.log_textbox.insert("1.0", "No log files yet.")
            self.log_textbox.configure(state="disabled")

    def _load_log(self, log_files):
        selected = self.log_var.get()
        path = next((p for p in log_files if p.name == selected), None)
        self.log_textbox.configure(state="normal")
        self.log_textbox.delete("1.0", "end")
        if path and path.exists():
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            self.log_textbox.insert("1.0", "\n".join(lines[-300:]))
        self.log_textbox.configure(state="disabled")

    # -- Data Safety ----------------------------------------------------------------

    def _render_data_safety(self):
        ctk.CTkLabel(self.content_container, text="Data Safety", font=ctk.CTkFont(size=20, weight="bold")).pack(
            anchor="w", pady=(0, 12)
        )

        action_frame = ctk.CTkFrame(self.content_container, fg_color="transparent")
        action_frame.pack(fill="x", pady=(0, 16))
        ctk.CTkButton(action_frame, text="Backup Database", command=self._backup).pack(side="left", padx=(0, 8))
        ctk.CTkButton(action_frame, text="Export Database...", fg_color="gray30", command=self._export).pack(
            side="left", padx=(0, 8)
        )
        ctk.CTkButton(action_frame, text="Restore From File...", fg_color="gray30", command=self._restore_from_file).pack(
            side="left"
        )

        ctk.CTkLabel(self.content_container, text="Available Backups", font=ctk.CTkFont(weight="bold")).pack(anchor="w")
        backups = data_safety.list_backups()
        columns = ("name", "modified", "size")
        self.backup_tree = ttk.Treeview(self.content_container, columns=columns, show="headings", height=6)
        for col, text, width in [("name", "Filename", 320), ("modified", "Modified", 160), ("size", "Size (MB)", 100)]:
            self.backup_tree.heading(col, text=text)
            self.backup_tree.column(col, width=width, anchor="w")
        for path in backups:
            stat = path.stat()
            modified = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
            self.backup_tree.insert("", "end", iid=str(path), values=(path.name, modified, f"{stat.st_size / (1024 * 1024):.2f}"))
        self.backup_tree.pack(fill="x", pady=(4, 8))

        ctk.CTkButton(self.content_container, text="Restore Selected Backup", command=self._restore_selected).pack(
            anchor="w", pady=(0, 24)
        )

        ctk.CTkLabel(self.content_container, text="Destructive Actions", font=ctk.CTkFont(weight="bold"), text_color=FAIL_COLOR).pack(
            anchor="w"
        )
        ctk.CTkLabel(
            self.content_container,
            text="These actions permanently delete data. A backup is strongly recommended first.",
            text_color="gray",
        ).pack(anchor="w", pady=(0, 8))
        destructive_frame = ctk.CTkFrame(self.content_container, fg_color="transparent")
        destructive_frame.pack(fill="x")
        ctk.CTkButton(destructive_frame, text="Clear Imported Data", fg_color="#8a5a20", command=self._clear_imported).pack(
            side="left", padx=(0, 8)
        )
        ctk.CTkButton(destructive_frame, text="Reset Recovery Project", fg_color="#8a3030", command=self._reset_project).pack(
            side="left"
        )

    def _backup(self):
        path = data_safety.backup_database()
        self._show_message(f"Backup created:\n{path}")
        self.refresh()

    def _export(self):
        destination = filedialog.asksaveasfilename(
            title="Export Database", defaultextension=".db", filetypes=[("SQLite Database", "*.db")],
            initialfile="vyron_finance_recovery_export.db",
        )
        if not destination:
            return
        path = data_safety.export_database(destination)
        self._show_message(f"Database exported to:\n{path}")

    def _restore_from_file(self):
        source = filedialog.askopenfilename(title="Select Backup File", filetypes=[("SQLite Database", "*.db")])
        if not source:
            return
        self._do_restore(source)

    def _restore_selected(self):
        selection = self.backup_tree.selection()
        if not selection:
            self._show_message("Select a backup from the list first.")
            return
        self._do_restore(selection[0])

    def _do_restore(self, path):
        if not self._confirm(
            "Restore Database",
            f"This will overwrite the current database with:\n{path}\n\n"
            "A safety backup of the current database will be made first. Continue?",
        ):
            return
        data_safety.restore_database(path)
        self._show_message("Database restored. Restart the application to see the restored data.")
        self.refresh()

    def _clear_imported(self):
        if not self._confirm(
            "Clear Imported Data",
            "This permanently deletes all imported and generated data (bank transactions, invoices, "
            "matching, journals, GL postings) but keeps the chart of accounts. This cannot be undone. Continue?",
        ):
            return
        data_safety.clear_imported_data(self.db)
        self._show_message("Imported data cleared.")
        self.refresh()

    def _reset_project(self):
        if not self._confirm(
            "Reset Recovery Project",
            "This permanently deletes EVERYTHING, including the chart of accounts, and reinitializes a "
            "fresh default chart. This cannot be undone. Continue?",
        ):
            return
        data_safety.reset_recovery_project(self.db)
        self._show_message("Recovery project reset to a clean state.")
        self.refresh()

    # -- Final Validation --------------------------------------------------------------

    def _render_final_validation(self):
        ctk.CTkLabel(self.content_container, text="Final Validation", font=ctk.CTkFont(size=20, weight="bold")).pack(
            anchor="w", pady=(0, 12)
        )
        ctk.CTkButton(self.content_container, text="Run Final Validation", command=self.refresh).pack(anchor="w", pady=(0, 16))

        result = FinalValidation(self.db).run()
        status_color = PASS_COLOR if result["passed"] else FAIL_COLOR
        ctk.CTkLabel(
            self.content_container, text="PASS" if result["passed"] else "FAIL",
            font=ctk.CTkFont(size=24, weight="bold"), text_color=status_color,
        ).pack(anchor="w", pady=(0, 12))

        for check in result["checks"]:
            row = ctk.CTkFrame(self.content_container, corner_radius=8, border_width=1)
            row.pack(fill="x", pady=4)
            color = PASS_COLOR if check["passed"] else FAIL_COLOR
            header_row = ctk.CTkFrame(row, fg_color="transparent")
            header_row.pack(fill="x", padx=12, pady=(8, 0))
            ctk.CTkLabel(header_row, text=check["check"], font=ctk.CTkFont(weight="bold")).pack(side="left")
            ctk.CTkLabel(
                header_row, text="PASS" if check["passed"] else "FAIL", text_color=color, font=ctk.CTkFont(weight="bold")
            ).pack(side="right")
            ctk.CTkLabel(row, text=check["detail"], text_color="gray", wraplength=700, justify="left").pack(
                anchor="w", padx=12, pady=(0, 8)
            )

    # -- Final Output ------------------------------------------------------------------

    def _render_final_output(self):
        ctk.CTkLabel(self.content_container, text="Final Output", font=ctk.CTkFont(size=20, weight="bold")).pack(
            anchor="w", pady=(0, 12)
        )
        ctk.CTkLabel(
            self.content_container,
            text="Produces every financial year report plus a PDF summary, in one click.",
            text_color="gray",
        ).pack(anchor="w", pady=(0, 8))

        last_export = get_last_full_export()
        ctk.CTkLabel(
            self.content_container,
            text=f"Last generated: {last_export}" if last_export else "Never generated",
            text_color="gray",
        ).pack(anchor="w", pady=(0, 16))

        ctk.CTkButton(
            self.content_container, text="Generate Complete Financial Year", command=self._generate_all
        ).pack(anchor="w")

    def _generate_all(self):
        generated = generate_complete_financial_year(self.db)
        file_list = "\n".join(generated.keys())
        self._show_message(f"Generated {len(generated)} file(s) to:\n{settings.DATA_DIR}\n\n{file_list}")
        self.refresh()
