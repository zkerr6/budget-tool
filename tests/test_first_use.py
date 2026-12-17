"""Run main.py in separate processes for the original and restored ledgers."""

import os
import runpy
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import date
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QDate, Qt, QTimer
from PySide6.QtWidgets import QApplication, QFileDialog, QLineEdit

from app.core.db import get_connection
from app.core.reporting import report
from app.ui.main_window import MainWindow
from app.ui.widgets.csv_mapping import CsvMappingDialog
from app.ui.widgets.import_panel import ImportDialog
from app.ui.widgets.review_panel import ReviewDialog
from tests.test_card_desktop import cell


def dump(directory: Path) -> list[str]:
    with closing(sqlite3.connect(directory / "cashcompass.db")) as conn:
        assert conn.execute("SELECT count(*) FROM source_observations").fetchone() == (
            5,
        )
        assert conn.execute("SELECT count(*) FROM transfer_links").fetchone() == (1,)
        assert conn.execute(
            "SELECT merchant FROM transactions WHERE merchant_overridden AND category_overridden"
        ).fetchall() == [("Trial Market",)]
        return list(conn.iterdump())


def test_first_use(tmp_path: Path) -> None:
    original = tmp_path / "original"
    restored = tmp_path / "restored"
    backup = tmp_path / "snapshot.db"

    def run(module: str, *args: str | Path, data: Path = original) -> None:
        subprocess.run(
            [sys.executable, "-m", module, *args],
            env={
                **os.environ,
                "QT_QPA_PLATFORM": "offscreen",
                "CASHCOMPASS_DATA_DIR": str(data),
            },
            check=True,
            timeout=40,
        )

    run("tests.reference_month", tmp_path / "samples")
    run("tests.test_first_use", "initial")
    expected = dump(original)
    run("app.core.backup", "backup", backup)
    run("app.core.backup", "restore", backup, restored)
    assert dump(restored) == expected
    run("tests.test_first_use", "restart", data=restored)
    assert dump(restored) == dump(original) == expected

    # Withdraw just the checking coverage in a disposable, rolled-back transaction.
    with closing(get_connection(restored / "cashcompass.db")) as conn:
        start, end = date(2024, 2, 1), date(2024, 2, 29)
        full = report(conn, start, end)
        assert (full.net, full.income, full.surplus) == (15000, 300000, 285000)
        conn.execute(
            """UPDATE imports SET status='legacy', validation_state='unknown',
               coverage_start=NULL, coverage_end=NULL WHERE validation_state='confirmed_csv'"""
        )
        partial = report(conn, start, end)
        assert partial.missing == ["Trial Checking (#2)"]
        assert partial.net == 15000 and partial.income == 300000
        assert partial.surplus is None and partial.rate is None
        conn.rollback()
    assert dump(restored) == expected


def drive(initial: bool) -> None:
    samples = Path(os.environ["CASHCOMPASS_DATA_DIR"]).parent / "samples"
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)
    execute = QApplication.exec

    def loop() -> int:
        (window,) = [
            w for w in QApplication.topLevelWidgets() if isinstance(w, MainWindow)
        ]
        view = window.overview
        view.start.setDate(QDate(2024, 2, 1))
        view.end.setDate(QDate(2024, 2, 29))
        cases = ["card.pdf", "checking.csv"]
        errors = []
        timer = QTimer()
        rejected = edited = linked = finished = False
        case = ""

        def step() -> None:
            nonlocal case, rejected, edited, linked, finished
            modal = QApplication.activeModalWidget()
            if isinstance(modal, QFileDialog):
                editor = modal.findChild(QLineEdit, "fileNameEdit")
                assert editor
                editor.setText(str(samples / case))
                modal.accept()
            elif isinstance(modal, CsvMappingDialog) and not modal.job:
                if modal.error.text():
                    assert initial and not rejected and "outside" in modal.error.text()
                    assert (
                        window.conn.execute("SELECT count(*) FROM imports").fetchone()[
                            0
                        ]
                        == 1
                    )
                    rejected = True
                modal.date.setCurrentText("Date")
                modal.description.setCurrentText("Description")
                modal.amount.setCurrentText("Amount")
                modal.start.setText("2024-02-01")
                modal.end.setText(
                    "2024-02-19" if initial and not rejected else "2024-02-29"
                )
                modal.preview.click()
            elif isinstance(modal, ImportDialog):
                if initial:
                    modal.name.setText(
                        "Trial Card" if case == "card.pdf" else "Trial Checking"
                    )
                    if case == "checking.csv":
                        modal.confirm.click()
                    assert modal.commit.isEnabled()
                    modal.commit.click()
                    assert not modal.error.text()
                else:
                    assert "Already imported" in modal.notice.text()
                    assert not modal.commit.isEnabled()
                    modal.reject()
                case = ""
            elif isinstance(modal, ReviewDialog):
                if not linked:
                    assert modal.partner.count() == 2
                    modal.partner.setCurrentIndex(1)
                    linked = True
                else:
                    modal.merchant.setText("Trial Market")
                    modal.category.setCurrentText("Shopping")
                    edited = True
                modal.save.click()
                assert not modal.error.text()
            elif modal is None and window.job is None:
                assert not case
                if cases:
                    if initial and len(cases) == 1:
                        assert "$150.00" in view.spend.text()
                        assert "Unavailable" in view.surplus.text()
                    case = cases.pop(0)
                    QTimer.singleShot(0, window.import_action.trigger)
                    return
                window.tabs.setCurrentWidget(window.history)
                assert window.history.rowCount() == window.coverage.rowCount() == 2
                assert window.transactions.rowCount() == 5
                if initial and not linked:
                    table = window.transactions
                    index = next(
                        i for i in range(5) if cell(table, i, 1) == "Card payment"
                    )
                    window.tabs.setCurrentWidget(table)
                    QTimer.singleShot(0, lambda: table.cellDoubleClicked.emit(index, 1))
                    return
                window.tabs.setCurrentWidget(view)
                assert "Full coverage" in view.status.text()
                assert "$150.00" in view.spend.text()
                assert "$3,000.00" in view.income.text()
                assert "$2,850.00" in view.surplus.text()
                assert "95.00%" in view.rate.text()
                view.income.click()
                assert view.details.rowCount() == 1
                view.spend.click()
                assert view.details.rowCount() == 2
                assert [cell(view.details, i, 2) for i in range(2)] == [
                    "-$50.00",
                    "$200.00",
                ]
                if initial and not edited:
                    assert rejected
                    QTimer.singleShot(
                        0, lambda: view.details.cellDoubleClicked.emit(1, 1)
                    )
                    return
                assert cell(view.details, 1, 6) == "Trial Market"
                assert cell(view.details, 1, 7) == "Shopping"
                view.end.setDate(QDate(2024, 3, 1))
                assert (
                    "Unavailable" in view.surplus.text()
                    and "Unavailable" in view.rate.text()
                )
                assert "$150.00" in view.spend.text()
                finished = True
                timer.stop()
                window.close()

        def tick() -> None:
            try:
                step()
            except Exception as exc:
                errors.append(exc)
                timer.stop()
                QApplication.exit(1)

        timer.timeout.connect(tick)
        timer.start(30)
        result = execute()
        if errors:
            raise errors[0]
        assert finished
        return result

    with patch.object(QApplication, "exec", staticmethod(loop)):
        runpy.run_path("main.py", run_name="__main__")


if __name__ == "__main__":
    drive(sys.argv[1] == "initial")
