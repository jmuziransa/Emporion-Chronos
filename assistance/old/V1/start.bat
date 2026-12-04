@echo off
echo ========================================
echo   MJ Trading Platform — Quick Start
echo ========================================
echo.

echo [1/3] Starting Backend API Server...
start "MJ-API" cmd /c "cd /d E:\workspace\trading-bot && .venv\Scripts\python.exe -m uvicorn backend.api.main:app --host 0.0.0.0 --port 8000"
echo       API: http://localhost:8000
echo       Docs: http://localhost:8000/docs
timeout /t 3 /nobreak >nul

echo [2/3] Starting Web App (port 2009)...
start "MJ-WEB" cmd /c "cd /d E:\workspace\trading-bot\frontend\terminal\apps\web && npm run dev"

echo [3/3] Starting Admin App (port 5000)...
start "MJ-ADMIN" cmd /c "cd /d E:\workspace\trading-bot\frontend\terminal\apps\admin && npm run dev"

echo.
echo ========================================
echo   All Services Starting!
echo ========================================
echo.
echo   Web App:     http://localhost:2009
echo   Admin Panel: http://localhost:5000
echo   API:         http://localhost:8000
echo   API Docs:    http://localhost:8000/docs
echo   Docs Site:   http://localhost:3009
echo.
echo   Press any key to stop all services...
pause >nul

echo Stopping services...
taskkill /f /fi "WINDOWTITLE eq MJ-API*" >nul 2>&1
taskkill /f /fi "WINDOWTITLE eq MJ-WEB*" >nul 2>&1
taskkill /f /fi "WINDOWTITLE eq MJ-ADMIN*" >nul 2>&1
echo All services stopped.
