"""Application logging setup."""

import logging

import settings

_configured = False


def setup_logger(name: str = "vyron") -> logging.Logger:
    global _configured

    logger = logging.getLogger(name)

    if not _configured:
        logger.setLevel(logging.INFO)
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
        )

        file_handler = logging.FileHandler(settings.LOG_FILE_PATH, encoding="utf-8")
        file_handler.setFormatter(formatter)

        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)

        logger.addHandler(file_handler)
        logger.addHandler(console_handler)
        _configured = True

    return logger
