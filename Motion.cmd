@echo off
setlocal
cd /d "%~dp0"
set "LK_HOME=%CD%"
rem Early read-only preflight: it works before the portable runtime exists.
if /i "%~1"=="--doctor" goto :doctor
if not exist "%LK_HOME%\.runtime" (
 echo Missing .runtime inside this folder. Please restore the local runtime.
 pause
 exit /b 1
)
set "LK_CONFIG=%LK_HOME%\dot-review.env"
set "LK_NODE_ROOT=%CD%"
set "FFMPEG="
for %%G in ("%CD%\.runtime\imageio_ffmpeg\binaries\*.exe") do if exist "%%~fG" set "FFMPEG=%%~fG"
set "PYTHONPATH=%LK_HOME%\.runtime"
set "PYTHONDONTWRITEBYTECODE=1"
set "OPENBLAS_NUM_THREADS=1"
set "OMP_NUM_THREADS=1"
set "MKL_NUM_THREADS=1"
set "NUMEXPR_NUM_THREADS=1"
set "PYTHONUTF8=1"
set "FFPROBE=%LK_HOME%\node_modules\@remotion\compositor-win32-x64-msvc\ffprobe.exe"
set "LAUNCHKIT_PORT="
for /f "delims=" %%P in ('python -ISB backend\launch_profile.py') do set "LAUNCHKIT_PORT=%%P"
if not defined LAUNCHKIT_PORT exit /b 1
set "LAUNCHKIT_DATA=%LK_HOME%\workbench"
set "LK_DOT_BRANCH=1"
set "LK_CHECKED_TMP="
for /f "usebackq delims=" %%T in (`python -B -S tools\process_temp.py`) do set "LK_CHECKED_TMP=%%T"
if not defined LK_CHECKED_TMP (
 echo Could not verify this copy's working volume. No global setting was changed.
 exit /b 1
)
set "TEMP=%LK_CHECKED_TMP%"
set "TMP=%TEMP%"
set "TMPDIR=%TEMP%"
if not exist "%TEMP%\." exit /b 1
if /i "%~1"=="--paths" (
 python -B -S tools\process_temp.py --check
 if errorlevel 1 exit /b 1
 exit /b 0
)
if /i "%~1"=="--diagnose" (
 python -S tools\local_check.py
 if errorlevel 1 exit /b 1
 exit /b 0
)
if /i "%~1"=="--stop" (
 python -S -m backend --stop
 if errorlevel 1 exit /b 1
 exit /b 0
)
if /i "%~1"=="--test" (
 python -S -m unittest discover -s tests
 if errorlevel 1 exit /b 1
 exit /b 0
)
if /i "%~1"=="--server" (
 python -S -m backend
 if errorlevel 1 exit /b 1
 exit /b 0
)
python -S -m backend --open
if errorlevel 1 pause

exit /b %errorlevel%

:doctor
set "errorlevel="
if not "%~3"=="" goto :doctor_usage
if "%~2"=="" goto :doctor_plain
if /i not "%~2"=="--json" goto :doctor_usage
python -ISB tools\launchkit_doctor.py --json
exit /b %errorlevel%

:doctor_plain
python -ISB tools\launchkit_doctor.py
exit /b %errorlevel%

:doctor_usage
echo Usage: Motion.cmd --doctor [--json]
exit /b 2
