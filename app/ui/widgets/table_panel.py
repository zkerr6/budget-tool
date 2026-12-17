"""Read-only ledger and import history."""

import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QTableWidget, QTableWidgetItem

from app.core import imports
from app.utils.money import format_cents


class NumericItem(QTableWidgetItem):
    def __init__(self, value: int, *, money: bool = False) -> None:
        super().__init__(format_cents(value) if money else str(value))
        self.value = value
        self.setTextAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )

    def __lt__(self, other: QTableWidgetItem) -> bool:
        if isinstance(other, NumericItem):
            return self.value < other.value
        return self.text() < other.text()


class ReadOnlyTable(QTableWidget):
    def __init__(self, *headers: str) -> None:
        super().__init__(0, len(headers))
        self.setHorizontalHeaderLabels(headers)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setAlternatingRowColors(True)
        self.verticalHeader().hide()
        self.horizontalHeader().setStretchLastSection(True)

    def add_row(self, *values: str | None | QTableWidgetItem) -> None:
        row = self.rowCount()
        self.insertRow(row)
        for col, value in enumerate(values):
            item = (
                value
                if isinstance(value, QTableWidgetItem)
                else QTableWidgetItem(value or "—")
            )
            item.setToolTip(item.text())
            self.setItem(row, col, item)

    def fit(self) -> None:
        self.resizeColumnsToContents()
        self.resizeRowsToContents()


def _account(row: sqlite3.Row) -> str:
    return f"{row['account']} · {row['institution']} #{row['account_id']}"


class TransactionTable(ReadOnlyTable):
    def __init__(self) -> None:
        super().__init__(
            "Date",
            "Description",
            "Amount",
            "Account",
            "Posted",
            "Type",
            "Merchant",
            "Category",
            "ID",
            "Sources",
        )
        self.sortItems(0, Qt.SortOrder.DescendingOrder)

    def refresh(self, conn: sqlite3.Connection) -> None:
        self.show_rows(imports.transactions(conn))

    def show_rows(self, rows: list[sqlite3.Row]) -> None:
        self.setSortingEnabled(False)
        self.setRowCount(0)
        for row in rows:
            self.add_row(
                row["date"],
                row["description"],
                NumericItem(row["amount"], money=True),
                _account(row),
                row["post_date"],
                row["economic_type"],
                row["merchant"],
                row["category"] or "Uncategorized",
                NumericItem(row["id"]),
                row["sources"] or "Unknown",
            )
        self.fit()
        self.setSortingEnabled(True)


class CoverageTable(ReadOnlyTable):
    def __init__(self) -> None:
        super().__init__("Account", "Coverage", "From", "Through (inclusive)")

    def refresh(self, conn: sqlite3.Connection) -> None:
        self.setRowCount(0)
        for period in imports.coverage(conn):
            self.add_row(
                f"{period.account} (#{period.account_id})",
                period.status,
                period.start.isoformat() if period.start else None,
                period.end.isoformat() if period.end else None,
            )
        self.fit()


class HistoryTable(ReadOnlyTable):
    def __init__(self) -> None:
        super().__init__(
            "Import",
            "Account",
            "Validation",
            "From",
            "Through",
            "Rows",
            "File",
            "Parser",
            "Version",
            "Imported (UTC)",
        )
        self.sortItems(9, Qt.SortOrder.DescendingOrder)

    def refresh(self, conn: sqlite3.Connection) -> None:
        self.setSortingEnabled(False)
        self.setRowCount(0)
        for row in imports.history(conn):
            payroll = row["account_id"] is None
            identifier = NumericItem(row["id"])
            if payroll:
                identifier.setText(f"P{row['id']}")
            self.add_row(
                identifier,
                f"Payroll · {row['institution']}" if payroll else _account(row),
                row["validation_state"],
                "No coverage" if payroll else row["coverage_start"] or "Unknown",
                None if payroll else row["coverage_end"] or "Unknown",
                NumericItem(row["tx_count"]) if row["tx_count"] is not None else None,
                row["filename"],
                row["parser"],
                row["parser_version"],
                row["imported_at"],
            )
        self.fit()
        self.setSortingEnabled(True)
