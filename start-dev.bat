@echo off
rem BCom Digital KYC - one-click start (Windows). Run from the project root folder.
set ROOT=%~dp0

if not exist "%ROOT%backend\.venv\Scripts\activate.bat" (
  echo Backend virtual environment not found. Run the first-time setup steps first.
  pause
  exit /b 1
)

start "BCom Backend (close this window to stop)" cmd /k "cd /d %ROOT%backend && call .venv\Scripts\activate.bat && uvicorn app.main:app --reload"
start "BCom Frontend (close this window to stop)" cmd /k "cd /d %ROOT%frontend && npm run dev"

echo Starting servers... the browser will open in a few seconds.
timeout /t 8 /nobreak >nul
start http://localhost:5173
