"""Exercise the dashboard with real Qt events against a temporary ledger."""

import os
import subprocess
import sys
from contextlib import closing
from pathlib import Path

from PySide6.QtCore import QDate, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.core.db import get_connection, run_migrations
from app.ui.main_window import MainWindow
from app.ui.widgets.charts import Chart
from app.ui.widgets.review_panel import ReviewDialog
from tests.core.test_reporting import populate


def test_dashboard_desktop(tmp_path: Path) -> None:
    subprocess.run(
        [sys.executable, "-m", "tests.test_dashboard", str(tmp_path / "demo.db")],
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
        check=True,
        timeout=30,
    )


def drive(path: Path) -> None:
    app = QApplication([])

    def click(chart: Chart, index: int) -> None:
        app.processEvents()
        center = chart.hits[index][0].center().toPoint()
        QTest.mouseClick(chart, Qt.MouseButton.LeftButton, pos=center)
        app.processEvents()

    with closing(get_connection(path)) as db:
        run_migrations(db)
        populate(db)
        window = MainWindow(db)
        window.resize(1024, 680)
        window.show()
        app.processEvents()
        view = window.overview
        view.all_dates.click()
        assert view.details.rowCount() == 4 and "$929.99" in view.surplus.text()
        assert "Prior month unavailable" in view.comparison.text()
        view.income.click()
        assert view.details.rowCount() == 1 and "$1,000.00" in view.caption.text()
        view.accounts.menu().actions()[3].trigger()
        assert view.account_ids == {1} and view.spend.isChecked()
        assert "3 of 4" in view.categorized.text()
        assert view.average.isVisible() and not view.income.isVisible()
        assert "Showing 3 of 7" in window.review.count.text()
        window.review.queue.setCurrentText("Uncategorized spend")
        assert "Showing 1 of 7" in window.review.count.text()
        click(view.categories, 0)
        assert (
            view.category.currentData() == "Groceries" and view.details.rowCount() == 2
        )
        assert "$40.00" in view.caption.text() and "$70.01" in view.spend.text()
        click(view.merchants, 0)
        assert view.merchant.currentData() == "Kroger"
        view.search.setText("refund")
        assert view.details.rowCount() == 1 and "-$10.00" in view.caption.text()
        view.clear.click()
        assert view.details.rowCount() == 4
        click(view.trend, 11)
        assert view.start.date() == view.end.date() == QDate(2024, 2, 12)
        assert "-$10.00" in view.spend.text()
        view.start.setDate(QDate(2024, 3, 1))
        assert "Choose" in view.status.text() and view.details.isHidden()
        view.all_dates.click()
        view.uncategorized.click()
        assert view.details.rowCount() == 1
        view.details.cellDoubleClicked.emit(0, 1)
        app.processEvents()
        dialog = app.activeModalWidget()
        assert isinstance(dialog, ReviewDialog)
        dialog.category.setCurrentText("Shopping")
        dialog.save.click()
        app.processEvents()
        assert "4 of 4" in view.categorized.text()
        assert not view.uncategorized.isEnabled() and view.details.rowCount() == 4
        assert "Showing 0 of 7" in window.review.count.text()
        view.accounts.menu().actions()[0].trigger()
        assert view.account_ids is None and view.income.isVisible()
        with db:
            db.execute("UPDATE imports SET coverage_start='2024-01-01'")
        view.period.setCurrentText("Custom dates")
        view.refresh()
        assert "$70.01 more spent" in view.comparison.text()
        window.close()


if __name__ == "__main__":
    drive(Path(sys.argv[1]))
