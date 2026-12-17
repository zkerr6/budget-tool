"""Account and date scope, interactive charts and matching ledger rows."""

import sqlite3
from datetime import date

from PySide6.QtCore import QDate, QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.core import reporting
from app.ui.theme import Colors
from app.ui.widgets.charts import Metric, Ranking, Trend
from app.ui.widgets.table_panel import TransactionTable
from app.utils.money import format_cents


def _amount(value: int | None) -> str:
    return format_cents(value) if value is not None else "Unavailable"


def _combo(name: str, width: int) -> QComboBox:
    combo = QComboBox()
    combo.setAccessibleName(name)
    combo.setMinimumWidth(width)
    combo.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    combo.setMaxVisibleItems(18)
    return combo


class OverviewPanel(QWidget):
    def __init__(self, conn: sqlite3.Connection) -> None:
        super().__init__()
        self.setObjectName("overview")
        self.conn = conn
        self.account_ids: set[int] | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 10, 0, 0)
        layout.setSpacing(8)
        dates = QHBoxLayout()
        self.accounts = QToolButton()
        self.accounts.setObjectName("accounts")
        self.accounts.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.accounts.setMenu(QMenu(self.accounts))
        self.accounts.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.accounts.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed
        )
        self.accounts.setMinimumWidth(125)
        dates.addWidget(self.accounts, 2)
        self.period = _combo("Period", 145)
        self.period.addItems(
            [
                "This month",
                "Previous month",
                "Last 90 days",
                "This year",
                "All activity",
                "Custom dates",
            ]
        )
        dates.addWidget(self.period, 1)
        today = QDate.currentDate()
        self.start = QDateEdit(today.addDays(1 - today.day()))
        self.end = QDateEdit(today)
        for label, field in (("From", self.start), ("Through", self.end)):
            field.setDisplayFormat("MMM d, yyyy")
            field.setCalendarPopup(True)
            field.setKeyboardTracking(False)
            field.setAccessibleName(label)
            field.setMinimumWidth(140)
            dates.addWidget(QLabel(label))
            dates.addWidget(field)
            field.dateChanged.connect(self._custom)
        self.period.activated.connect(self._preset)
        self.all_dates = QPushButton("Show all activity")
        self.all_dates.clicked.connect(self._all_activity)
        dates.addWidget(self.all_dates)
        layout.addLayout(dates)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setObjectName("secondary")
        self.status.setWordWrap(True)
        summary = QHBoxLayout()
        summary.addWidget(self.status, 1)
        self.comparison = QLabel()
        self.comparison.setObjectName("secondary")
        summary.addWidget(self.comparison)
        layout.addLayout(summary)
        totals = QHBoxLayout()
        self.spend = Metric(interactive=True)
        self.income = Metric(interactive=True)
        self.surplus = Metric()
        self.rate = Metric()
        self.average = Metric()
        self.largest = Metric()
        self.categorized = Metric()
        self.spend.setChecked(True)
        for widget in (
            self.spend,
            self.income,
            self.surplus,
            self.rate,
            self.average,
            self.largest,
            self.categorized,
        ):
            totals.addWidget(widget, 1)
        for button in (self.spend, self.income):
            button.clicked.connect(self._clear)
        layout.addLayout(totals)

        charts = QHBoxLayout()
        self.trend = Trend()
        self.categories = Ranking(Colors.SUCCESS)
        self.merchants = Ranking(Colors.BLUE)
        charts.addWidget(self.trend, 12)
        charts.addWidget(self.categories, 10)
        charts.addWidget(self.merchants, 10)
        layout.addLayout(charts, 5)
        self.trend.selected.connect(self._zoom)
        filters = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Search transactions…")
        self.search.setAccessibleName("Search descriptions, merchants and categories")
        filters.addWidget(self.search, 4)
        self.category = _combo("Category", 140)
        self.merchant = _combo("Merchant", 145)
        for combo in (self.category, self.merchant):
            filters.addWidget(combo, 3)
            combo.currentIndexChanged.connect(self._detail)
        self.categories.selected.connect(
            lambda i: self._pick(self.category, self.categories, i)
        )
        self.merchants.selected.connect(
            lambda i: self._pick(self.merchant, self.merchants, i)
        )
        self.search.textChanged.connect(self._detail)
        self.uncategorized = QPushButton()
        self.uncategorized.setCheckable(True)
        self.uncategorized.clicked.connect(self._uncategorized)
        filters.addWidget(self.uncategorized)
        self.clear = QPushButton("Clear filters")
        self.clear.clicked.connect(self._clear)
        filters.addWidget(self.clear)
        layout.addLayout(filters)
        self.caption = QLabel()
        self.caption.setObjectName("secondary")
        self.caption.setWordWrap(True)
        layout.addWidget(self.caption)
        self.details = TransactionTable()
        self.details.setMinimumHeight(105)
        layout.addWidget(self.details, 6)

    def _accounts(self) -> None:
        names = dict(
            self.conn.execute("SELECT id, name FROM accounts ORDER BY name, id")
        )
        self.has_accounts = bool(names)
        if self.account_ids is not None:
            self.account_ids = self.account_ids.intersection(names) or None
        menu = self.accounts.menu()
        menu.clear()
        menu.addAction("All accounts", lambda: self._select(None))
        menu.addSeparator()
        for key, name in names.items():
            action = menu.addAction(f"{name} (#{key})")
            action.setCheckable(True)
            action.setChecked(self.account_ids is not None and key in self.account_ids)
            action.triggered.connect(lambda checked, k=key: self._select(k))
        label = "All accounts"
        if self.account_ids:
            label = (
                names[next(iter(self.account_ids))]
                if len(self.account_ids) == 1
                else f"{len(self.account_ids)} accounts"
            )
        self.accounts.setToolTip(label)
        self.accounts.setText(
            self.accounts.fontMetrics().elidedText(
                label, Qt.TextElideMode.ElideRight, max(100, self.accounts.width() - 35)
            )
        )

    def _select(self, key: int | None) -> None:
        self.account_ids = (
            None if key is None else ((self.account_ids or set()) ^ {key}) or None
        )
        self.refresh()

    def _custom(self) -> None:
        self.period.setCurrentText("Custom dates")
        self.refresh()

    def _dates(self, start: QDate, end: QDate) -> None:
        with QSignalBlocker(self.start), QSignalBlocker(self.end):
            self.start.setDate(start)
            self.end.setDate(end)

    def _all_activity(self) -> None:
        self.period.setCurrentText("All activity")
        self._clear()
        self.refresh()

    def _preset(self) -> None:
        today = QDate.currentDate()
        first = today.addDays(1 - today.day())
        preset = self.period.currentText()
        if preset == "This month":
            self._dates(first, today)
        elif preset == "Previous month":
            self._dates(first.addMonths(-1), first.addDays(-1))
        elif preset == "Last 90 days":
            self._dates(today.addDays(-89), today)
        elif preset == "This year":
            self._dates(QDate(today.year(), 1, 1), today)
        elif preset == "Custom dates":
            self.start.setFocus()
        self.refresh()

    def _zoom(self, index: int) -> None:
        period = self.trend.intervals[index]
        self._dates(
            QDate.fromString(period.start.isoformat(), Qt.DateFormat.ISODate),
            QDate.fromString(period.end.isoformat(), Qt.DateFormat.ISODate),
        )
        self._custom()

    def refresh(self) -> None:
        self._accounts()
        if self.period.currentText() == "All activity":
            bounds = reporting.activity_range(self.conn, self.account_ids)
            if bounds:
                self._dates(*(QDate(d.year, d.month, d.day) for d in bounds))
        start, end = self.start.date(), self.end.date()
        valid = start <= end
        for widget in (
            self.spend,
            self.income,
            self.surplus,
            self.rate,
            self.average,
            self.largest,
            self.categorized,
            self.trend,
            self.categories,
            self.merchants,
            self.search,
            self.category,
            self.merchant,
            self.uncategorized,
            self.clear,
            self.caption,
            self.details,
        ):
            widget.setVisible(valid)
        if not valid:
            self.status.setText("Choose a start date on or before the end date.")
            self.comparison.clear()
            return
        self.first = date(*start.getDate())
        self.last = date(*end.getDate())
        data = self.data = reporting.report(
            self.conn, self.first, self.last, self.account_ids
        )
        coverage = "Full coverage"
        if data.missing:
            coverage = "Recorded activity · Incomplete coverage for " + ", ".join(
                data.missing
            )
        if not self.has_accounts:
            coverage = "Import a statement to start tracking your spending"
        status = f"{coverage}   ·   Transaction dates   ·   {data.unresolved} unresolved types"
        if data.card_only:
            status += "   ·   Income and surplus require checking"
        self.status.setText(status)
        self._compare()
        self.spend.show_value(
            "Card spending" if data.card_only else "Net spending", _amount(data.net)
        )
        self.income.show_value("Take-home income", _amount(data.income))
        self.income.setEnabled(data.income is not None)
        if not self.income.isEnabled():
            self.spend.setChecked(True)
        self.surplus.show_value("Tracked surplus", _amount(data.surplus))
        self.rate.show_value(
            "Surplus rate",
            f"{data.rate:.2%}" if data.rate is not None else "Unavailable",
        )
        for widget in (self.income, self.surplus, self.rate):
            widget.setVisible(not data.card_only)
        for widget in (self.average, self.largest, self.categorized):
            widget.setVisible(data.card_only)
        if data.card_only:
            self.average.show_value("Average purchase", _amount(data.average_purchase))
            self.largest.show_value(
                "Largest purchase", _amount(max(data.purchases, default=None))
            )
            progress = (
                f"{data.categorized} of {len(data.spending)}" if data.spending else "—"
            )
            self.categorized.show_value("Categorized", progress)
        self._choices()
        self._detail()

    def _compare(self) -> None:
        self.comparison.clear()
        self.comparison.setToolTip("")
        window = reporting.prior_month_window(self.first, self.last, date.today())
        if not window or not self.has_accounts:
            return
        previous = reporting.report(self.conn, *window, self.account_ids)
        change = reporting.spending_change(self.data, previous)
        if change is None:
            self.comparison.setText("Prior month unavailable")
            self.comparison.setToolTip(
                "Both periods need complete coverage and resolved transaction types."
            )
            return
        first, last = window
        label = f"{first:%b} 1–{last.day}"
        difference = "Spending unchanged"
        if change:
            direction = "more" if change > 0 else "less"
            difference = f"{format_cents(abs(change))} {direction} spent"
        self.comparison.setText(f"{difference} vs {label}")
        self.comparison.setToolTip(f"Previous net spending {_amount(previous.net)}")

    def _choices(self) -> None:
        rows = self.data.spending if self.spend.isChecked() else self.data.earnings
        for combo, field in ((self.category, "category"), (self.merchant, "merchant")):
            values = sorted(
                {reporting.group_name(row, field) for row in rows}, key=str.casefold
            )
            old = combo.currentData()
            with QSignalBlocker(combo):
                combo.clear()
                combo.addItem(
                    "All categories" if field == "category" else "All merchants", ""
                )
                for name in values:
                    combo.addItem(name, name)
                combo.setCurrentIndex(max(0, combo.findData(old)))
        missing = len(self.data.spending) - self.data.categorized
        self.uncategorized.setText(f"Uncategorized ({missing})")
        self.uncategorized.setEnabled(bool(missing))
        self.uncategorized.setVisible(self.spend.isChecked())

    def _pick(self, combo: QComboBox, chart: Ranking, index: int) -> None:
        value = chart.items[index][0]
        combo.setCurrentIndex(
            0 if combo.currentData() == value else combo.findData(value)
        )

    def _uncategorized(self, checked: bool) -> None:
        if checked:
            with QSignalBlocker(self.merchant), QSignalBlocker(self.search):
                self.merchant.setCurrentIndex(0)
                self.search.clear()
        self.category.setCurrentIndex(
            self.category.findData("Uncategorized") if checked else 0
        )

    def _clear(self) -> None:
        with (
            QSignalBlocker(self.category),
            QSignalBlocker(self.merchant),
            QSignalBlocker(self.search),
        ):
            self.category.setCurrentIndex(0)
            self.merchant.setCurrentIndex(0)
            self.search.clear()
        if self.start.date() <= self.end.date():
            self._choices()
            self._detail()

    def _detail(self) -> None:
        income = self.income.isChecked()
        base = self.data.earnings if income else self.data.spending
        cat, merchant = self.category.currentData(), self.merchant.currentData()
        query = self.search.text()
        self.uncategorized.setChecked(cat == "Uncategorized")
        self.clear.setEnabled(bool(cat or merchant or query))
        searched = reporting.detail_rows(base, query=query)
        rows = reporting.detail_rows(searched, cat, merchant)
        self.categories.groups(
            "By category",
            reporting.breakdown(
                reporting.detail_rows(searched, merchant=merchant),
                "category",
                income=income,
            ),
            cat,
        )
        self.merchants.groups(
            "Income sources" if income else "Top merchants",
            reporting.breakdown(
                reporting.detail_rows(searched, category=cat), "merchant", income=income
            ),
            merchant,
        )
        scale, intervals = reporting.timeline(
            rows, self.first, self.last, income=income
        )
        self.trend.buckets(
            scale + (" income" if income else " net spending"), intervals
        )
        gross = sum(max(0, r["amount"]) for r in rows)
        refunds = -sum(min(0, r["amount"]) for r in rows)
        summary = (
            f"Income {format_cents(refunds-gross)}"
            if income
            else f"Purchases {format_cents(gross)}   ·   Refunds {format_cents(refunds)}   ·   Net {format_cents(gross-refunds)}"
        )
        if not rows:
            summary = (
                "No matching transactions" if base else "No activity in this period"
            )
        count = "1 row" if len(rows) == 1 else f"{len(rows)} rows"
        self.caption.setText(
            f"{count}   ·   {summary}   ·   Double-click a row to review"
        )
        self.details.show_rows(rows)
