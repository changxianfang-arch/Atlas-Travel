@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.13 -m venv .venv || exit /b 1
)
.venv\Scripts\python.exe -m pip install -r requirements-win.lock || exit /b 1
.venv\Scripts\python.exe -m pip check || exit /b 1
pushd frontend
call npm ci --no-audit --no-fund || exit /b 1
call npm run build || exit /b 1
popd
.venv\Scripts\python.exe -X utf8 backend\check_local.py || exit /b 1
echo Ready. Run start.cmd
