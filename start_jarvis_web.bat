@echo off
title J.A.R.V.I.S. Web Dashboard
cd /d "%~dp0"

if not exist "venv\Scripts\python.exe" (
    echo [!] Virtual environment not found. Create it with:
    echo     python -m venv venv
    echo     .\venv\Scripts\pip install -r requirements.txt
    pause
    exit /b 1
)

echo Starting J.A.R.V.I.S. Web Dashboard...
echo Press Ctrl+C in this window to stop the server.
echo.
"venv\Scripts\python.exe" main.py --web
if errorlevel 1 (
    echo.
    echo [!] Jarvis exited with an error.
    pause
)
