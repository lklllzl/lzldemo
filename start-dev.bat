@echo off
rem Double-click entry: starts MySQL + Ollama + backend + frontend, then opens the browser.
rem Pass -Stop / -Migrate / -NoBrowser / -Reload through to start-dev.ps1.
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-dev.ps1" %*
if errorlevel 1 (
  echo.
  echo Startup failed. Check the messages above and the logs in .runtime\logs\
  pause
)
endlocal
