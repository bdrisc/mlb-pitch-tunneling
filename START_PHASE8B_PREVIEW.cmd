@echo off
cd /d "%~dp0"
if not exist "data\phase8\site_candidate\index.html" (echo Run RUN_PHASE8B_BUILD.cmd first.&pause&exit /b 1)
where python >nul 2>nul
if %errorlevel%==0 (set "PY=python") else (set "PY=py -3")
%PY% preview_static.py
pause
