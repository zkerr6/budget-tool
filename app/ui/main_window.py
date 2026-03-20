"""Top-level application window with dockable panel layout."""

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMainWindow, QMenuBar, QStatusBar

from app.ui.theme import Colors

logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    """CashCompass main window with dock-based panel management."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("CashCompass")
        self.setMinimumSize(1024, 680)
        self._setup_ui()
        logger.info("Main window initialized")

    def _setup_ui(self) -> None:
        """Build the menu bar, status bar, and central layout."""
        self.setStyleSheet(
            f"QMainWindow {{ background-color: {Colors.BACKGROUND}; }}"
        )

        # Menu bar
        menu_bar = self.menuBar()
        file_menu = menu_bar.addMenu("&File")
        file_menu.addAction("&Import Statement...")
        file_menu.addSeparator()
        file_menu.addAction("E&xit", self.close)

        view_menu = menu_bar.addMenu("&View")
        # Panel toggle actions will be added here as panels are created

        help_menu = menu_bar.addMenu("&Help")
        help_menu.addAction("&About CashCompass")

        # Status bar
        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage("Ready")
