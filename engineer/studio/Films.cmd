@echo off
setlocal
cd /d "%~dp0"
set "ROOT=%~dp0..\..\.."
set "PYTHONPATH=%ROOT%\.runtime;%~dp0.."
set "LK_CONFIG=%ROOT%\.env"
set "LK_DATA=%~dp0..\runs"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONUTF8=1"
if /I "%~1"=="screen" (
 python -S -u publish.py
 exit /b
)
if /I "%~1"=="batch" (
 python -S -u campaign_film.py
 exit /b
)
if "%~1"=="" (
 echo Films.cmd https://github.com/owner/repo --run example1
 exit /b 1
)
python -S -u campaign_film.py %*
