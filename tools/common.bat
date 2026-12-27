@echo off
rem Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
rem Shared settings for the kit's scripts. Faux Pi.bat and tools\steps\*.bat call this.
rem Colors: [OK] lines green, [X] and [STOP] lines red, as the guides show them.
rem (Windows 10 and later; ESC is the escape character that starts a color code.)
for /f %%A in ('echo prompt $E^| cmd') do set "ESC=%%A"
set "OKC=%ESC%[92m"
set "BADC=%ESC%[91m"
set "ENDC=%ESC%[0m"
set "ROOT=%~dp0.."
for %%I in ("%ROOT%") do set "ROOT=%%~fI\"
rem Python can't build its environment on a network share (mapped drive or
rem \\server\share path): stop early with a clear message. To skip this check,
rem set FAUXPI_ALLOW_NETWORK=1 before running a step.
if defined FAUXPI_ALLOW_NETWORK goto :netok
if "%ROOT:~0,2%"=="\\" goto :network
set "DRV="
for %%I in ("%ROOT%") do set "DRV=%%~dI"
if defined DRV (net use %DRV% >nul 2>&1 && goto :network)
:netok
rem Use the short 8.3 form of the path (no spaces), e.g. C:\Users\JOHNSM~1\...
set "SROOT="
for %%I in ("%ROOT%.") do set "SROOT=%%~sI"
if defined SROOT set "ROOT=%SROOT%\"
set "VPY=%ROOT%.venv\Scripts\python.exe"
set "FLASHER=%ROOT%tools\fauxpi.py"
set "CHECKPY=%ROOT%tools\check_backup.py"
set "BACKUPS=%ROOT%backups"
rem Each board's files live in backups\<board id>\ - tools\identify.bat sets
rem MYBACKUP, MYMOD, MYMODPC, MYMODOS, STATUSFILE and FLASHLOG for the connected board.
set "KITVER=V8.15.1(b) (2026-12-27)"
rem Save each connection's speed and time to flash_log.txt and a full copy of the
rem Python tools' output to session_log.txt (both in the board's backup folder).
set "FAUXPI_KITLOG=1"
if not "%ROOT: =%"=="%ROOT%" goto :spaces
if not exist "%ROOT%tmp" mkdir "%ROOT%tmp"
if not exist "%BACKUPS%" mkdir "%BACKUPS%"
rem Keep temp files inside this folder (the flasher can't handle spaces in paths).
set "TEMP=%ROOT%tmp"
set "TMP=%ROOT%tmp"
if /i "%~1"=="nocheck" exit /b 0
if not exist "%VPY%" goto :nosetup
exit /b 0

:nosetup
echo.
echo %BADC% [X] Setup hasn't been run yet. Choose 1 (Setup) in the Faux Pi menu first.%ENDC%
echo.
exit /b 1

:network
echo.
echo %BADC% [X] This folder is on a NETWORK drive:%ENDC%
echo        %ROOT%
echo      Python can't set itself up there, and your dryer's backup belongs
echo      on your PC anyway. Copy the whole kit folder to your PC (for example
echo      your Desktop, or C:\FauxPi-Beta), delete any .venv folder that came
echo      along, and run the steps from the copy.
echo.
exit /b 1

:spaces
echo.
echo %BADC% [X] The folder this is in has a SPACE somewhere in its location:%ENDC%
echo        %ROOT%
echo      The flashing tool can't handle spaces. Move the whole kit
echo      folder to  C:\FauxPi-Beta
echo      and run the script again from there.
echo.
exit /b 1
