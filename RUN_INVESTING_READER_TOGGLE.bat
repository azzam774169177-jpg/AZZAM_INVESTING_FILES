@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0" || (echo INVESTING folder not found.& pause& exit /b 1)

set "PIDFILE=%~dp0.azzam_reader.pid"

REM If the saved PID is stale, remove it. If the reader is alive, do not launch a duplicate.
if exist "%PIDFILE%" (
  set /p READERPID=<"%PIDFILE%"
  call :CHECK_READER
  if not errorlevel 1 (
    echo AZZAM Investing Reader is already running.
    exit /b 0
  )
  del "%PIDFILE%" >nul 2>&1
)

py -3 --version >nul 2>&1
if errorlevel 1 (echo Python 3 is required.& pause& exit /b 1)

py -3 -c "import playwright" >nul 2>&1
if errorlevel 1 (
  echo Installing Playwright...
  py -3 -m pip install playwright
  if errorlevel 1 (echo Playwright installation failed.& pause& exit /b 1)
)

start "AZZAM Investing Reader" cmd /k "cd /d ""%~dp0"" && py -3 ""%~dp0investing_calendar_reader_supervisor.py"""
exit /b 0

:CHECK_READER
tasklist /FI "PID eq %READERPID%" 2>nul | find "%READERPID%" >nul
exit /b %errorlevel%
