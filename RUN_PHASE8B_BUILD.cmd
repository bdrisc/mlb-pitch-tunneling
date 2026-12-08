@echo off
cd /d "%~dp0"
where python >nul 2>nul
if %errorlevel%==0 (set "PY=python") else (set "PY=py -3")
%PY% build_static_site.py
if errorlevel 1 echo Build did not complete. Do not publish. See console output. Use a fresh output directory for retry.
pause
