@echo off
chcp 65001 >nul
title AZZAM_AUTO - Investing Calendar Reader
cd /d "%~dp0"

echo ==========================================
echo   AZZAM_AUTO - Investing Calendar Reader
echo ==========================================

py -3 --version >nul 2>&1
if errorlevel 1 (
  echo Python 3 is required. Install Python 3.11+ and enable Add Python to PATH.
  pause
  exit /b 1
)

echo Updating the calendar reader...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-WebRequest -UseBasicParsing -Uri 'https://raw.githubusercontent.com/azzam774169177-jpg/AZZAM_INVESTING_FILES/main/investing_calendar_reader.py' -OutFile '%~dp0investing_calendar_reader.py'"
if errorlevel 1 (
  echo Could not download the latest reader. Check the internet connection.
  pause
  exit /b 1
)

py -3 -c "import playwright" >nul 2>&1
if errorlevel 1 (
  echo Installing Playwright...
  py -3 -m pip install playwright
  if errorlevel 1 goto failed
)

echo Checking Chromium...
py -3 -m playwright install chromium
if errorlevel 1 goto failed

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
