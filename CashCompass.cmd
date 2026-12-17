@echo off
setlocal
cd /d "%~dp0" || exit /b 1

if not exist ".venv\Scripts\pythonw.exe" (
    echo CashCompass needs its Python environment. Follow the setup steps in README.md.
    pause
    exit /b 1
)

start "" ".venv\Scripts\pythonw.exe" "main.py"
