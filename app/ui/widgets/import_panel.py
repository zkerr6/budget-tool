"""Background extraction and explicit, account-scoped statement review."""

import sqlite3
from pathlib import Path

from PySide6.QtCore import Qt, QThread
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from app.core import imports
from app.ingestors.base import StatementError
from app.ingestors.checking_csv import CsvFile, read_csv
from app.ui.theme import Spacing
from app.ui.widgets.table_panel import NumericItem, ReadOnlyTable
from app.utils.money import format_cents


class ParseJob(QThread):
    """Only immutable statement data crosses threads. SQLite stays on the UI thread."""

    def __init__(self, parent: QWidget, path: Path, choice: str | None) -> None:
        super().__init__(parent)
        self.path = path
        self.choice = choice
        self.result: imports.StagedFile | CsvFile | StatementError | None = None

    def run(self) -> None:
        try:
            if self.path.suffix.lower() == ".csv":
                self.result = read_csv(self.path)
            else:
                self.result = imports.stage_pdf(self.path, self.choice)
        except StatementError as error:
            self.result = error


def _label(text: str) -> QLabel:
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setText(text)
    label.setWordWrap(True)
    return label


def _fit_preview(table: ReadOnlyTable) -> None:
    # Leave space for cell padding after Qt applies the desktop stylesheet.
    table.ensurePolished()
    table.fit()
    for col in range(table.columnCount() - 1):
        if not table.isColumnHidden(col):
            table.setColumnWidth(col, table.columnWidth(col) + 24)


class ImportDialog(QDialog):
    def __init__(
        self, parent: QWidget, conn: sqlite3.Connection, source: imports.StagedFile
    ) -> None:
        super().__init__(parent)
        mapping = source.csv_mapping
        stub = source.statement.payroll
        self.setWindowTitle(
            "Review paycheck"
            if stub
            else "Review checking CSV" if mapping else "Review statement"
        )
        self.resize(960, 640)
        self.conn = conn
        self.source = source
        self.review: imports.Preview | None = None
        self.choices: dict[str, QComboBox] = {}
        self.result_id: int | None = None
        layout = QVBoxLayout(self)
        layout.setSpacing(Spacing.PANEL_GAP)
        statement = source.statement
        summary = (
            f"Pay date {stub.pay_date}   ·   Payroll only, no account coverage"
            if stub
            else f"{len(statement.rows)} rows"
        )
        layout.addWidget(
            _label(
                f"{source.parser} v{source.version}   ·   {source.filename}\n"
                f"{statement.start} through {statement.end}   ·   {summary}"
            )
        )
        self.accounts = QComboBox()
        self.name = QLineEdit()
        if not stub:
            destination = QHBoxLayout()
            destination.addWidget(QLabel("Destination account"))
            for account in imports.destinations(conn, source):
                self.accounts.addItem(
                    f"{account['name']} (#{account['id']})", account["id"]
                )
            self.accounts.addItem(
                (
                    "New checking account…"
                    if source.account_type == "checking"
                    else f"New {source.institution} card…"
                ),
                None,
            )
            destination.addWidget(self.accounts, 1)
            self.name.setPlaceholderText("New account name")
            destination.addWidget(self.name, 1)
            layout.addLayout(destination)
        self.confirm = QCheckBox(
            "I confirm the checking account, mapping, signs, rows and full coverage dates."
        )
        if mapping:
            outflows = sum(max(0, r.amount_cents) for r in statement.rows)
            inflows = sum(min(0, r.amount_cents) for r in statement.rows)
            columns = (
                f"Amount = {mapping.amount}"
                if mapping.amount
                else f"Debit = {mapping.debit} · Credit = {mapping.credit}"
            )
            if mapping.posted:
                columns += f" · Posted = {mapping.posted}"
            if mapping.reference:
                columns += f" · Reference = {mapping.reference}"
            layout.addWidget(
                _label(
                    f"Date = {mapping.date} ({mapping.date_format}) · Description = {mapping.description} · {columns}\n"
                    f"{mapping.convention.value} · Ledger outflows {format_cents(outflows)} · Inflows {format_cents(inflows)}"
                )
            )
        else:
            self.controls = self._controls()
            layout.addWidget(self.controls)
        self.notice = _label("")
        layout.addWidget(self.notice)
        if stub:
            self.rows = ReadOnlyTable(
                "Section", "Description", "Current", "Year to date", "Source"
            )
        else:
            self.rows = ReadOnlyTable(
                "Date",
                "Description",
                "Amount",
                "Overlap decision",
                "Posted",
                "Reference",
                "Section",
                "Source",
                "Raw record",
            )
            self.rows.setColumnHidden(8, mapping is None)
        layout.addWidget(self.rows, 1)
        if mapping:
            layout.addWidget(self.confirm)
            self.confirm.toggled.connect(self._validate)
        self.error = _label("")
        layout.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.commit = buttons.addButton(
            "Commit import", QDialogButtonBox.ButtonRole.AcceptRole
        )
        self.commit.setAutoDefault(False)
        self.commit.setDefault(False)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self._commit)
        layout.addWidget(buttons)
        self.accounts.currentIndexChanged.connect(self._preview)
        self.name.textChanged.connect(self._account_changed)
        self._preview()

    def _controls(self) -> ReadOnlyTable:
        statement = self.source.statement
        totals = ReadOnlyTable("Control", "Printed", "Extracted", "Check")
        for total in sorted(
            statement.totals, key=lambda t: t.expected_cents == t.extracted_cents
        ):
            totals.add_row(
                total.name.capitalize(),
                NumericItem(total.expected_cents, money=True),
                NumericItem(total.extracted_cents, money=True),
                (
                    (
                        "Matches"
                        if total.expected_cents == total.extracted_cents
                        else "Mismatch"
                    )
                    + (f" · {total.note}" if total.note else "")
                ),
            )
        _fit_preview(totals)
        totals.setFixedHeight(
            min(
                200,
                totals.horizontalHeader().height()
                + totals.verticalHeader().length()
                + 6,
            )
        )
        return totals

    def _account_changed(self) -> None:
        self.confirm.setChecked(False)
        self._validate()

    def _preview(self) -> None:
        self.confirm.setChecked(False)
        account_id = self.accounts.currentData()
        stub = self.source.statement.payroll
        self.name.setVisible(account_id is None and not stub)
        self.commit.setEnabled(False)
        self.review = None
        self.rows.setRowCount(0)
        self.choices.clear()
        self.notice.clear()
        try:
            self.review = imports.preview(self.conn, self.source, account_id)
        except (sqlite3.Error, StatementError):
            self.error.setText(
                "Cannot load account history. Reopen the statement to retry."
            )
            return
        message = "Reconciled. Charges are positive and credits are negative."
        if stub:
            message = "Reconciled. Review employer benefits separately. Confirm checking deposits in Payroll after import."
        if self.source.account_type == "checking":
            message = "Reconciled. Outflows are positive and inflows are negative."
        if self.source.csv_mapping:
            message = "Rows validated without control totals. Outflows are positive and inflows are negative."
        if not self.source.csv_mapping and not self.source.reconciled:
            message = "Totals do not reconcile. Check for missing or unreadable pages and select a complete statement."
            if stub:
                failed = [
                    t
                    for t in self.source.statement.totals
                    if t.expected_cents != t.extracted_cents
                ]
                if failed:
                    first = failed[0]
                    message = (
                        f"Totals do not reconcile. {first.name.capitalize()} shows {format_cents(first.expected_cents)} "
                        f"on the statement and {format_cents(first.extracted_cents)} calculated. "
                        "Review the mismatches at the top before importing."
                    )
        elif self.review.existing is not None:
            prefix = "P" if stub else "#"
            message = f"Already imported as {prefix}{self.review.existing}. Close this preview to see history."
        elif self.review.overlapping_imports:
            ids = ", ".join(f"#{i}" for i in self.review.overlapping_imports)
            message += f" Coverage overlaps {ids}."
        statement = self.source.statement
        if not self.source.csv_mapping:
            earlier = [r.date for r in statement.rows if r.date < statement.start]
            if earlier:
                count = len(earlier)
                noun = "transaction" if count == 1 else "transactions"
                message += (
                    f"\n{count} {noun} before the statement period "
                    f"(earliest {min(earlier)}). Reports use transaction dates. "
                    f"Coverage still starts on {statement.start}."
                )
        if self.review.candidates:
            message += " Review each possible match. Link an existing row or keep both transactions."
        self.notice.setText(message)
        if stub:
            for item in stub.items:
                self.rows.add_row(
                    item.section,
                    item.label,
                    (
                        NumericItem(item.current, money=True)
                        if item.current is not None
                        else None
                    ),
                    NumericItem(item.ytd, money=True) if item.ytd is not None else None,
                    item.locator,
                )
        for index, row in enumerate(self.source.statement.rows):
            self.rows.add_row(
                row.date,
                row.description,
                NumericItem(row.amount_cents, money=True),
                None,
                row.post_date,
                row.provider_reference,
                row.section,
                row.locator,
                row.raw_line if self.source.csv_mapping else None,
            )
            if row.locator in self.review.candidates:
                choice = QComboBox()
                choice.addItem("Choose…")
                choice.addItem("Keep separate", None)
                for match in self.review.candidates[row.locator]:
                    choice.addItem(
                        f"Link #{match.transaction_id} · {match.description} · "
                        f"posted {match.post_date or '—'} · ref {match.references or '—'}",
                        match.transaction_id,
                    )
                self.choices[row.locator] = choice
                choice.currentIndexChanged.connect(self._validate)
                self.rows.setCellWidget(index, 3, choice)
        self.rows.setColumnHidden(3, not self.choices and not stub)
        _fit_preview(self.rows)
        self._validate()

    def _validate(self) -> None:
        if self.review is None:
            return
        targets = [
            c.currentData()
            for c in self.choices.values()
            if c.currentData() is not None
        ]
        repeated = len(set(targets)) != len(targets)
        self.error.setText(
            "Link each existing transaction only once." if repeated else ""
        )
        self.commit.setEnabled(
            bool(
                (
                    self.confirm.isChecked()
                    if self.source.csv_mapping
                    else self.source.reconciled
                )
                and self.review.existing is None
                and not repeated
                and (
                    self.source.statement.payroll
                    or self.review.account_id is not None
                    or self.name.text().strip()
                )
                and all(c.currentIndex() > 0 for c in self.choices.values())
            )
        )

    def _commit(self) -> None:
        if self.review is None or not self.commit.isEnabled():
            return
        decisions = {
            loc: c.currentData()
            for loc, c in self.choices.items()
            if c.currentIndex() > 0
        }
        try:
            result = imports.commit_preview(
                self.conn,
                self.review,
                decisions,
                self.name.text(),
                confirm_csv=self.confirm.isChecked(),
            )
        except StatementError as exc:
            self.error.setText(str(exc))
            return
        except sqlite3.Error:
            self.error.setText(
                "Could not save this import. No changes were made. Check database access and retry."
            )
            return
        self.result_id = result.import_id
        self.accept()
