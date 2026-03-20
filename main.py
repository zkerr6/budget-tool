"""CashCompass — Personal Finance Dashboard.

Entry point for the application.
"""

import logging
import sys

from PySide6.QtWidgets import QApplication

from app.ui.main_window import MainWindow

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def main() -> None:
    """Launch the CashCompass application."""
    logger.info("Starting CashCompass")
    app = QApplication(sys.argv)
    app.setApplicationName("CashCompass")

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
