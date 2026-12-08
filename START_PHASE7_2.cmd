@echo off
setlocal
cd /d "%~dp0"
set "PYTHON_CMD=python"
where python >nul 2>&1
if errorlevel 1 set "PYTHON_CMD=py -3"
if not exist "data\pitches.sqlite" (
 echo Existing pitch database not found. Extract into your existing Phase 7 folder.
 pause
 exit /b 1
)
echo Phase 7.2 - existing validated index and saved research results; no rebuild.
%PYTHON_CMD% server.py --port 8059
if errorlevel 1 pause
