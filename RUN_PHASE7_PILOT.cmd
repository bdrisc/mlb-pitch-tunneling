@echo off
setlocal
cd /d "%~dp0"
if not exist ".phase7venv\Scripts\python.exe" (
 echo Run SETUP_PHASE7_RESEARCH.cmd first.
 pause
 exit /b 1
)
".phase7venv\Scripts\python.exe" -u phase7_run.py --scope pilot %*
if errorlevel 1 echo Research failed. Existing completed feature chunks remain reusable.
pause
