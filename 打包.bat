@echo off
cd /d "%~dp0"
set "PYTHONUTF8=1"
echo ============================================
echo   Douyin Spark Helper - Build Portable Package
echo ============================================

set "PYCMD="
py -3.13 -V >nul 2>nul
if not errorlevel 1 set "PYCMD=py -3.13"
if not defined PYCMD set "PYCMD=python"
%PYCMD% -V >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python not found. Only the build computer needs Python.
  pause
  exit /b 1
)

if not exist "build\py313\python.exe" (
  echo [1/2] Downloading Python 3.13 runtime...
  py install -t build\py313 3.13 --yes
  if errorlevel 1 (
    echo [ERROR] Runtime download failed. Check network.
    pause
    exit /b 1
  )
)

echo [2/2] Building portable package...
%PYCMD% tools\build_portable.py %*
if errorlevel 1 (
  echo [ERROR] Build failed. Check the log above.
  pause
  exit /b 1
)
echo.
echo Done. Check dist folder for the portable zip.
pause
