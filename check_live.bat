@echo off
cd /d "%~dp0"
title Check real delays
".venv\Scripts\python.exe" scripts\check_live.py
echo.
pause
