"""Desktop entry to statement imports, coverage, history and ledger review."""

import sqlite3
from pathlib import Path

from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.core.classification import refresh_suggestions
from app.core.imports import AmbiguousFormat
from app.ingestors.base import StatementError
from app.ingestors.checking_csv import CsvFile
from app.ui.theme import Colors, Fonts, Spacing, desktop_style
from app.ui.widgets.csv_mapping import CsvMappingDialog
from app.ui.widgets.import_panel import ImportDialog, ParseJob
from app.ui.widgets.overview_panel import OverviewPanel
from app.ui.widgets.payroll_panel import PayrollPanel
from app.ui.widgets.review_panel import ReviewPanel
from app.ui.widgets.table_panel import CoverageTable, HistoryTable, TransactionTable


class MainWindow(QMainWindow):
    def __init__(self, conn: sqlite3.Connection) -> None:
        super().__init__()
        self.conn = conn
        self.job: ParseJob | None = None
        self.setWindowTitle("CashCompass")
        self.setMinimumSize(1024, 680)
        self.resize(1240, 810)
        self.setStyleSheet(desktop_style())
        central = QWidget()
        central.setObjectName("workspace")
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setSpacing(Spacing.PANEL_GAP)
        header = QHBoxLayout()
        title = QLabel("CashCompass")
        title.setStyleSheet(
            f"font-size: {Fonts.SIZE_HEADING}px; font-weight: bold; color: {Colors.PRIMARY}"
        )
        header.addWidget(title, 1)
        self.import_button = QPushButton("Import statement…")
        self.import_button.setObjectName("primaryAction")
        header.addWidget(self.import_button)
        layout.addLayout(header)
        self.tabs = QTabWidget()
        self.transactions = TransactionTable()
        refresh_suggestions(conn)
        self.review = ReviewPanel(conn)
        self.review.changed.connect(self._refresh)
        self.transactions.cellDoubleClicked.connect(self._review_transaction)
        self.history = HistoryTable()
        self.coverage = CoverageTable()
        self.payroll = PayrollPanel(conn)
        self.overview = OverviewPanel(conn)
        self.overview.details.cellDoubleClicked.connect(self._review_transaction)
        self.tabs.addTab(self.overview, "Overview")
        self.tabs.addTab(self.transactions, "Transactions")
        self.tabs.addTab(self.history, "Import history")
        self.tabs.addTab(self.coverage, "Account coverage")
        self.tabs.addTab(self.review, "Review")
        self.tabs.addTab(self.payroll, "Payroll")
        layout.addWidget(self.tabs)
        menu = self.menuBar().addMenu("&File")
        self.import_action = menu.addAction("&Import Statement…")
        self.import_action.triggered.connect(self._choose_file)
        self.import_button.clicked.connect(self.import_action.trigger)
        menu.addAction(
            "Import &history", lambda: self.tabs.setCurrentWidget(self.history)
        )
        menu.addAction(
            "&Transactions", lambda: self.tabs.setCurrentWidget(self.transactions)
        )
        menu.addSeparator()
        menu.addAction("E&xit", self.close)
        self._refresh()

    def _review_transaction(self, row: int, column: int) -> None:
        table = self.sender()
        if not isinstance(table, TransactionTable):
            return
        item = table.item(row, 8)
        if item:
            self.review.open_transaction(int(item.text()))

    def _refresh(self) -> None:
        self.review.refresh()
        self.transactions.refresh(self.conn)
        self.history.refresh(self.conn)
        self.coverage.refresh(self.conn)
        self.overview.refresh()
        self.payroll.refresh()
        if self.history.rowCount():
            entries = self.transactions.rowCount()
            batches = self.history.rowCount()
            self.statusBar().showMessage(
                f"{entries} transaction{'s' if entries != 1 else ''} · "
                f"{batches} import{'s' if batches != 1 else ''}"
            )
        else:
            self.statusBar().showMessage(
                "Import a TriNet paystub, checking CSV or supported card PDF to begin."
            )

    def _choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Choose a statement, paystub or checking export",
            "",
            "Statements (*.pdf *.csv);;Checking CSV (*.csv);;Statement or paystub PDF (*.pdf)",
        )
        if path:
            self._start(Path(path))

    def _start(self, path: Path, choice: str | None = None) -> None:
        self.import_action.setEnabled(False)
        self.import_button.setEnabled(False)
        self.statusBar().showMessage("Reading statement…")
        self.job = ParseJob(self, path, choice)
        self.job.finished.connect(self._finished)
        self.job.start()

    def _finished(self) -> None:
        assert self.job is not None
        job, self.job = self.job, None
        job.deleteLater()
        self.import_button.setEnabled(True)
        self.import_action.setEnabled(True)
        self.statusBar().clearMessage()
        result = job.result
        if isinstance(result, AmbiguousFormat):
            choice, ok = QInputDialog.getItem(
                self,
                "Choose statement format",
                str(result),
                list(result.choices),
                0,
                False,
            )
            if ok:
                self._start(job.path, choice)
        elif isinstance(result, StatementError) or result is None:
            QMessageBox.warning(
                self,
                "Cannot import statement",
                (
                    str(result)
                    if result
                    else "Cannot parse this layout. Check the file and retry."
                ),
            )
        else:
            if isinstance(result, CsvFile):
                mapping = CsvMappingDialog(self, result)
                mapping.exec()
                result = mapping.staged
                mapping.deleteLater()
                if result is None:
                    return
            dialog = ImportDialog(self, self.conn, result)
            if dialog.exec():
                self._refresh()
                if result.statement.payroll:
                    self.payroll.reset()
                    self.tabs.setCurrentWidget(self.payroll)
                    self.statusBar().showMessage(
                        f"Paycheck P{dialog.result_id} is in history."
                    )
                else:
                    self.tabs.setCurrentWidget(self.history)
                    self.statusBar().showMessage(
                        f"Import #{dialog.result_id} is in history."
                    )
            dialog.deleteLater()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.job is not None:
            self.statusBar().showMessage(
                "Please wait for statement reading to finish before closing."
            )
            event.ignore()
        else:
            super().closeEvent(event)
