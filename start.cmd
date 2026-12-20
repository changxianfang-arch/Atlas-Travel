@echo off
cd /d "%~dp0backend"
set "PYTHONUTF8=1"
set "PATH=%~dp0.venv\Scripts;%PATH%"
echo http://127.0.0.1:8130
"%~dp0.venv\Scripts\python.exe" -u start_local.py
if errorlevel 1 pause

