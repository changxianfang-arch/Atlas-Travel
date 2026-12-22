@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run setup.cmd first.
  exit /b 1
)
.venv\Scripts\python.exe -X utf8 backend\evaluate.py %*
set "code=%ERRORLEVEL%"
echo Reports: %CD%\reports
exit /b %code%
