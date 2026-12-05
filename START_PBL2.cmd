@echo off
setlocal
cd /d "%~dp0"
title PBL 2 Matchmaking Decisions

if not exist ".venv\Scripts\python.exe" (
    echo Creating a Python environment for this app...
    py -3.12 -m venv .venv
    if errorlevel 1 python -m venv .venv
)

if not exist ".venv\Scripts\python.exe" (
    echo Install Python 3.12 for Windows, reopen this file, and try again.
    echo https://www.python.org/downloads/windows/
    pause
    exit /b 1
)

if not exist ".venv\pbl2-installed.txt" (
    echo Installing app packages. This may take a few minutes.
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto failed
    type nul > ".venv\pbl2-installed.txt"
)

echo Open http://localhost:8501 in your browser if it does not open automatically.
echo Keep this window open while using the dashboard. Press Ctrl+C here to stop.
".venv\Scripts\python.exe" -m streamlit run app.py --server.address localhost
if errorlevel 1 goto failed
exit /b 0

:failed
echo The app stopped with an error. Review the message above and try again.
pause
exit /b 1
