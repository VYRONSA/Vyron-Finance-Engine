"""Entry point for the Vyron Finance Recovery Tool."""

import customtkinter as ctk

import settings
from database.database import Database
from ui.main_window import MainWindow
from utils.logger import setup_logger

logger = setup_logger()


def main():
    logger.info("Starting %s v%s", settings.APP_NAME, settings.APP_VERSION)

    db = Database()
    db.initialize_database()
    logger.info("Database ready at %s", settings.DATABASE_PATH)

    ctk.set_appearance_mode(settings.APPEARANCE_MODE)
    ctk.set_default_color_theme(settings.COLOR_THEME)

    app = MainWindow()
    app.mainloop()


if __name__ == "__main__":
    main()
