@echo off
rem One double-click starts the demo: its own Ollama (cloud features off), the app, the warm-up
rem and the page. See run_demo.ps1. Stop it again with: run_demo.bat -Stop
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_demo.ps1" %*
set RC=%ERRORLEVEL%
if not "%RC%"=="0" (
  echo.
  echo run_demo failed. Read the message above.
  pause
) else (
  timeout /t 15
)
endlocal & exit /b %RC%
