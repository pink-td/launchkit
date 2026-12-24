@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 2
python -ISB tools\repository_desktop.py
set "LK_VERIFY_EXIT=%ERRORLEVEL%"
popd
if not "%LK_VERIFY_EXIT%"=="0" (
  echo LaunchKit verification could not open. Check the copy runtime and Python Tcl/Tk.
  pause
)
exit /b %LK_VERIFY_EXIT%
