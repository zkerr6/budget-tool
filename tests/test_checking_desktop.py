"""Exercise CSV mapping and confirmation through main.py with disposable data."""

import os
import runpy
import subprocess
import sys
import threading
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QFileDialog, QLineEdit

from app.core import imports
from app.ingestors.checking_csv import Convention, CsvFile, CsvMapping
from app.ui.main_window import MainWindow
from app.ui.widgets.csv_mapping import CsvMappingDialog
from app.ui.widgets.import_panel import ImportDialog
from tests.test_card_desktop import cell


def test_checking_desktop(tmp_path: Path) -> None:
    (tmp_path / "signed.csv").write_text(
        "When,Details,Dollars,Code\n"
        "02/02/2024,Payroll,3000.00,A1\n"
        "02/03/2024,Market,-15.25,A2\n"
        "02/05/2024,Card payment,-200.00,A3\n"
    )
    (tmp_path / "split.csv").write_text(
        "When,Details,Out,In\n02/25/2024,Fee,5,\n02/26/2024,Deposit,,25\n"
    )
    for phase in ("import", "restart"):
        subprocess.run(
            [sys.executable, "-m", "tests.test_checking_desktop", phase],
            env={
                **os.environ,
                "QT_QPA_PLATFORM": "offscreen",
                "CASHCOMPASS_DATA_DIR": str(tmp_path),
            },
            check=True,
            timeout=30,
        )
        assert (tmp_path / "cashcompass.db").is_file()


def drive(phase: str) -> None:
    directory = Path(os.environ["CASHCOMPASS_DATA_DIR"])
    cases = ["signed", "split"] if phase == "import" else ["signed"]
    original_exec = QApplication.exec
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)
    stage = imports.stage_csv

    def check_thread(
        source: CsvFile, mapping: CsvMapping, start: str, end: str
    ) -> imports.StagedFile:
        assert threading.current_thread() is not threading.main_thread()
        return stage(source, mapping, start, end)

    def event_loop() -> int:
        (window,) = [
            w for w in QApplication.topLevelWidgets() if isinstance(w, MainWindow)
        ]
        timer = QTimer()
        case = ""
        errors = []

        def step() -> None:
            nonlocal case
            modal = QApplication.activeModalWidget()
            if isinstance(modal, QFileDialog):
                assert "*.csv" in modal.selectedNameFilter()
                editor = modal.findChild(QLineEdit, "fileNameEdit")
                assert editor
                editor.setText(str(directory / (case + ".csv")))
                modal.accept()
            elif isinstance(modal, CsvMappingDialog):
                if modal.job:
                    return
                if modal.error.text():
                    assert case == "signed" and phase == "import"
                    assert (
                        "Row 4" in modal.error.text()
                        and "outside" in modal.error.text()
                    )
                    assert not imports.history(window.conn)
                    modal.end.setText("2024-02-15")
                else:
                    modal.date.setCurrentText("When")
                    modal.date_format.setCurrentText("MM/DD/YYYY")
                    modal.description.setCurrentText("Details")
                    if case == "signed":
                        modal.amount.setCurrentText("Dollars")
                        modal.reference.setCurrentText("Code")
                        modal.start.setText("2024-02-01")
                        modal.end.setText(
                            "2024-02-04" if phase == "import" else "2024-02-15"
                        )
                    else:
                        modal.convention.setCurrentText(Convention.SPLIT.value)
                        assert modal.debit.isVisible() and not modal.amount.isVisible()
                        modal.debit.setCurrentText("Out")
                        modal.credit.setCurrentText("In")
                        modal.start.setText("2024-02-20")
                        modal.end.setText("2024-02-29")
                modal.preview.click()
            elif isinstance(modal, ImportDialog):
                assert not modal.commit.isEnabled()
                if phase == "restart":
                    assert "Already imported" in modal.notice.text()
                    modal.confirm.click()
                    assert not modal.commit.isEnabled()
                    modal.reject()
                else:
                    assert "without control totals" in modal.notice.text()
                    if case == "signed":
                        assert modal.rows.rowCount() == 3
                        assert cell(modal.rows, 0, 2) == "-$3,000.00"
                        assert cell(modal.rows, 1, 2) == "$15.25"
                        assert cell(modal.rows, 2, 2) == "$200.00"
                        assert "Card payment" in cell(modal.rows, 2, 8)
                        modal.name.setText("Example checking")
                        modal.confirm.click()
                        modal.name.setText("Checking")
                    else:
                        assert modal.accounts.currentData() == 1
                        modal.confirm.click()
                        modal.accounts.setCurrentIndex(1)
                        modal.accounts.setCurrentIndex(0)
                    assert (
                        not modal.confirm.isChecked() and not modal.commit.isEnabled()
                    )
                    modal.confirm.click()
                    assert modal.commit.isEnabled()
                    modal.commit.click()
                    assert not modal.error.text()
                case = ""
            elif window.job is None and modal is None:
                assert not case
                if cases:
                    case = cases.pop(0)
                    QTimer.singleShot(0, window.import_action.trigger)
                else:
                    assert window.history.rowCount() == 2
                    assert cell(window.history, 1, 2) == "confirmed_csv"
                    assert window.transactions.rowCount() == 5
                    rows = {
                        cell(window.transactions, i, 1): (
                            cell(window.transactions, i, 2),
                            cell(window.transactions, i, 9),
                        )
                        for i in range(5)
                    }
                    assert rows["Payroll"] == (
                        "-$3,000.00",
                        "#1 Row 2 (checking CSV) ref A1",
                    )
                    assert rows["Market"] == (
                        "$15.25",
                        "#1 Row 3 (checking CSV) ref A2",
                    )
                    assert rows["Card payment"] == (
                        "$200.00",
                        "#1 Row 4 (checking CSV) ref A3",
                    )
                    assert rows["Fee"][0] == "$5.00" and rows["Deposit"][0] == "-$25.00"
                    window.tabs.setCurrentWidget(window.coverage)
                    assert (
                        window.coverage.isVisible() and window.coverage.rowCount() == 3
                    )
                    assert [cell(window.coverage, 1, i) for i in range(4)] == [
                        "Checking (#1)",
                        "Missing",
                        "2024-02-16",
                        "2024-02-19",
                    ]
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
        timer.start(25)
        result = original_exec()
        if errors:
            raise errors[0]
        assert not cases and not case
        return result

    with (
        patch.object(QApplication, "exec", staticmethod(event_loop)),
        patch.object(imports, "stage_csv", check_thread),
    ):
        runpy.run_path("main.py", run_name="__main__")


if __name__ == "__main__":
    drive(sys.argv[1])
