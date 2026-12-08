@echo off
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (py -3 phase8_export.py) else (python phase8_export.py)
if errorlevel 1 echo Benchmark failed. Copy the error message before closing.
pause
