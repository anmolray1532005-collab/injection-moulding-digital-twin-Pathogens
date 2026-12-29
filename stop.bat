@echo off
setlocal
title Smart Energy Digital Twin - Stop All

echo Stopping Digital Twin windows and background services...

taskkill /F /FI "WINDOWTITLE eq Digital Twin - Backend (8000)*" >nul 2>&1
taskkill /F /FI "WINDOWTITLE eq Digital Twin - Dashboard (5173)*" >nul 2>&1
taskkill /F /FI "WINDOWTITLE eq Digital Twin - Gazebo*" >nul 2>&1

wsl -d Ubuntu-24.04 -- bash -lc "pkill -9 -f 'start_gazebo_twin.sh|gazebo.launch.py|gazebo_twin_node.py|ros2_bridge.py|robot_state_publisher|parameter_bridge|gz sim' 2>/dev/null || true"

echo Done! All Digital Twin services stopped.
timeout /t 2 /nobreak >nul
