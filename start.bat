@echo off
setlocal
title Smart Energy Digital Twin - Launcher

set "ROOT=%~dp0"
set "APP_DIR=%ROOT%smart-energy-system"
set "FRONTEND_DIR=%APP_DIR%\frontend"
set "WSL_DISTRO=Ubuntu-24.04"
set "WSL_SCRIPT=/mnt/e/gna hackthon 2026/smart-energy-system/simulation/start_gazebo_twin.sh"

echo ========================================================
echo   Smart Energy Digital Twin (Gazebo + FastAPI + React)
echo ========================================================
echo.

echo [1/4] Starting FastAPI Backend (port 8000)...
start "Digital Twin - Backend (8000)" cmd /k "cd /d "%APP_DIR%" && python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000"

timeout /t 2 /nobreak >nul

echo [2/4] Starting Gazebo Harmonic + ROS2 Bridge (WSL2 %WSL_DISTRO%)...
start "Digital Twin - Gazebo & ROS2" wsl -d %WSL_DISTRO% -- bash -lc "bash '%WSL_SCRIPT%'"

echo [3/4] Starting React + Vite Dashboard (port 5173)...
start "Digital Twin - Dashboard (5173)" cmd /k "cd /d "%FRONTEND_DIR%" && npm.cmd run dev -- --host 127.0.0.1 --port 5173"

echo [4/4] Waiting for services to initialize...
timeout /t 8 /nobreak >nul

echo Opening Digital Twin Dashboard in browser...
start "" "http://127.0.0.1:5173/"

echo.
echo ========================================================
echo   All services launched!
echo   Dashboard   : http://127.0.0.1:5173/
echo   API Docs    : http://127.0.0.1:8000/docs
echo   Camera Feed : http://localhost:8080/stream?topic=/camera/image_raw
echo.
echo   To stop everything cleanly, double-click stop.bat
echo ========================================================
echo.
pause
