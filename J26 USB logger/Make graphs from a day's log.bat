@echo off
rem Faux Pi - make graph pages from the J26 logs for one day (or two dates = a range).
rem Pages go to the J26 logs\graphs folder and open in the browser.
title Faux Pi - J26 graphs from a day's log
cd /d "%~dp0"
set "PY=py -3"
if exist "..\.venv\Scripts\python.exe" set "PY=..\.venv\Scripts\python.exe"
%PY% --version >nul 2>&1 || set "PY=python"
%PY% --version >nul 2>&1 || (echo [X] Python not found. It is the same Python the Faux Pi kit uses. & pause & exit /b 1)
set "D=%*"
if "%D%"=="" set /p "D=Which day? YYYY-MM-DD (two dates with a space = a range; just Enter = today): "
%PY% -I laptop\fauxpi_bridge.py graphs %D%
pause
