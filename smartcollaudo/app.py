"""Entry point applicativo di SmartCollaudo PRO."""

from __future__ import annotations

import sys

from PyQt6.QtWidgets import QApplication

from smartcollaudo.config import logger, setup_logging
from smartcollaudo.gui.main_window import SmartCollaudoWindow
from smartcollaudo.gui.styles import APP_STYLESHEET
from smartcollaudo.version import APP_NAME, APP_VERSION


def main() -> int:
    """Avvia l'applicazione desktop PyQt6."""
    setup_logging()
    logger.info("Avvio %s v%s", APP_NAME, APP_VERSION)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyleSheet(APP_STYLESHEET)

    window = SmartCollaudoWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
