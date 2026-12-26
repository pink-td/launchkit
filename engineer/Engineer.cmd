@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
if exist "..\..\.runtime\httpx" (
  set "PYTHONPATH=%~dp0..\..\.runtime"
  python -S -u studio.py %*
) else (
  python -u studio.py %*
)
if errorlevel 1 (
  echo LaunchKit - review the messages above.
  if "%~1"=="" pause
  exit /b 1
)
