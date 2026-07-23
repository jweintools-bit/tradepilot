@echo off
rem ============================================================
rem  TradePilot - one-click start.
rem  Installs Python (winget) / venv / libs if missing.
rem ============================================================
cd /d "%~dp0"

rem --- 1. Find Python: PATH first, then standard install paths ---
set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set "PY=%LocalAppData%\Programs\Python\Python312\python.exe"
if not defined PY if exist "%LocalAppData%\Programs\Python\Python313\python.exe" set "PY=%LocalAppData%\Programs\Python\Python313\python.exe"
if not defined PY if exist "%ProgramFiles%\Python312\python.exe" set "PY=%ProgramFiles%\Python312\python.exe"
if defined PY goto :have_python

rem --- 1a. No Python - install via winget ---
echo Python not found. Installing via winget...
where winget >nul 2>nul
if not %errorlevel%==0 (
    echo winget not available. Install Python manually: https://www.python.org/downloads/
    echo IMPORTANT: check "Add Python to PATH" during install.
    pause
    exit /b 1
)
winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements

rem PATH of this session is stale - use direct install path
set "PY=%LocalAppData%\Programs\Python\Python312\python.exe"
if not exist "%PY%" set "PY=%ProgramFiles%\Python312\python.exe"
if not exist "%PY%" (
    echo Python installed to a non-standard path - close this window and run start.bat again.
    pause
    exit /b 1
)

:have_python

rem --- 2. venv ---
if exist venv\Scripts\python.exe goto :have_venv
echo First run: creating venv...
"%PY%" -m venv venv
if not exist venv\Scripts\python.exe (
    echo Failed to create venv. Check Python installation.
    pause
    exit /b 1
)

:have_venv

rem --- 3. Libraries (marker file after successful install) ---
if exist venv\.deps_ok goto :have_deps
echo Installing libraries (MetaTrader5, PySide6)...
venv\Scripts\python.exe -m pip install --upgrade pip -q
venv\Scripts\python.exe -m pip install MetaTrader5 PySide6
if not %errorlevel%==0 (
    echo Library install failed. Check internet connection and retry.
    pause
    exit /b 1
)
echo ok > venv\.deps_ok

:have_deps

rem --- 4. Start without console window ---
start "" venv\Scripts\pythonw.exe tradepilot.py
exit /b 0
