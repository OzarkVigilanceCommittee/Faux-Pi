@echo off
rem Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
rem Finds the ST-Link, reads the connected board's unique ID and points BACKUPS,
rem MYBACKUP, MYMOD, STATUSFILE, FLASHLOG ... at that board's own folder.
rem   call identify.bat new         (step 3: a new board gets a folder)
rem   call identify.bat new haveid  (step 3: the ID was already read with the backup)
rem   call identify.bat             (steps 4/5: the board must already have a backup)
rem One pyOCD connection; it also finds out if the ST-Link is missing.
if /i "%~2"=="haveid" goto :select
echo  Reading this board's ID...
"%VPY%" -I "%FLASHER%" uid "%TEMP%\board_id.bin" >"%TEMP%\uid_log.txt" 2>&1
set "UIDRC=%ERRORLEVEL%"
if "%UIDRC%"=="4" (
  call "%~dp0probe_help.bat"
  exit /b 1
)
if not "%UIDRC%"=="0" del "%TEMP%\board_id.bin" >nul 2>&1
:select
set "NEWFLAG="
if /i "%~1"=="new" set "NEWFLAG=--new"
"%VPY%" -I "%ROOT%tools\board.py" select "%TEMP%\board_id.bin" "%BACKUPS%" "%TEMP%\board.bat" %NEWFLAG%
if errorlevel 1 exit /b 1
call "%TEMP%\board.bat"
echo.
exit /b 0
