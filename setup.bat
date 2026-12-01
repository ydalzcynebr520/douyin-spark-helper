@echo off
cd /d "%~dp0"
set "PYTHONUTF8=1"
echo ============================================
echo   Douyin Spark Helper - Setup
echo ============================================

set "PYCMD="
for %%V in (3.13 3.12 3.11 3.10) do (
  if not defined PYCMD (
    py -%%V -V >nul 2>nul
    if not errorlevel 1 set "PYCMD=py -%%V"
  )
)
if not defined PYCMD (
  python -c "import sys; sys.exit(0 if sys.version_info[:2] in [(3,10),(3,11),(3,12),(3,13),(3,14),(3,15),(3,16)] else 1)" >nul 2>nul
  if not errorlevel 1 set "PYCMD=python"
)
if not defined PYCMD (
  echo [ERROR] Python 3.10+ not found.
  echo         Install from https://www.python.org/downloads/
  echo         Tick "Add python.exe to PATH" during installation.
  pause
  exit /b 1
)
echo Using: %PYCMD%

echo [1/3] Checking existing virtual environment...
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import fastapi, uvicorn, jinja2, playwright, apscheduler, itsdangerous" >nul 2>nul
  if not errorlevel 1 (
    echo       Virtual environment OK, skip rebuild.
    goto :deps
  )
  echo       Virtual environment is broken, rebuilding...
  if exist ".venv.broken" rmdir /s /q ".venv.broken"
  move ".venv" ".venv.broken" >nul
)

echo [2/3] Creating virtual environment...
%PYCMD% -m venv .venv
if errorlevel 1 (
  echo [ERROR] Failed to create virtual environment.
  pause
  exit /b 1
)

:deps
echo [3/3] Installing dependencies - first run takes 1-3 minutes, network required...
".venv\Scripts\python.exe" -m pip install --upgrade pip --disable-pip-version-check
".venv\Scripts\python.exe" -m pip install -r requirements.txt --disable-pip-version-check
if errorlevel 1 (
  echo [ERROR] Dependency installation failed. Check network and retry.
  pause
  exit /b 1
)

".venv\Scripts\python.exe" -c "import fastapi, uvicorn, jinja2, playwright, apscheduler, itsdangerous" >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Dependency check failed.
  pause
  exit /b 1
)
echo.
echo Environment is ready. Double-click start.bat to launch.
pause
