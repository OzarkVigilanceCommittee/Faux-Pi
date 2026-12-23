@echo off
rem Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
rem Step 1 of the kit. Run it from the menu: double-click "Faux Pi.bat".
setlocal
title Faux Pi - Step 1: Setup
cd /d "%~dp0..\.."
echo.
echo  =====================================================================
echo   Faux Pi by OzarkVigilanceCommittee
echo   STEP 1 - SETUP  (run once, needs internet, takes about 5 minutes)
echo   No hardware needed. The ST-Link does NOT need to be plugged in.
echo  =====================================================================
echo.
call "%~dp0..\common.bat" nocheck || goto :fail

echo  [1/4] Looking for Python...
call :findpy
if defined PY goto :havepy
echo        No suitable Python found. Installing Python 3.12 alongside anything you have
echo        (Windows may ask to allow it)...
winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
call :findpy
if defined PY goto :havepy
echo.
echo %BADC% [X] Couldn't install Python automatically.%ENDC%
echo      Install it from https://www.python.org/downloads/ (check "Add python.exe to PATH"),
echo      then run this script again.
goto :fail

:havepy
echo        Using: %PY%
%PY% --version
echo.
echo  [2/4] Creating a private Python environment in this folder...
if not exist "%VPY%" goto :makevenv
"%VPY%" -c "import sys; sys.exit(0 if (3, 8) <= sys.version_info[:2] <= (3, 13) else 1)" >nul 2>&1
if errorlevel 1 goto :oldvenv
rem A setup that stopped partway can leave an environment without pip: rebuild it.
"%VPY%" -m pip --version >nul 2>&1
if not errorlevel 1 goto :venvok
echo        The environment from an earlier try is incomplete - rebuilding it...
goto :rmvenv
:oldvenv
echo        Old environment uses an unsupported Python - rebuilding it...
:rmvenv
rmdir /s /q "%ROOT%.venv"
:makevenv
%PY% -m venv "%ROOT%.venv"
:venvok
if not exist "%VPY%" goto :fail
"%VPY%" -m pip --version >nul 2>&1
if not errorlevel 1 goto :pipok
echo.
echo %BADC% [X] Python made the environment without pip. Reinstall Python from%ENDC%
echo      https://www.python.org/downloads/ (default options), then run setup again.
rmdir /s /q "%ROOT%.venv"
goto :fail
:pipok
"%VPY%" -m pip install --upgrade pip --quiet --disable-pip-version-check
echo        Installing pyOCD (the flashing tool)...
"%VPY%" -m pip install -r "%ROOT%requirements.txt" --quiet --disable-pip-version-check
if errorlevel 1 goto :fail
echo.
echo  [3/4] Downloading support for the dryer's chip (GD32F303). Can take 1-3 minutes...
"%VPY%" -m pyocd list --targets 2>nul | findstr /i "gd32f303cb" >nul
if not errorlevel 1 goto :packok
"%VPY%" -m pyocd pack install gd32f303cb
rem One failed download leaves this chip out of pyOCD's list, and pyOCD keeps that list.
set TRIES=0
:packcheck
"%VPY%" -m pyocd list --targets 2>nul | findstr /i "gd32f303cb" >nul
if not errorlevel 1 goto :packok
set /a TRIES+=1
if %TRIES% GTR 3 goto :fail
echo        The chip list is incomplete (a download failed). Downloading it again...
rem Wait 10 seconds before the second try and 30 before the third (ping works as a timer).
if %TRIES%==2 ping -n 11 127.0.0.1 >nul
if %TRIES%==3 ping -n 31 127.0.0.1 >nul
"%VPY%" -m pyocd pack install --update gd32f303cb
goto :packcheck
:packok
"%VPY%" -m pyocd pack install gd32f303cb
"%VPY%" -m pyocd list --targets 2>nul | findstr /i "gd32f303cb" >nul
if not errorlevel 1 goto :packok
rem One failed download leaves this chip out of pyOCD's list, and pyOCD keeps that list.
echo        The chip list is incomplete (a download failed). Downloading it again...
"%VPY%" -m pyocd pack install --update gd32f303cb
"%VPY%" -m pyocd list --targets 2>nul | findstr /i "gd32f303cb" >nul
if errorlevel 1 goto :fail
:packok
echo        Chip support installed.
echo.
echo  [4/4] Self-test (checks the kit's tools without touching any hardware)...
"%VPY%" -I "%FLASHER%" selftest
if errorlevel 1 goto :fail
echo.
echo  =====================================================================
echo %OKC%  [OK] SETUP COMPLETE.%ENDC%
echo   Next: plug in the ST-Link and choose 2 (Test connection) in the menu
echo  =====================================================================
echo.
call "%~dp0..\pause.bat"
exit /b 0

:fail
echo.
echo  =====================================================================
echo %BADC%  [X] SETUP DID NOT FINISH. Nothing was changed on the dryer.%ENDC%
echo   Send a screenshot of this window to whoever gave you this kit.
echo  =====================================================================
echo.
call "%~dp0..\pause.bat"
exit /b 1

rem Find Python 3.8-3.13. Newer versions (3.14+) don't have pyOCD's parts for Windows yet.
:findpy
set "PY="
rem FAUXPI_PYTHON: use this Python instead (the automatic tests set it)
if defined FAUXPI_PYTHON call :trypy "%FAUXPI_PYTHON%"
for %%V in (312 313 311) do if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" call :trypy "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe"
for %%V in (3.12 3.13 3.11) do if not defined PY if exist "%LOCALAPPDATA%\Python\pythoncore-%%V-64\python.exe" call :trypy "%LOCALAPPDATA%\Python\pythoncore-%%V-64\python.exe"
if not defined PY call :trypy python
exit /b 0

:trypy
%* -c "import sys; sys.exit(0 if (3, 8) <= sys.version_info[:2] <= (3, 13) else 1)" >nul 2>&1
if not errorlevel 1 set PY=%*
exit /b 0
