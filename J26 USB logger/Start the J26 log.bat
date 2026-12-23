@echo off
rem Faux Pi - start a long heat-run log through a 3.3 V USB-TTL adapter on J26 (it only listens unless you type a command).
rem Close this window (or press Ctrl+C) to stop. Logs go to the J26 logs folder.
title Faux Pi - J26 log
cd /d "%~dp0"
set "PY=py -3"
if exist "..\.venv\Scripts\python.exe" set "PY=..\.venv\Scripts\python.exe"
%PY% --version >nul 2>&1 || set "PY=python"
%PY% --version >nul 2>&1 || (echo [X] Python not found. It is the same Python the Faux Pi kit uses. & pause & exit /b 1)
rem Code 75 = an update over J26 brought new logger files: start it again. This is one line on purpose,
rem because Windows reads a .bat file while it runs, and the update may have replaced this one.
for /l %%I in (1,1,99999) do (%PY% -I laptop\fauxpi_bridge.py usb-log %* & (if errorlevel 76 (pause & exit) else if not errorlevel 75 (pause & exit)))
