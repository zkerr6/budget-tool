"""Pay-date scoped payroll. Only a bank statement can create cash flow."""

import sqlite3
from datetime import date
from functools import partial

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.core import payroll
from app.core.reporting import Interval
from app.ingestors.base import StatementError
from app.ui.theme import Colors
from app.ui.widgets.charts import Metric, Ranking, Trend
from app.ui.widgets.table_panel import NumericItem, ReadOnlyTable
from app.utils.money import format_cents


def _display(section: str, label: str) -> str:
    if section == "Taxes":
        meaning = {
            "fed med/ee": "Medicare",
            "fed oasdi/ee": "Social Security",
            "fed withholding": "Federal income tax",
        }.get(label.casefold())
        if meaning:
            return f"{meaning} · {label}"
    return label


class PayrollPanel(QWidget):
    def __init__(self, conn: sqlite3.Connection) -> None:
        super().__init__()
        self.conn = conn
        self.checks: list[sqlite3.Row] = []
        self.filtered: list[sqlite3.Row] = []
        self.category = ""
        self.custom = False
        layout = QVBoxLayout(self)
        filters = QHBoxLayout()
        self.period = QComboBox()
        self.period.setMinimumContentsLength(29)
        self.period.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        filters.addWidget(QLabel("Pay period"))
        filters.addWidget(self.period, 1)
        self.start, self.end = QDateEdit(), QDateEdit()
        for name, editor in (("Paid from", self.start), ("Through", self.end)):
            editor.setCalendarPopup(True)
            editor.setDisplayFormat("yyyy-MM-dd")
            editor.setKeyboardTracking(False)
            editor.dateChanged.connect(self._dates)
            filters.addWidget(QLabel(name))
            filters.addWidget(editor)
        clear = QPushButton("Show all")
        clear.clicked.connect(self.reset)
        filters.addWidget(clear)
        layout.addLayout(filters)
        self.caption = QLabel()
        layout.addWidget(self.caption)
        cards = QHBoxLayout()
        self.metrics = {}
        for name in (
            "Gross pay",
            "Net pay",
            "Taxes",
            "Deductions",
            "Retirement",
            "Employer",
        ):
            metric = Metric()
            self.metrics[name] = metric
            cards.addWidget(metric)
        layout.addLayout(cards)
        charts = QHBoxLayout()
        self.trend = Trend()
        self.ranking = Ranking(Colors.BLUE)
        charts.addWidget(self.trend, 3)
        charts.addWidget(self.ranking, 2)
        layout.addLayout(charts)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        self.detail = ReadOnlyTable("Section", "Payroll item", "Recorded amount")
        self.ytd = ReadOnlyTable("Section", "Printed item", "Year to date", "Source")
        self.bank = ReadOnlyTable(
            "Paid", "Allocation", "Net", "Checking deposit", "Action"
        )
        self.bank.horizontalHeader().setStretchLastSection(False)
        self.bank.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.ResizeMode.Stretch
        )
        self.summary = ReadOnlyTable(
            "Pay date", "Period", "Gross", "Taxes", "Deductions", "Net", "Bank links"
        )
        for table, title in (
            (self.detail, "Breakdown"),
            (self.summary, "Paychecks"),
            (self.ytd, "Year to date"),
            (self.bank, "Deposits"),
        ):
            self.tabs.addTab(table, title)
        self.period.currentIndexChanged.connect(self._period)
        self.trend.selected.connect(self._zoom)
        self.ranking.selected.connect(self._filter)
        self.summary.cellDoubleClicked.connect(lambda row, col: self._zoom(row))

    def _zoom(self, index: int) -> None:
        self.period.setCurrentIndex(self.period.findData(self.filtered[index]["id"]))

    def _filter(self, index: int) -> None:
        name = self.ranking.items[index][0]
        self.category = "" if self.category == name else name
        self.tabs.setCurrentWidget(self.detail)
        self._render()

    def _dates(self) -> None:
        self.custom = True
        self.period.setCurrentIndex(0)
        self._period()

    def _period(self) -> None:
        self.category = ""
        self._render()

    def reset(self) -> None:
        self.custom = False
        self.category = ""
        self.period.setCurrentIndex(0)
        self.refresh()

    def refresh(self) -> None:
        selected = self.period.currentData()
        self.checks = payroll.periods(self.conn)
        self.period.blockSignals(True)
        self.period.clear()
        self.period.addItem("All pay periods")
        for r in reversed(self.checks):
            self.period.addItem(
                f"{r['period_start']} – {r['period_end']}  ·  P{r['id']}", r["id"]
            )
        self.period.setCurrentIndex(max(0, self.period.findData(selected)))
        self.period.blockSignals(False)
        if not self.custom:
            for editor, index in ((self.start, 0), (self.end, -1)):
                editor.blockSignals(True)
                editor.setDate(
                    QDate.fromString(self.checks[index]["pay_date"], "yyyy-MM-dd")
                    if self.checks
                    else QDate.currentDate()
                )
                editor.blockSignals(False)
        self._render()

    def _render(self) -> None:
        key = self.period.currentData()
        first, last = (
            editor.date().toString("yyyy-MM-dd") for editor in (self.start, self.end)
        )
        if key:
            self.filtered = [r for r in self.checks if r["id"] == key]
            for editor in (self.start, self.end):
                editor.setEnabled(False)
        else:
            for editor in (self.start, self.end):
                editor.setEnabled(True)
            self.filtered = [r for r in self.checks if first <= r["pay_date"] <= last]
        result = payroll.report(self.conn, self.filtered)
        for name, metric in self.metrics.items():
            metric.show_value(
                "Employer benefits" if name == "Employer" else name,
                (
                    format_cents(result.amounts[name])
                    if name in result.amounts
                    else "Unavailable"
                ),
            )
        confirmed = sum(1 for a in result.allocations if a["transaction_id"])
        count = len(self.filtered)
        self.caption.setText(
            "Import a selectable-text TriNet earnings statement to see payroll."
            if not self.checks
            else (
                "Check the date range. No matching paychecks."
                if not self.filtered
                else f"{count} paycheck{'s' if count!=1 else ''}   ·   {confirmed} of {len(result.allocations)} deposits linked   ·   Only bank income counts in Overview. Retirement is included in deductions."
            )
        )
        intervals = []
        for r in self.filtered:
            day = date.fromisoformat(r["pay_date"])
            intervals.append(Interval(day, day, r["gross"], 1))
        self.trend.buckets(
            "Gross vs take-home by pay date",
            intervals,
            [r["net"] for r in self.filtered],
        )
        groups: list[tuple[str, int]] = [
            (s, result.amounts[s])
            for s in (
                "Taxes",
                "Before tax",
                "After tax",
                "Taxable benefits",
                "Non-taxable benefits",
            )
            if s in result.amounts
        ]
        self.ranking.groups("Employee costs & employer benefits", groups, self.category)
        for table in (self.detail, self.ytd, self.summary, self.bank):
            table.setRowCount(0)
        for (section, label), value in result.breakdown.items():
            if not self.category or section == self.category:
                self.detail.add_row(
                    section, _display(section, label), NumericItem(value, money=True)
                )
        if not self.category:
            for name in ("Retirement", "Employer retirement", "Fed taxable gross"):
                if name in result.amounts:
                    self.detail.add_row(
                        (
                            "Included above"
                            if name != "Fed taxable gross"
                            else "Reference"
                        ),
                        name,
                        NumericItem(result.amounts[name], money=True),
                    )
        self.tabs.setTabText(
            0,
            (
                self.category + " · select again to clear"
                if self.category
                else "Breakdown"
            ),
        )
        self.tabs.setTabText(
            2,
            (
                "YTD · " + self.filtered[-1]["pay_date"]
                if self.filtered
                else "Year to date"
            ),
        )
        self.tabs.setTabText(3, f"Deposits · {confirmed}/{len(result.allocations)}")
        for i in result.snapshot:
            self.ytd.add_row(
                i["section"],
                _display(i["section"], i["label"]),
                NumericItem(i["ytd"], money=True),
                i["locator"],
            )
        by_check: dict[int, list[sqlite3.Row]] = {}
        for allocation in result.allocations:
            by_check.setdefault(allocation["paycheck_id"], []).append(allocation)
        for r in self.filtered:
            links = by_check.get(r["id"], [])
            self.summary.add_row(
                r["pay_date"],
                f"P{r['id']} · {r['period_start']} – {r['period_end']}",
                *(
                    NumericItem(r[k], money=True)
                    for k in ("gross", "taxes", "deductions", "net")
                ),
                f"{sum(bool(a['transaction_id']) for a in links)} / {len(links)}",
            )
        for index, a in enumerate(result.allocations):
            self._deposit(index, a)
        for table in (self.detail, self.summary, self.ytd, self.bank):
            table.fit()
        self.bank.setColumnWidth(4, 105)

    def _deposit(self, index: int, a: sqlite3.Row) -> None:
        key = a["id"]
        linked = a["transaction_id"]
        description = (
            f"#{linked} · {a['account']} · {a['date']} · {a['economic_type']} · {a['description']}"
            if linked
            else "Unmatched · import checking or review type"
        )
        self.bank.add_row(
            a["pay_date"],
            f"P{a['paycheck_id']} · {a['label']}",
            NumericItem(a["amount"], money=True),
            description,
            None,
        )
        button = QPushButton("Unlink" if linked else "Confirm")
        combo = QComboBox()
        if not linked:
            options = payroll.candidates(self.conn, key)
            if not options:
                return
            combo.addItem(
                f"Review {len(options)} possible match{'es' if len(options)!=1 else ''}…"
            )
            for c in options:
                combo.addItem(
                    f"#{c['transaction_id']} · {c['account']} · {c['date']} · {c['economic_type']} · {c['description']}",
                    c["transaction_id"],
                )
            button.setEnabled(False)
            combo.currentIndexChanged.connect(lambda i: button.setEnabled(i > 0))
            self.bank.setCellWidget(index, 3, combo)
        button.clicked.connect(partial(self._confirm, key, combo))
        self.bank.setCellWidget(index, 4, button)

    def _confirm(self, key: int, combo: QComboBox) -> None:
        try:
            payroll.match(self.conn, key, combo.currentData())
        except (StatementError, sqlite3.Error):
            QMessageBox.warning(
                self,
                "Cannot update match",
                "Check the deposit and try again. A deposit can only be linked once.",
            )
        self.refresh()
