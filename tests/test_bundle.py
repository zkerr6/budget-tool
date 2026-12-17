"""Exercise the same startup check used on the extracted Windows build."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.verify_fixtures import smoke_samples, verify_fixtures


@pytest.mark.parametrize(
    "path",
    [
        b"local-samples/nested/example.txt",
        b"tests/fixtures/example.txt",
        b"resources/sample.PDF",
        b"new folder/data.csv",
        b"test.db",
        b"example.sqlite3-wal",
        b"example.xlsx",
        b"export.ofx",
    ],
)
def test_fixture_guard(path: bytes) -> None:
    safe = b"app/module.py\0tests/card_pdf.py\0resources/theme.qss\0"
    verify_fixtures(safe)
    with pytest.raises(ValueError, match="Remove tracked"):
        verify_fixtures(safe + path + b"\0")


def test_smoke_mode(tmp_path: Path) -> None:
    samples = smoke_samples(tmp_path)
    data = tmp_path / "data"
    result = subprocess.run(
        [sys.executable, "main.py", "--smoke-test", *samples],
        env={
            **os.environ,
            "QT_QPA_PLATFORM": "offscreen",
            "CASHCOMPASS_DATA_DIR": str(data),
        },
        timeout=30,
    )
    assert result.returncode == 0
    assert not data.exists()
