@echo off
rem Faux Pi - list the USB serial (COM) ports, to check the USB-TTL adapter is seen.
cd /d "%~dp0"
set "PY=py -3"
if exist "..\.venv\Scripts\python.exe" set "PY=..\.venv\Scripts\python.exe"
%PY% --version >nul 2>&1 || set "PY=python"
%PY% -I laptop\fauxpi_bridge.py ports
pause
