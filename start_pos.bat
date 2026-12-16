@echo off
title PansaarPOS - Herbal & Dawakhana Edition v2.6
echo ============================================================
echo   Starting PansaarPOS - Herbal ^& Dawakhana Edition v2.6
echo ============================================================

if not exist ".venv" (
    echo Creating Python virtual environment...
    python -m venv .venv
)

call .venv\Scripts\activate.bat
pip install -q -r requirements.txt

echo Launching PansaarPOS server on http://127.0.0.1:8000 ...
python desktop_launcher.py
pause
