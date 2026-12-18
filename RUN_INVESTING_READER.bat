@echo off
chcp 65001 >nul
title AZZAM ECONOMIC CALENDAR
cd /d "%~dp0"

echo ==========================================
echo   AZZAM ECONOMIC CALENDAR
echo ==========================================

py -3 -c "import sys; raise SystemExit(sys.version_info < (3, 11))" >nul 2>&1
if errorlevel 1 (
  echo Python 3.11 or newer is required. Install it and enable the Python Launcher.
  pause
  exit /b 1
)

if not exist "%~dp0investing_calendar_reader.py" (
  echo Missing investing_calendar_reader.py
  echo Open the private GitHub file page and download the script into this folder:
  echo https://github.com/azzam774169177-jpg/AZZAM_INVESTING_FILES/blob/main/investing_calendar_reader.py
  start "" "https://github.com/azzam774169177-jpg/AZZAM_INVESTING_FILES/blob/main/investing_calendar_reader.py"
  pause
  exit /b 1
)

py -3 -c "import playwright" >nul 2>&1
if errorlevel 1 (
  echo Installing Playwright...
  py -3 -m pip install playwright
  if errorlevel 1 goto failed
)

echo Checking Microsoft Edge installation...
echo The reader will reuse the last-used Windows Edge profile.

echo.
echo Starting updated reader...
py -3 "%~dp0investing_calendar_reader.py"
echo.
pause
exit /b 0

:failed
echo Installation failed. Check the internet connection and try again.
pause
exit /b 1
