@echo off
setlocal
echo Starting VEGA...
echo.
echo Backend  : http://127.0.0.1:8000  (API docs at /docs)
echo Frontend : http://localhost:3000
echo.
echo Two terminal windows will open. Give the frontend ~30 seconds on first run,
echo then open http://localhost:3000 in Chrome or Edge for voice input.
echo.
start "VEGA backend" cmd /k call "%~dp0start-backend.cmd"
start "VEGA frontend" cmd /k call "%~dp0start-frontend.cmd"
