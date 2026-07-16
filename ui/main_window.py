"""Base application window and left-hand navigation."""

import customtkinter as ctk

import settings
from ui.dashboard import DashboardScreen
from ui.import_screen import ImportScreen
from ui.matching_screen import MatchingScreen
from ui.journals_screen import JournalsScreen
from ui.ledger_screen import LedgerScreen
from ui.reports_screen import ReportsScreen
from ui.settings_screen import SettingsScreen
from ui.wizard_screen import WizardScreen

# Explicit text colors for the nav buttons: with fg_color="transparent",
# CTkButton's default text color is tuned for its normal (colored) fill
# and reads poorly against the nav panel's own background, especially for
# inactive items. (light-mode, dark-mode) pairs, matching CTk's convention.
NAV_INACTIVE_TEXT_COLOR = ("gray20", "gray85")
NAV_ACTIVE_TEXT_COLOR = ("gray95", "white")

SCREENS = {
    "Dashboard": DashboardScreen,
    "Recovery Wizard": WizardScreen,
    "Imports": ImportScreen,
    "Matching": MatchingScreen,
    "Journals": JournalsScreen,
    "General Ledger": LedgerScreen,
    "Reports": ReportsScreen,
    "Settings": SettingsScreen,
}


class MainWindow(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title(settings.WINDOW_TITLE)
        self.geometry(f"{settings.WINDOW_WIDTH}x{settings.WINDOW_HEIGHT}")
        self.minsize(settings.WINDOW_MIN_WIDTH, settings.WINDOW_MIN_HEIGHT)

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._nav_buttons = {}
        self._screens = {}
        self._active_screen_name = None

        self._build_nav()
        self._build_content_area()

        self.show_screen("Dashboard")

    def _build_nav(self):
        nav_frame = ctk.CTkFrame(self, width=200, corner_radius=0)
        nav_frame.grid(row=0, column=0, sticky="nsw")
        nav_frame.grid_propagate(False)

        ctk.CTkLabel(
            nav_frame,
            text="Vyron Finance",
            font=ctk.CTkFont(size=18, weight="bold"),
        ).pack(padx=20, pady=(24, 16), anchor="w")

        for name in settings.NAV_ITEMS:
            button = ctk.CTkButton(
                nav_frame,
                text=name,
                anchor="w",
                fg_color="transparent",
                text_color=NAV_INACTIVE_TEXT_COLOR,
                command=lambda n=name: self.show_screen(n),
            )
            button.pack(fill="x", padx=12, pady=4)
            self._nav_buttons[name] = button

    def _build_content_area(self):
        self.content_frame = ctk.CTkFrame(self, corner_radius=0, fg_color="transparent")
        self.content_frame.grid(row=0, column=1, sticky="nsew")
        self.content_frame.grid_columnconfigure(0, weight=1)
        self.content_frame.grid_rowconfigure(0, weight=1)

    def get_screen(self, name: str):
        return self._screens.get(name)

    def show_screen(self, name: str):
        if name not in SCREENS:
            return

        is_new = name not in self._screens
        if is_new:
            screen_class = SCREENS[name]
            self._screens[name] = screen_class(self.content_frame)
            self._screens[name].grid(row=0, column=0, sticky="nsew")
        elif hasattr(self._screens[name], "refresh"):
            # Status-driven screens (Dashboard, Wizard, Journals, ...) stay
            # live rather than showing whatever was on screen last time.
            self._screens[name].refresh()

        for screen_name, screen in self._screens.items():
            screen.grid_remove() if screen_name != name else screen.grid()

        for nav_name, button in self._nav_buttons.items():
            is_active = nav_name == name
            button.configure(
                fg_color="gray30" if is_active else "transparent",
                text_color=NAV_ACTIVE_TEXT_COLOR if is_active else NAV_INACTIVE_TEXT_COLOR,
            )

        self._active_screen_name = name
