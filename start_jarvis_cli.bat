@echo off
title J.A.R.V.I.S. Terminal Assistant
cd /d "%~dp0"

if not exist "venv\Scripts\python.exe" (
    echo [!] Virtual environment not found. Create it with:
    echo     python -m venv venv
    echo     .\venv\Scripts\pip install -r requirements.txt
    pause
    exit /b 1
)

"venv\Scripts\python.exe" main.py
if errorlevel 1 (
    echo.
    echo [!] Jarvis exited with an error.
    pause
)
