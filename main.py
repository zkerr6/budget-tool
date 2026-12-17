"""CashCompass — Personal Finance Dashboard.

Entry point for the application.
"""

import logging
import sys
from contextlib import closing
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from app.core.db import get_connection, run_migrations
from app.core.imports import stage_pdf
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

    smoke_test = sys.argv[1:2] == ["--smoke-test"]
    with closing(get_connection(Path(":memory:") if smoke_test else None)) as conn:
        run_migrations(conn)
        window = MainWindow(conn)
        window.show()
        if smoke_test:
            # Exercise dynamically discovered PDF adapters in the packaged app.
            if not sys.argv[2:] or not all(
                stage_pdf(Path(name)).reconciled for name in sys.argv[2:]
            ):
                sys.exit(1)
            QTimer.singleShot(0, app.quit)
        sys.exit(app.exec())


if __name__ == "__main__":
    main()
