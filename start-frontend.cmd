@echo off
setlocal
cd /d "%~dp0frontend"

if not exist "node_modules" (
  echo [VEGA] First run: installing frontend dependencies...
  call npm.cmd install --no-audit --no-fund
  if errorlevel 1 goto :failed
)

echo.
echo [VEGA] Frontend starting on http://localhost:3000
echo [VEGA] Press Ctrl+C to stop.
echo.
call npm.cmd run dev
goto :eof

:failed
echo.
echo [VEGA] Frontend setup failed. Check that Node.js 18+ is installed.
pause
