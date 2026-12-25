@echo off
rem Faux Pi - heater limit map: the laptop runs every step, the dryer keeps all its safety stops.
rem Needs the J26 log window open and dryer firmware with the /power command.
title Faux Pi - heater limit map
cd /d "%~dp0"
set "PY=py -3"
%PY% --version >nul 2>&1 || set "PY=python"
%PY% --version >nul 2>&1 || (echo [X] Python not found. It is the same Python the Faux Pi kit uses. & pause & exit /b 1)
echo Both chambers EMPTY, lids closed, J26 log window open. Stay at home during the runs.
echo.
set "W=%*"
if "%W%"=="" set /p "W=Which chamber? left, right or both (add cold, warm or steps for one run; result = only the table): "
if "%W%"=="" exit /b 0
%PY% -I laptop\j26map.py %W%
pause
