"""Review queues and field-level ledger corrections."""

import sqlite3

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.core import classification, imports
from app.ui.widgets.table_panel import NumericItem, ReadOnlyTable
from app.utils.money import format_cents


def _summary(row: sqlite3.Row) -> str:
    return (
        f"#{row['id']}  {row['date']}  {row['account']} (#{row['account_id']})"
        f"  {format_cents(row['amount'])}  {row['description']}"
    )


class ReviewDialog(QDialog):
    def __init__(
        self,
        parent: QWidget,
        conn: sqlite3.Connection,
        row: sqlite3.Row,
        rows: dict[int, sqlite3.Row],
        matches: list[int],
    ) -> None:
        super().__init__(parent)
        self.conn = conn
        self.row = row
        self.setWindowTitle("Review transaction")
        self.resize(580, 340)
        layout = QVBoxLayout(self)
        summary = QLabel(_summary(row))
        summary.setTextFormat(Qt.TextFormat.PlainText)
        summary.setWordWrap(True)
        layout.addWidget(summary)
        form = QFormLayout()
        self.kind = QComboBox()
        for kind in ("unresolved", "expense", "refund", "income", "internal_transfer"):
            self.kind.addItem(kind.replace("_", " ").capitalize(), kind)
        self.kind.setCurrentIndex(self.kind.findData(row["economic_type"]))
        form.addRow("Economic type", self.kind)
        self.merchant = QLineEdit(row["merchant"] or "")
        form.addRow("Merchant", self.merchant)
        self.category = QComboBox()
        for key, name in conn.execute("SELECT id, name FROM categories ORDER BY name"):
            self.category.addItem(name, key)
        self.category.setCurrentText(row["category"] or "Uncategorized")
        self.original_category = self.category.currentData()
        form.addRow("Category", self.category)
        if row["economic_type"] == "expense":
            note = QLabel(
                "Consistent category choices help classify other uncategorized "
                "purchases from the same merchant on this account."
            )
            note.setWordWrap(True)
            form.addRow("", note)
        self.partner = QComboBox()
        self.partner.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        if row["partner"] is not None:
            self.partner.addItem(
                "Keep link to " + _summary(rows[row["partner"]]), row["partner"]
            )
            self.partner.addItem("Unlink · keep both rows", None)
        else:
            self.partner.addItem("No confirmed link", None)
        for key in matches:
            self.partner.addItem("Link to " + _summary(rows[key]), key)
        layout.addLayout(form)
        if matches or row["partner"] is not None:
            form.addRow("Transfer", self.partner)
            note = QLabel(
                "Selecting a match and saving confirms both rows as internal transfers. Unlinking keeps their types unless edited."
            )
            note.setWordWrap(True)
            layout.addWidget(note)
        self.error = QLabel()
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        self.save = QPushButton("Save changes")
        self.save.clicked.connect(self._save)
        buttons.addWidget(self.save)
        layout.addLayout(buttons)

    def _save(self) -> None:
        old = self.row["partner"]
        partner = self.partner.currentData()
        kind = self.kind.currentData()
        category = self.category.currentData()
        merchant = self.merchant.text()
        if partner is not None and partner == old and kind != "internal_transfer":
            self.error.setText("Choose Unlink before changing the type.")
            return
        try:
            classification.save_review(
                self.conn,
                self.row["id"],
                economic_type=kind if kind != self.row["economic_type"] else None,
                category_id=category if category != self.original_category else None,
                merchant=merchant if merchant != (self.row["merchant"] or "") else None,
                unlink=old if old != partner else None,
                link=partner if old != partner else None,
            )
        except ValueError as exc:
            self.error.setText(str(exc))
            return
        except sqlite3.Error:
            self.error.setText(
                "No changes saved. Check the transfer link and try again."
            )
            return
        self.accept()


class ReviewPanel(QWidget):
    changed = Signal()

    def __init__(self, conn: sqlite3.Connection) -> None:
        super().__init__()
        self.conn = conn
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        self.queue = QComboBox()
        self.queue.addItems(
            [
                "Needs review",
                "Unresolved type",
                "Uncategorized spend",
                "Transfer match",
                "All transactions",
            ]
        )
        controls.addWidget(self.queue)
        self.count = QLabel()
        controls.addWidget(self.count, 1)
        self.edit = QPushButton("Review selected…")
        controls.addWidget(self.edit)
        layout.addLayout(controls)
        self.table = ReadOnlyTable(
            "Review",
            "Date",
            "Account",
            "Amount",
            "Description",
            "Type",
            "Merchant",
            "Category",
            "ID",
        )
        self.table.setSelectionMode(ReadOnlyTable.SelectionMode.SingleSelection)
        layout.addWidget(self.table)
        self.queue.currentIndexChanged.connect(self._render)
        self.edit.clicked.connect(self._open_selected)
        self.table.cellDoubleClicked.connect(self._open_selected)

    def refresh(self) -> None:
        self.rows = {r["id"]: r for r in imports.transactions(self.conn)}
        self.matches = classification.transfer_candidates(self.conn)
        self._render()

    def _render(self) -> None:
        self.table.setRowCount(0)
        queue = self.queue.currentText()
        for key, row in self.rows.items():
            reason = classification.review_reason(row, self.matches)
            if queue != "All transactions" and not (
                reason and queue in ("Needs review", reason)
            ):
                continue
            self.table.add_row(
                reason or (f"Linked #{row['partner']}" if row["partner"] else None),
                row["date"],
                f"{row['account']} #{row['account_id']}",
                NumericItem(row["amount"], money=True),
                row["description"],
                row["economic_type"],
                row["merchant"],
                row["category"] or "Uncategorized",
                NumericItem(key),
            )
        self.table.fit()
        count = self.table.rowCount()
        spend = [
            r for r in self.rows.values() if r["economic_type"] in ("expense", "refund")
        ]
        waiting = sum(r["category"] in (None, "Uncategorized") for r in spend)
        self.count.setText(
            f"Showing {count} of {len(self.rows)} transactions   ·   "
            f"{len(spend) - waiting} categorized purchases and refunds   ·   "
            f"{waiting} uncategorized"
        )
        self.edit.setEnabled(bool(count))
        if count:
            self.table.setCurrentCell(0, 0)

    def _open_selected(self) -> None:
        item = self.table.item(self.table.currentRow(), 8)
        if item:
            self.open_transaction(int(item.text()))

    def open_transaction(self, key: int) -> None:
        dialog = ReviewDialog(
            self, self.conn, self.rows[key], self.rows, self.matches.get(key, [])
        )
        dialog.accepted.connect(self.changed.emit)
        dialog.finished.connect(dialog.deleteLater)
        dialog.open()
