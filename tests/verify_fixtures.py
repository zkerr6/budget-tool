"""Reject private input files without printing file names or contents."""

import subprocess
from pathlib import Path, PurePosixPath

from tests.card_pdf import discover, kroger, pdf_bytes
from tests.payroll_pdf import stub


def smoke_samples(directory: Path) -> list[Path]:
    samples = [directory / name for name in ("discover.pdf", "kroger.pdf", "pay.pdf")]
    samples[0].write_bytes(pdf_bytes(*discover()))
    samples[1].write_bytes(pdf_bytes(*kroger()))
    samples[2].write_bytes(stub())
    return samples


def verify_fixtures(tracked: bytes) -> None:
    for name in tracked.split(b"\0"):
        path = PurePosixPath(name.decode("utf-8", "surrogateescape").casefold())
        if (
            path.parts[:1] == ("local-samples",)
            or path.parts[:2] == ("tests", "fixtures")
            or path.suffix
            in {".pdf", ".csv", ".db", ".sqlite", ".sqlite3", ".xlsx", ".ofx", ".qfx"}
            or path.name.endswith(("-wal", "-shm", "-journal"))
        ):
            raise ValueError("Remove tracked documents and databases before pushing")


if __name__ == "__main__":
    verify_fixtures(subprocess.check_output(["git", "ls-files", "-z", "--full-name"]))
