# One-command launcher for Smart Energy Digital Twin (Windows PowerShell)
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "Starting Smart Energy Digital Twin..." -ForegroundColor Cyan

Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root'; python -m uvicorn backend.main:app --reload --port 8000"
Start-Sleep -Seconds 2
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root'; python simulation/mock_controller.py"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\frontend'; npm.cmd run dev"

Write-Host "Launched:" -ForegroundColor Green
Write-Host "  Backend API : http://localhost:8000 (Docs: http://localhost:8000/docs)"
Write-Host "  Dashboard   : http://localhost:5173"
