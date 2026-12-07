@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_demo.ps1" %*
if errorlevel 1 (
  echo.
  echo [run] ??????????? FAIL ?? runs ???? transcript?
)
pause
endlocal
