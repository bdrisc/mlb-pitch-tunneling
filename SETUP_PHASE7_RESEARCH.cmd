@echo off
setlocal
cd /d "%~dp0"
if not exist ".phase7venv\Scripts\python.exe" (
 where python >nul 2>&1
 if errorlevel 1 (py -3 -m venv .phase7venv) else (python -m venv .phase7venv)
 if errorlevel 1 goto failed
)
".phase7venv\Scripts\python.exe" -m pip install -r requirements-phase7.txt
if errorlevel 1 goto failed
echo Research dependencies ready. Run pilot next.
pause
exit /b 0
:failed
echo Research dependency setup failed.
pause
exit /b 1
