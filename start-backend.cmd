@echo off
setlocal
cd /d "%~dp0backend"

if not exist ".venv\Scripts\python.exe" (
  echo [VEGA] First run: creating Python virtual environment...
  python -m venv .venv
  if errorlevel 1 goto :failed
  ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
  if errorlevel 1 goto :failed
)

echo.
echo [VEGA] Backend starting on http://127.0.0.1:8000
echo [VEGA] API docs:          http://127.0.0.1:8000/docs
echo [VEGA] Press Ctrl+C to stop.
echo.
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
goto :eof

:failed
echo.
echo [VEGA] Backend setup failed. Check that Python 3.10+ is installed and on PATH.
pause
