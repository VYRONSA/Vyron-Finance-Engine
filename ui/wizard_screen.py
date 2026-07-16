"""Recovery Wizard — an 8-step guided workflow through the whole recovery
process. A step's action button is enabled only once every step before it
is complete; steps are re-evaluated live every time this screen is shown.
"""

import customtkinter as ctk

from accounting.journal_engine import JournalEngine
from accounting.posting_engine import PostingEngine
from database.database import Database
from matching.customer_matcher import CustomerMatcher
from matching.supplier_matcher import SupplierMatcher
from recovery.final_output import generate_complete_financial_year
from recovery.status import RecoveryStatus

PASS_COLOR = "#3fa66c"
CURRENT_COLOR = "#4a90d9"
LOCKED_COLOR = "gray"

STEP_META = [
    {"description": "Import bank statements, customer invoices, customer credit notes, and supplier invoices.",
     "button": "Go to Imports", "action": "_go_to_imports"},
    {"description": "Automatically match customer receipts and supplier payments against open invoices.",
     "button": "Run Matching Now", "action": "_run_matching"},
    {"description": "Review and accept or reject any suggested matches that need manual attention.",
     "button": "Go to Matching", "action": "_go_to_matching"},
    {"description": "Create double-entry journals for every imported and matched transaction.",
     "button": "Generate Journals Now", "action": "_generate_journals"},
    {"description": "Review each Draft journal and Approve or Reject it.",
     "button": "Go to Journals", "action": "_go_to_journals"},
    {"description": "Post every Approved journal to the General Ledger.",
     "button": "Post Journals Now", "action": "_post_journals"},
    {"description": "Reconcile the Bank GL balance against the imported bank statement.",
     "button": "Go to Bank Reconciliation", "action": "_go_to_bank_reconciliation"},
    {"description": "Produce the complete set of financial year reports and a PDF summary.",
     "button": "Generate Complete Financial Year", "action": "_generate_reports"},
]


class WizardScreen(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.db = Database()

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=24, pady=(24, 8))
        ctk.CTkLabel(header, text="Recovery Wizard", font=ctk.CTkFont(size=22, weight="bold")).pack(side="left")
        ctk.CTkButton(header, text="Refresh", width=100, command=self.refresh).pack(side="right")

        ctk.CTkLabel(
            self, text="Follow these steps in order to take a financial year from raw imports to finished reports.",
            text_color="gray",
        ).pack(anchor="w", padx=24, pady=(0, 12))

        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.scroll.pack(fill="both", expand=True, padx=24, pady=(0, 24))

        self.refresh()

    def refresh(self):
        for widget in self.scroll.winfo_children():
            widget.destroy()

        steps = RecoveryStatus(self.db).wizard_steps()

        unlocked = True  # step 1 is always available
        for index, step in enumerate(steps, start=1):
            self._render_step(index, step, unlocked)
            unlocked = unlocked and step.complete

    def _render_step(self, index, step, unlocked):
        meta = STEP_META[index - 1]

        card = ctk.CTkFrame(self.scroll, corner_radius=10, border_width=1)
        card.pack(fill="x", pady=6)

        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=16, pady=(12, 4))

        if step.complete:
            badge_text, badge_color = "✔ Complete", PASS_COLOR
        elif unlocked:
            badge_text, badge_color = "In Progress", CURRENT_COLOR
        else:
            badge_text, badge_color = "Locked", LOCKED_COLOR

        ctk.CTkLabel(top, text=f"Step {index}: {step.label}", font=ctk.CTkFont(size=15, weight="bold")).pack(side="left")
        ctk.CTkLabel(top, text=badge_text, text_color=badge_color, font=ctk.CTkFont(weight="bold")).pack(side="right")

        ctk.CTkLabel(
            card, text=meta["description"], text_color="gray", wraplength=900, justify="left"
        ).pack(anchor="w", padx=16, pady=(0, 4))
        if step.detail and not step.complete:
            ctk.CTkLabel(
                card, text=step.detail, text_color=CURRENT_COLOR, wraplength=900, justify="left"
            ).pack(anchor="w", padx=16, pady=(0, 8))

        button_frame = ctk.CTkFrame(card, fg_color="transparent")
        button_frame.pack(anchor="w", padx=16, pady=(0, 12))
        button = ctk.CTkButton(
            button_frame, text=meta["button"],
            fg_color="gray30" if step.complete else None,
            command=lambda action=meta["action"]: self._run_action(action),
        )
        button.pack(side="left")
        button.configure(state="normal" if unlocked else "disabled")

    # -- step actions ---------------------------------------------------------

    def _run_action(self, action_name):
        getattr(self, action_name)()
        self.refresh()

    def _go_to_imports(self):
        self.winfo_toplevel().show_screen("Imports")

    def _go_to_matching(self):
        self.winfo_toplevel().show_screen("Matching")

    def _go_to_journals(self):
        self.winfo_toplevel().show_screen("Journals")

    def _go_to_bank_reconciliation(self):
        main_window = self.winfo_toplevel()
        main_window.show_screen("Reports")
        reports_screen = main_window.get_screen("Reports")
        if reports_screen:
            reports_screen._show_report("bank_reconciliation")

    def _run_matching(self):
        CustomerMatcher(self.db).run_auto_matching()
        SupplierMatcher(self.db).run_auto_matching()
        self._show_message("Customer and supplier matching has been run.")

    def _generate_journals(self):
        counts = JournalEngine(self.db).generate_pending_journals()
        self._show_message(f"Generated {sum(counts.values())} journal(s).")

    def _post_journals(self):
        result = PostingEngine(self.db).post_approved_journals()
        if result["journal_count"] == 0:
            self._show_message("No approved journals to post.")
        else:
            self._show_message(f"Posted {result['journal_count']} journal(s) in batch {result['batch_number']}.")

    def _generate_reports(self):
        generate_complete_financial_year(self.db)
        self._show_message("Generated the complete financial year report package.")

    def _show_message(self, message):
        top = ctk.CTkToplevel(self)
        top.title("Notice")
        top.geometry("420x180")
        top.transient(self)
        top.grab_set()
        ctk.CTkLabel(top, text=message, wraplength=380, justify="left").pack(padx=20, pady=20)
        ctk.CTkButton(top, text="OK", command=top.destroy).pack(pady=(0, 20))
