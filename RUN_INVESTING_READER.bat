@echo off
chcp 65001 >nul
title AZZAM_AUTO - Investing Calendar Reader
cd /d "%~dp0"

echo ==========================================
echo   AZZAM_AUTO - Installing calendar reader
echo ==========================================
py -3 --version >nul 2>&1
if errorlevel 1 (
  echo Python 3 is required. Install Python 3.11+ and enable Add Python to PATH.
  pause
  exit /b 1
)

py -3 -m pip install --upgrade pip
py -3 -m pip install playwright
py -3 -m playwright install chromium
if errorlevel 1 (
  echo Installation failed. Check the internet connection and try again.
  pause
  exit /b 1
)

echo.
echo Starting reader...
py -3 "%~dp0investing_calendar_reader.py"
echo.
pause
