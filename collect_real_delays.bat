@echo off
cd /d "%~dp0"
.venv\Scripts\python.exe scripts\collect_real_delays.py %*
pause
