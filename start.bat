@echo off
cd /d "%~dp0"
set "PYTHONUTF8=1"

if not exist ".venv\Scripts\python.exe" goto :setup
".venv\Scripts\python.exe" -c "import fastapi, uvicorn, jinja2, playwright, apscheduler, itsdangerous" >nul 2>nul
if errorlevel 1 goto :setup
goto :run

:setup
echo [INFO] Virtual environment missing or broken. Running setup...
call setup.bat
if not exist ".venv\Scripts\python.exe" (
  echo [ERROR] Setup did not complete. Check the messages above.
  pause
  exit /b 1
)

:run
echo Starting Douyin Spark Helper...
echo Close this window or press Ctrl+C to stop the service.
".venv\Scripts\python.exe" main.py
echo.
echo Service stopped.
pause
