"""Launch the real entry point twice with a disposable payroll database."""

import os
import runpy
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QLineEdit,
    QMessageBox,
    QPushButton,
)

from app.ui.main_window import MainWindow
from app.ui.widgets.csv_mapping import CsvMappingDialog
from app.ui.widgets.import_panel import ImportDialog
from tests.payroll_pdf import stub


def test_payroll_desktop(tmp_path: Path) -> None:
    (tmp_path / "supp.pdf").write_bytes(stub(supplemental=True))
    (tmp_path / "pay.pdf").write_bytes(stub(footer=True))
    (tmp_path / "extra.pdf").write_bytes(
        stub(
            footer=True, footer_lines=(" " * 109 + "Contact 800.555.0199 | Fee 44.00",)
        )
    )
    (tmp_path / "next.pdf").write_bytes(
        stub(second=True, footer=True, footer_lines=(" " * 85 + "Call 1.800.555.0199",))
    )
    (tmp_path / "bad.pdf").write_bytes(stub(broken=("800.00", "800.01")))
    (tmp_path / "checking.csv").write_text(
        "Date,Memo,Amount\n2024-02-15,Payroll,2000\n"
    )
    for phase in ("import", "restart"):
        subprocess.run(
            [sys.executable, "-m", "tests.test_payroll_desktop", phase],
            env={
                **os.environ,
                "QT_QPA_PLATFORM": "offscreen",
                "CASHCOMPASS_DATA_DIR": str(tmp_path),
            },
            check=True,
            timeout=30,
        )


def drive(phase: str) -> None:
    directory = Path(os.environ["CASHCOMPASS_DATA_DIR"])
    cases = (
        ["extra", "bad", "pay", "next", "checking", "supp"]
        if phase == "import"
        else ["pay", "supp"]
    )
    original = QApplication.exec
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)

    def loop() -> int:
        (window,) = [
            w for w in QApplication.topLevelWidgets() if isinstance(w, MainWindow)
        ]
        window.resize(1024, 680)
        panel = window.payroll
        timer = QTimer()
        errors = []
        case = ""

        def step() -> None:
            nonlocal case
            modal = QApplication.activeModalWidget()
            if isinstance(modal, QFileDialog):
                edit = modal.findChild(QLineEdit, "fileNameEdit")
                assert edit
                edit.setText(
                    str(directory / (case + (".csv" if case == "checking" else ".pdf")))
                )
                modal.accept()
            elif isinstance(modal, QMessageBox):
                assert (
                    case == "extra" and "TriNet earnings statement (v4)" in modal.text()
                )
                assert "555" not in modal.text() and "44.00" not in modal.text()
                assert not window.history.rowCount()
                modal.accept()
                case = ""
            elif isinstance(modal, CsvMappingDialog):
                if modal.job:
                    return
                assert not modal.error.text()
                modal.date.setCurrentText("Date")
                modal.description.setCurrentText("Memo")
                modal.amount.setCurrentText("Amount")
                modal.start.setText("2024-02-01")
                modal.end.setText("2024-02-29")
                modal.preview.click()
            elif isinstance(modal, ImportDialog) and case == "checking":
                modal.name.setText("Trial")
                modal.confirm.click()
                assert modal.commit.isEnabled()
                modal.commit.click()
                case = ""
            elif isinstance(modal, ImportDialog):
                assert modal.rows.rowCount() > 12 and not modal.accounts.isVisible()
                if case == "supp":
                    assert modal.source.reconciled
                    assert modal.controls.columnWidth(
                        1
                    ) > modal.controls.fontMetrics().horizontalAdvance("$5,810.00")
                    assert any(
                        "starred" in item.text()
                        for item in modal.controls.findItems(
                            "starred", Qt.MatchFlag.MatchContains
                        )
                    )
                if phase == "restart" or case == "bad":
                    assert not modal.commit.isEnabled()
                    assert (
                        "Already imported" if phase == "restart" else "do not reconcile"
                    ) in modal.notice.text()
                    modal.reject()
                else:
                    assert modal.commit.isEnabled()
                    modal.commit.click()
                case = ""
            elif modal or window.job or case:
                return
            elif cases:
                case = cases.pop(0)
                if case == "checking":
                    assert window.history.rowCount() == 2
                    assert window.tabs.currentWidget() == panel
                    assert (
                        window.coverage.rowCount()
                        == window.transactions.rowCount()
                        == 0
                    )
                QTimer.singleShot(0, window.import_action.trigger)
            else:
                timer.stop()
                assert window.history.rowCount() == 4
                assert window.coverage.rowCount() == window.transactions.rowCount() == 1
                window.tabs.setCurrentWidget(panel)
                QApplication.processEvents()
                assert panel.metrics["Net pay"].amount == "$5,350.00"
                assert panel.trend.hits and panel.ranking.hits
                QTest.mouseClick(
                    panel.trend,
                    Qt.MouseButton.LeftButton,
                    pos=panel.trend.hits[0][0].center().toPoint(),
                )
                assert panel.metrics["Net pay"].amount == "$2,450.00"
                QApplication.processEvents()
                QTest.mouseClick(
                    panel.ranking,
                    Qt.MouseButton.LeftButton,
                    pos=panel.ranking.hits[0][0].center().toPoint(),
                )
                assert panel.detail.rowCount() == 5
                panel.reset()
                panel.end.setDate(panel.start.date())
                assert panel.summary.rowCount() == 2
                panel.period.setCurrentIndex(panel.period.findData(1))
                panel.tabs.setCurrentWidget(panel.bank)
                if phase == "import":
                    combo = panel.bank.cellWidget(0, 3)
                    button = panel.bank.cellWidget(0, 4)
                    assert isinstance(combo, QComboBox) and isinstance(
                        button, QPushButton
                    )
                    assert not button.isEnabled()
                    combo.setCurrentIndex(1)
                    button.click()
                linked = panel.bank.item(0, 3)
                assert linked and "Trial" in linked.text()
                assert panel.tabs.tabText(3).endswith("1/2")
                window.close()

        def tick() -> None:
            try:
                step()
            except Exception as exc:
                errors.append(exc)
                timer.stop()
                QApplication.exit(1)

        timer.timeout.connect(tick)
        timer.start(35)
        result = original()
        if errors:
            raise errors[0]
        assert not case and not cases
        return result

    with patch.object(QApplication, "exec", staticmethod(loop)):
        runpy.run_path("main.py", run_name="__main__")


if __name__ == "__main__":
    drive(sys.argv[1])
