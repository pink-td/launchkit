@echo off
setlocal
cd /d "%~dp0"
set "ROOT=%~dp0..\..\.."
set "PYTHONPATH=%ROOT%\.runtime;%~dp0.."
set "LK_CONFIG=%ROOT%\.env"
set "LK_DATA=%~dp0..\runs"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONUTF8=1"
if /I "%~1"=="check" (
 python -S checks.py
 exit /b
)
if /I "%~1"=="pickup" (
 python -S -u pickup.py %2 %3
 exit /b
)
if /I "%~1"=="revise" (
 python -S -u revise.py %2 %3 %4 %5 %6 %7 %8 %9
 exit /b
)
if /I "%~1"=="screen" (
 python -S -u publish.py %2 %3
 exit /b
)
if /I "%~1"=="batch" (
 python -S -u board.py --run batch
 exit /b
)
if "%~1"=="" (
 echo Films.cmd https://github.com/owner/repo --run example1
 exit /b 1
)
python -S -u board.py %*
