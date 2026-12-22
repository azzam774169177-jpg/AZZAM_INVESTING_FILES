@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PIDFILE=%~dp0.azzam_reader.pid"
set "STOPFILE=%~dp0.azzam_reader.stop"
if exist "%PIDFILE%" goto STOP
py -3 --version >nul 2>&1
if errorlevel 1 (echo Python 3 is required.& pause& exit /b 1)
py -3 -c "import playwright" >nul 2>&1
if errorlevel 1 (
  echo Installing Playwright...
  py -3 -m pip install playwright
  if errorlevel 1 (echo Playwright installation failed.& pause& exit /b 1)
)
start "AZZAM Investing Reader" cmd /k "cd /d ""%~dp0"" ^&^& py -3 investing_calendar_reader_supervisor.py"
exit /b 0
:STOP
echo Requesting reader stop...
>"%STOPFILE%" echo stop
for /l %%i in (1,1,30) do (
  if not exist "%PIDFILE%" goto STOPPED
  timeout /t 1 /nobreak >nul
)
echo Stop request sent. Check the reader window if it has not exited.
exit /b 0
:STOPPED
echo Reader stopped.
exit /b 0
