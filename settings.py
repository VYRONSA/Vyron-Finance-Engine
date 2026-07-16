"""Application-wide configuration for the Vyron Finance Recovery Tool."""

import sys
from pathlib import Path

APP_NAME = "Vyron Finance Recovery Tool"
APP_VERSION = "0.1.0"

if getattr(sys, "frozen", False):
    # Packaged (PyInstaller) executable: __file__ would resolve inside the
    # temporary onefile extraction directory, which is wiped after every
    # run. Anchor to the folder the .exe actually lives in instead, so the
    # database, logs, and backups persist across runs.
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent

DATA_DIR = BASE_DIR / "data"
LOG_DIR = DATA_DIR / "logs"

DATABASE_PATH = DATA_DIR / "vyron_finance_recovery.db"
LOG_FILE_PATH = LOG_DIR / "app.log"

DATA_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)

# UI
WINDOW_TITLE = APP_NAME
WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 800
WINDOW_MIN_WIDTH = 1024
WINDOW_MIN_HEIGHT = 700

APPEARANCE_MODE = "System"  # "System", "Dark", "Light"
COLOR_THEME = "blue"

NAV_ITEMS = [
    "Dashboard",
    "Recovery Wizard",
    "Imports",
    "Matching",
    "Journals",
    "General Ledger",
    "Reports",
    "Settings",
]
