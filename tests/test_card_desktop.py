"""Drive main.py in fresh Qt processes against a disposable data directory."""

import os
import runpy
import subprocess
import sys
import threading
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QTableWidget,
)

from app.core import imports
from app.ui.main_window import MainWindow
from app.ui.widgets.import_panel import ImportDialog
from app.ui.widgets.review_panel import ReviewDialog
from tests.card_pdf import (
    DISCOVER,
    discover,
    discover_columns,
    discover_summary_pair,
    discover_transactions,
    kroger,
    pdf_bytes,
    write_layout_samples,
)


@pytest.mark.parametrize("layout", ["simple", "columns", "populated", "transactions"])
def test_card_desktop(tmp_path: Path, layout: str) -> None:
    write_layout_samples(tmp_path)
    columns = (408, 450)
    if layout == "simple":
        pages = discover()
        (tmp_path / "kroger.pdf").write_bytes(pdf_bytes(*kroger()))
    elif layout == "populated":
        pages = discover_summary_pair(masked=False)
    elif layout == "transactions":
        pages = discover_transactions(masked=False)
        # Keep both identical charges for overlap review across cycles.
        pages[2][6] = pages[2][6].replace("02/29", "01/30")
        pages[3][3] = pages[3][3].replace("02/29", "01/30")
        columns = (272, 288)
    else:
        pages = discover_columns()
    (tmp_path / "discover.pdf").write_bytes(
        pdf_bytes(*pages, first_page_columns=columns)
    )
    pages[0].append("Second file")
    (tmp_path / "overlap.pdf").write_bytes(
        pdf_bytes(*pages, first_page_columns=columns)
    )
    pages = discover()
    pages[-1].pop()
    (tmp_path / "mismatch.pdf").write_bytes(pdf_bytes(*pages))
    pages[-1].append("02/27 INVALID")
    (tmp_path / "bad.pdf").write_bytes(pdf_bytes(*pages))
    pages = discover_summary_pair(masked=False)
    index = next(i for i, row in enumerate(pages[0]) if "Cash Advances" in row)
    pages[0][index] = "SAMPLE CUSTOMER 1234\t+$88.33\tLate fee $30.00"
    (tmp_path / "summary.pdf").write_bytes(pdf_bytes(*pages))
    Image.new("RGB", (30, 30), "white").save(tmp_path / "image.pdf", "PDF")
    pages = kroger()
    pages[0].append(DISCOVER)
    (tmp_path / "ambiguous.pdf").write_bytes(pdf_bytes(*pages))
    for phase in ("import", "restart"):
        subprocess.run(
            [sys.executable, "-m", "tests.test_card_desktop", phase, layout],
            env={
                **os.environ,
                "QT_QPA_PLATFORM": "offscreen",
                "CASHCOMPASS_DATA_DIR": str(tmp_path),
            },
            check=True,
            timeout=30,
        )
        assert (tmp_path / "cashcompass.db").is_file()


def cell(table: QTableWidget, row: int, column: int) -> str:
    item = table.item(row, column)
    assert item is not None
    return item.text()


def drive(phase: str, layout: str) -> None:
    directory = Path(os.environ["CASHCOMPASS_DATA_DIR"])
    cases = (
        [
            "undated",
            "dated",
            "bad",
            "summary",
            "image",
            "mismatch",
            "ambiguous",
            "discover",
            "kroger",
        ]
        if phase == "import"
        else ["discover", "overlap"]
    )
    original_exec = QApplication.exec
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)
    parse = imports.stage_pdf

    def check_thread(path: Path, choice: str | None) -> imports.StagedFile:
        assert threading.current_thread() is not threading.main_thread()
        return parse(path, choice)

    def event_loop() -> int:
        (window,) = [
            w for w in QApplication.topLevelWidgets() if isinstance(w, MainWindow)
        ]
        timer = QTimer()
        case = ""
        errors = []
        opened = False
        corrected = False

        def step() -> None:
            nonlocal case, opened, corrected
            modal = QApplication.activeModalWidget()
            if isinstance(modal, ReviewDialog):
                assert modal.row["description"] == "TEST CREDIT"
                modal.kind.setCurrentText("Refund")
                modal.merchant.setText("Edited Shop")
                modal.save.click()
                assert not modal.error.text()
                corrected = True
            elif isinstance(modal, QFileDialog):
                editor = modal.findChild(QLineEdit, "fileNameEdit")
                assert editor is not None
                editor.setText(str(directory / (case + ".pdf")))
                modal.accept()
            elif isinstance(modal, QMessageBox):
                assert {
                    "bad": "unreadable",
                    "image": "Image-only",
                    "undated": "date",
                    "summary": "unknown label after balance transfers",
                }[case] in modal.text()
                if case == "summary":
                    assert "Discover" in modal.text() and "(v6)" in modal.text()
                    assert "CUSTOMER" not in modal.text() and "$" not in modal.text()
                assert not imports.history(window.conn)
                modal.accept()
                case = ""
            elif isinstance(modal, QInputDialog):
                assert case == "ambiguous"
                modal.setTextValue(
                    next(s for s in modal.comboBoxItems() if "Kroger" in s)
                )
                modal.accept()
            elif isinstance(modal, ImportDialog):
                assert not modal.commit.isEnabled()
                if case == "discover" and layout == "transactions":
                    assert (
                        "2 transactions before the statement period"
                        in modal.notice.text()
                    )
                    assert "earliest 2024-01-30" in modal.notice.text()
                    assert "Coverage still starts on 2024-02-01" in modal.notice.text()
                    assert cell(modal.rows, 1, 0) == "2024-01-30"
                    if phase == "restart":
                        saved = [
                            r
                            for r in imports.transactions(window.conn)
                            if r["institution"] == "Discover" and r["amount"] > 0
                        ]
                        assert len(saved) == 2
                        assert all(
                            r["date"] == "2024-01-30" and r["post_date"] is None
                            for r in saved
                        )
                        batch = next(
                            b
                            for b in imports.history(window.conn)
                            if b["institution"] == "Discover"
                        )
                        assert batch["coverage_start"] == "2024-02-01"
                        assert batch["coverage_end"] == "2024-02-29"
                elif case == "kroger":
                    assert (
                        "1 transaction before the statement period"
                        in modal.notice.text()
                    )
                if case == "dated":
                    assert modal.source.reconciled and modal.rows.rowCount() == 4
                    assert cell(modal.rows, 3, 6) == "fees"
                    modal.name.setText("Trial")
                    assert modal.commit.isEnabled()
                    modal.reject()
                elif case == "mismatch":
                    modal.name.setText("Example")
                    assert (
                        not modal.commit.isEnabled()
                        and "do not reconcile" in modal.notice.text()
                    )
                    modal.reject()
                elif case == "ambiguous":
                    assert "Kroger" in modal.source.parser and modal.source.reconciled
                    modal.reject()
                elif case == "overlap":
                    assert len(modal.choices) == 3 and "overlaps" in modal.notice.text()
                    for choice in modal.choices.values():
                        choice.setCurrentIndex(2)
                    assert not modal.commit.isEnabled()
                    list(modal.choices.values())[-1].setCurrentIndex(3)
                    assert modal.commit.isEnabled()
                    modal.commit.click()
                elif phase == "restart":
                    assert (
                        case == "discover" and "Already imported" in modal.notice.text()
                    )
                    modal.reject()
                else:
                    assert modal.source.reconciled and case in ("discover", "kroger")
                    modal.name.setText("Synthetic card")
                    assert modal.commit.isEnabled()
                    if case == "discover":
                        window.conn.execute("""CREATE TEMP TRIGGER fail_import
                            AFTER INSERT ON source_observations WHEN NEW.id = 2
                            BEGIN SELECT RAISE(FAIL, 'synthetic failure'); END""")
                        modal.commit.click()
                        assert "No changes" in modal.error.text()
                        assert not imports.history(
                            window.conn
                        ) and not imports.transactions(window.conn)
                        window.conn.execute("DROP TRIGGER fail_import")
                    modal.commit.click()
                case = ""
            elif window.job is None and modal is None:
                assert not case
                if not opened:
                    assert window.history.rowCount() == (0 if phase == "import" else 2)
                    assert window.transactions.rowCount() == (
                        0 if phase == "import" else 5
                    )
                    if phase == "restart":
                        assert any(
                            cell(window.transactions, i, 6) == "Edited Shop"
                            and cell(window.transactions, i, 5) == "refund"
                            for i in range(5)
                        )
                    opened = True
                if cases:
                    case = cases.pop(0)
                    QTimer.singleShot(0, window.import_action.trigger)
                else:
                    assert window.history.rowCount() == (2 if phase == "import" else 3)
                    assert window.transactions.rowCount() == 5
                    assert (
                        window.transactions.editTriggers()
                        == window.transactions.EditTrigger.NoEditTriggers
                    )
                    assert {
                        cell(window.history, i, 6)
                        for i in range(2 if phase == "import" else 3)
                    } >= {"discover.pdf", "kroger.pdf"}
                    window.transactions.sortItems(2, Qt.SortOrder.AscendingOrder)
                    assert cell(window.transactions, 0, 2) == "-$4.00"
                    assert cell(window.transactions, 4, 2) == "$15.00"
                    if phase == "restart":
                        assert (
                            sum(
                                "#3" in cell(window.transactions, i, 9)
                                for i in range(5)
                            )
                            == 3
                        )
                    if phase == "import" and not corrected:
                        window.tabs.setCurrentWidget(window.review)
                        window.review.queue.setCurrentText("Unresolved type")
                        assert window.review.table.rowCount() == 1
                        window.review.edit.click()
                        return
                    assert cell(window.transactions, 1, 5) == "refund"
                    assert cell(window.transactions, 1, 6) == "Edited Shop"
                    if phase == "restart":
                        assert "#3" in cell(window.transactions, 1, 9)
                    timer.stop()
                    window.close()

        def tick() -> None:
            try:
                step()
            except Exception as exc:
                errors.append(exc)
                timer.stop()
                QApplication.exit(1)

        # Nested file and review dialogs have their own event loop.
        timer.timeout.connect(tick)
        timer.start(25)
        result = original_exec()
        if errors:
            raise errors[0]
        assert not cases and not case
        return result

    with (
        patch.object(QApplication, "exec", staticmethod(event_loop)),
        patch.object(imports, "stage_pdf", check_thread),
    ):
        runpy.run_path("main.py", run_name="__main__")


if __name__ == "__main__":
    drive(sys.argv[1], sys.argv[2])
