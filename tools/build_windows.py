"""Build a portable Windows folder, then test the ZIP away from the checkout."""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.card_pdf import discover, pdf_bytes
from tests.verify_fixtures import smoke_samples

ROOT = Path(__file__).resolve().parents[1]


def build(work: Path) -> Path:
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--name=CashCompass",
            "--onedir",
            "--windowed",
            "--log-level=WARN",
            "--collect-submodules=app.ingestors",
            # Optional PDF/image exports pull in large libraries and sample data.
            "--exclude-module=pandas",
            "--exclude-module=matplotlib",
            "--exclude-module=numpy",
            f"--add-data={ROOT}/app/core/migrations/*.sql:app/core/migrations",
            "--specpath",
            str(work),
            "--workpath",
            str(work / "build"),
            "--distpath",
            str(work / "dist"),
            "main.py",
        ],
        cwd=ROOT,
        check=True,
    )
    folder = work / "dist" / "CashCompass"
    migrations = Path("app/core/migrations")
    expected = {file.name for file in (ROOT / migrations).glob("*.sql")}
    bundled = {file.name for file in (folder / "_internal" / migrations).glob("*.sql")}
    if not expected or bundled != expected:
        raise ValueError("Packaged SQL migrations do not match the source")
    for path in folder.rglob("*"):
        if path.suffix.lower() in {".pdf", ".csv", ".db", ".sqlite", ".sqlite3"}:
            raise ValueError(f"Unexpected {path.suffix} file in the Windows build")
    return Path(
        shutil.make_archive(
            str(work / "CashCompass-windows"), "zip", folder.parent, folder.name
        )
    )


def verify(archive: Path, work: Path) -> None:
    extracted = work / "extracted"
    shutil.unpack_archive(archive, extracted)
    samples = smoke_samples(work)
    env = dict(
        os.environ, QT_QPA_PLATFORM="offscreen", CASHCOMPASS_DATA_DIR=str(work / "data")
    )
    env.pop("PYTHONPATH", None)
    executable = extracted / "CashCompass" / "CashCompass.exe"
    subprocess.run(
        [executable, "--smoke-test", *samples],
        cwd=extracted,
        env=env,
        check=True,
        timeout=60,
    )
    # A build that simply exits successfully must not pass the smoke test.
    pages = discover()
    pages[-1][-1] = pages[-1][-1].replace("$12.50", "$12.51")
    mismatch = work / "mismatch.pdf"
    mismatch.write_bytes(pdf_bytes(*pages))
    result = subprocess.run(
        [executable, "--smoke-test", mismatch], cwd=extracted, env=env, timeout=60
    )
    if result.returncode != 1 or (work / "data").exists():
        raise RuntimeError("Expected rejected totals and an in-memory test ledger")


def main() -> None:
    if sys.platform != "win32":
        raise SystemExit("Build the Windows ZIP on Windows.")
    with TemporaryDirectory() as temp:
        work = Path(temp)
        archive = build(work)
        verify(archive, work)
        destination = ROOT / "dist" / archive.name
        destination.parent.mkdir(exist_ok=True)
        shutil.copyfile(archive, destination)
        print(f"Verified {destination.name}")


if __name__ == "__main__":
    main()
