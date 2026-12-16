@echo off
title Build PansaarPOS Windows EXE
echo ============================================================
echo   Building NexoraPOS_Dawakhana_Edition.exe (PyInstaller)
echo ============================================================

if not exist ".venv" (
    python -m venv .venv
)

call .venv\Scripts\activate.bat
pip install -q -r requirements.txt pyinstaller

pyinstaller --noconfirm --clean --onefile ^
  --name "NexoraPOS_Dawakhana_Edition" ^
  --icon "frontend\logo.ico" ^
  --add-data "frontend;frontend" ^
  --hidden-import "uvicorn.logging" ^
  --hidden-import "uvicorn.loops" ^
  --hidden-import "uvicorn.loops.auto" ^
  --hidden-import "uvicorn.protocols" ^
  --hidden-import "uvicorn.protocols.http" ^
  --hidden-import "uvicorn.protocols.http.auto" ^
  --hidden-import "uvicorn.protocols.websockets" ^
  --hidden-import "uvicorn.protocols.websockets.auto" ^
  --hidden-import "uvicorn.lifespan" ^
  --hidden-import "uvicorn.lifespan.on" ^
  --hidden-import "pymysql" ^
  desktop_launcher.py

echo.
echo Build complete! Output: dist\NexoraPOS_Dawakhana_Edition.exe
pause
