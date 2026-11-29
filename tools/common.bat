@echo off
rem Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
rem Shared settings for the kit's scripts. The numbered scripts call this.
set "ROOT=%~dp0.."
for %%I in ("%ROOT%") do set "ROOT=%%~fI\"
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
set "KITVER=V8.4.1(b) (2026-11-29)"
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
echo  [X] Setup hasn't been run yet. Double-click "1 - Setup.bat" first.
echo.
exit /b 1

:spaces
echo.
echo  [X] The folder this is in has a SPACE somewhere in its location:
echo        %ROOT%
echo      The flashing tool can't handle spaces. Move the whole kit
echo      folder to  C:\FauxPi-Beta
echo      and run the script again from there.
echo.
exit /b 1
