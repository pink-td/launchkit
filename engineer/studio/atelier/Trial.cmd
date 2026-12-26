@echo off
setlocal
cd /d "%~dp0"
for %%I in ("%~dp0..\..\..\..") do set "LK_HOME=%%~fI"
set "LK_CONFIG=%LK_HOME%\.env"
set "LK_NODE_ROOT=%LK_HOME%"
set "LK_DATA=%LK_HOME%\main\engineer\runs"
set "LK_FILMS=%LK_DATA%\atelier"
set "PYTHONPATH=%LK_HOME%\.runtime;%LK_HOME%\main\engineer;%LK_HOME%\main\engineer\studio"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
if not "%~1"=="" goto cli
node bundle.cjs || exit /b 1
echo http://127.0.0.1:8791/
python -S service.py serve
exit /b %errorlevel%
:cli
python -S service.py %*
