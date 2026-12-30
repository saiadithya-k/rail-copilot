@echo off
rem Opens the monitor page. If start.bat is already running, just open http://127.0.0.1:8000/monitor
call "%~dp0start.bat" --monitor
