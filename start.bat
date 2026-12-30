@echo off
setlocal
cd /d "%~dp0"
title Rail co-pilot
set "VPY=.venv\Scripts\python.exe"

if exist ".venv\ready.txt" goto run

set "PY="
py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1 && set "PY=python"
if not defined PY goto nopython

echo First run: installing. This needs internet and takes a minute or two.
%PY% -m venv .venv
if errorlevel 1 goto failed
"%VPY%" -m pip install -e .
if errorlevel 1 goto failed
echo ok> ".venv\ready.txt"

:run
echo Keep this window open. Press Ctrl+C to stop.
"%VPY%" -m railcopilot.web %*
if errorlevel 1 goto failed
goto end

:nopython
echo Python 3.10 or newer was not found. Install it from https://www.python.org/downloads/
echo and tick "Add python.exe to PATH", then run this file again.
goto end

:failed
echo.
echo Something went wrong. Copy the text above and send it to Claude.

:end
pause
