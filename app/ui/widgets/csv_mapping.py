"""Map a checking export and validate it before account and overlap review."""

from PySide6.QtCore import Qt, QThread
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from app.core import imports
from app.ingestors.base import StatementError
from app.ingestors.checking_csv import DATE_FORMATS, Convention, CsvFile, CsvMapping
from app.ui.widgets.table_panel import ReadOnlyTable


class MappingJob(QThread):
    def __init__(
        self,
        parent: QWidget,
        source: CsvFile,
        mapping: CsvMapping,
        start: str,
        end: str,
    ) -> None:
        super().__init__(parent)
        self.args = source, mapping, start, end
        self.result: imports.StagedFile | StatementError | None = None

    def run(self) -> None:
        try:
            self.result = imports.stage_csv(*self.args)
        except StatementError as exc:
            self.result = exc


class CsvMappingDialog(QDialog):
    def __init__(self, parent: QWidget, source: CsvFile) -> None:
        super().__init__(parent)
        self.setWindowTitle("Map checking CSV · USD")
        self.resize(760, 560)
        self.source = source
        self.job: MappingJob | None = None
        self.staged: imports.StagedFile | None = None
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Source sample · first five rows"))
        sample = ReadOnlyTable(*source.headers)
        for record in source.records[:5]:
            sample.add_row(*record.values)
        sample.fit()
        layout.addWidget(sample)
        self.form = QFormLayout()
        layout.addLayout(self.form)
        self.date = self._column("Transaction date")
        self.date_format = QComboBox()
        self.date_format.addItems(list(DATE_FORMATS))
        self.form.addRow("Source date format", self.date_format)
        self.description = self._column("Description")
        self.convention = QComboBox()
        for convention in Convention:
            self.convention.addItem(convention.value, convention)
        self.form.addRow("Source amounts", self.convention)
        self.amount = self._column("Signed amount")
        self.debit = self._column("Debit")
        self.credit = self._column("Credit")
        self.convention.currentIndexChanged.connect(self._mode)
        self._mode()
        self.reference = self._column("Reference", optional=True)
        self.posted = self._column("Posting date", optional=True)
        self.start = QLineEdit()
        self.end = QLineEdit()
        layout.addWidget(
            QLabel("Enter the full export period, including days with no transactions.")
        )
        dates = QFormLayout()
        layout.addLayout(dates)
        for label, field in (
            ("Covered from", self.start),
            ("Through (inclusive)", self.end),
        ):
            field.setPlaceholderText("YYYY-MM-DD")
            dates.addRow(label, field)
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.preview = buttons.addButton(
            "Validate and preview", QDialogButtonBox.ButtonRole.AcceptRole
        )
        buttons.accepted.connect(self._validate)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _column(self, label: str, optional: bool = False) -> QComboBox:
        field = QComboBox()
        field.addItem("Unused" if optional else "Choose…", None)
        for header in self.source.headers:
            field.addItem(header, header)
        self.form.addRow(label, field)
        return field

    def _mode(self) -> None:
        split = self.convention.currentData() == Convention.SPLIT
        self.form.setRowVisible(self.amount, not split)
        self.form.setRowVisible(self.debit, split)
        self.form.setRowVisible(self.credit, split)

    def _validate(self) -> None:
        convention = self.convention.currentData()
        split = convention == Convention.SPLIT
        mapping = CsvMapping(
            date=self.date.currentData() or "",
            date_format=self.date_format.currentText(),
            description=self.description.currentData() or "",
            convention=convention,
            amount=None if split else self.amount.currentData(),
            debit=self.debit.currentData() if split else None,
            credit=self.credit.currentData() if split else None,
            reference=self.reference.currentData(),
            posted=self.posted.currentData(),
        )
        self.error.setText("Validating all rows…")
        self.setEnabled(False)
        self.job = MappingJob(
            self, self.source, mapping, self.start.text(), self.end.text()
        )
        self.job.finished.connect(self._finished)
        self.job.start()

    def reject(self) -> None:
        if self.job is None:
            super().reject()

    def _finished(self) -> None:
        assert self.job is not None
        job, self.job = self.job, None
        job.deleteLater()
        self.setEnabled(True)
        if isinstance(job.result, imports.StagedFile):
            self.staged = job.result
            self.accept()
        else:
            self.error.setText(
                str(job.result or "Cannot validate this CSV. Check the file.")
            )
