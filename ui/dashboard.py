"""Recovery Dashboard — progress across the entire recovery workflow,
computed live from the current database state."""

import customtkinter as ctk

from database.database import Database
from recovery.status import RecoveryStatus

PASS_COLOR = "#3fa66c"
WARN_COLOR = "#d9a441"
FAIL_COLOR = "#e05555"


class DashboardScreen(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.db = Database()

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=24, pady=(24, 8))
        ctk.CTkLabel(header, text="Recovery Dashboard", font=ctk.CTkFont(size=22, weight="bold")).pack(side="left")
        ctk.CTkButton(header, text="Refresh", width=100, command=self.refresh).pack(side="right")

        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.scroll.pack(fill="both", expand=True, padx=24, pady=(0, 24))

        self.refresh()

    def refresh(self):
        for widget in self.scroll.winfo_children():
            widget.destroy()

        status = RecoveryStatus(self.db).compute()

        # -- completion banner --------------------------------------------------
        banner = ctk.CTkFrame(self.scroll, corner_radius=12)
        banner.pack(fill="x", pady=(0, 16))
        color = PASS_COLOR if status.completion_percent == 100 else (
            WARN_COLOR if status.completion_percent >= 50 else FAIL_COLOR
        )
        ctk.CTkLabel(
            banner, text=f"{status.completion_percent:.0f}% Complete",
            font=ctk.CTkFont(size=26, weight="bold"), text_color=color,
        ).pack(pady=16)

        # -- 12 progress cards -----------------------------------------------------
        grid = ctk.CTkFrame(self.scroll, fg_color="transparent")
        grid.pack(fill="x", pady=(0, 16))
        grid.grid_columnconfigure((0, 1, 2, 3), weight=1)
        for index, item in enumerate(status.items):
            card = ctk.CTkFrame(grid, corner_radius=10, border_width=1)
            card.grid(row=index // 4, column=index % 4, padx=6, pady=6, sticky="nsew")
            mark = "✔" if item.complete else "○"
            mark_color = PASS_COLOR if item.complete else "gray"
            ctk.CTkLabel(card, text=mark, font=ctk.CTkFont(size=20, weight="bold"), text_color=mark_color).pack(pady=(12, 0))
            ctk.CTkLabel(card, text=item.label, wraplength=180, justify="center").pack(pady=(4, 4), padx=8)
            if item.detail and not item.complete:
                ctk.CTkLabel(card, text=item.detail, text_color="gray", font=ctk.CTkFont(size=10), wraplength=180, justify="center").pack(pady=(0, 12), padx=8)
            else:
                ctk.CTkLabel(card, text="").pack(pady=(0, 12))

        # -- warnings / outstanding tasks / errors ------------------------------------
        self._render_section("Errors", status.errors, FAIL_COLOR, "No errors.")
        self._render_section("Warnings", status.warnings, WARN_COLOR, "No warnings.")
        self._render_section("Outstanding Tasks", status.outstanding_tasks, "gray", "Nothing outstanding.")

    def _render_section(self, title, entries, color, empty_text):
        section = ctk.CTkFrame(self.scroll, corner_radius=10, border_width=1)
        section.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(section, text=title, font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=16, pady=(12, 4))
        if not entries:
            ctk.CTkLabel(section, text=empty_text, text_color="gray").pack(anchor="w", padx=16, pady=(0, 12))
            return
        for entry in entries:
            ctk.CTkLabel(section, text=f"•  {entry}", text_color=color, wraplength=900, justify="left").pack(
                anchor="w", padx=16, pady=2
            )
        ctk.CTkLabel(section, text="").pack(pady=(0, 6))
