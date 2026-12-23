@echo off
rem Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
rem The one script to double-click. It shows where you are and runs each step
rem (tools\steps\*.bat) from a menu. Every step keeps its own checks.
setlocal EnableExtensions
set "KIT=%~dp0"
cd /d "%KIT%"
call "%KIT%tools\common.bat" nocheck || goto :blocked

:menu
cd /d "%KIT%"
title Faux Pi %KITVER%
cls
echo.
echo  =====================================================================
echo   FAUX PI %KITVER%  -  by OzarkVigilanceCommittee
echo   Same Pi, Hotter Oven.  Creality Space Pi X4 Lite (DB-06)
echo  =====================================================================
call :status
echo.
echo     1  Setup                      once; needs internet; no hardware
echo     2  Test connection            only reads; changes nothing
echo     3  Back up + check            saves this dryer's own firmware
echo     4  Flash the mod              heat level, then how to calibrate
echo     5  Restore factory firmware   undo, any time
echo     6  Make test report           TEST REPORT.txt to send back
echo     7  Calibration helper         optional: thermocouple readings
echo.
echo     G  Guided: steps 1-4 in order, stopping at the first %BADC%[X]%ENDC%
echo     Q  Quit
echo.
call :getkey 1234567GQ "  Press a number or letter: " 9
set "PICK=%KEYNUM%"
if "%PICK%"=="9" exit /b 0
if "%PICK%"=="8" goto :guided
set "STEP="
if "%PICK%"=="1" set "STEP=setup"
if "%PICK%"=="2" set "STEP=test"
if "%PICK%"=="3" set "STEP=backup"
if "%PICK%"=="4" set "STEP=flash"
if "%PICK%"=="5" set "STEP=restore"
if "%PICK%"=="6" set "STEP=report"
if "%PICK%"=="7" set "STEP=calibrate"
if defined STEP call :runstep %STEP%
goto :menu

rem Runs one step. If it doesn't finish, offer to try it again right away.
:runstep
call "%KIT%tools\steps\%~1.bat"
if not errorlevel 1 exit /b 0
echo.
echo  That step didn't finish. Fix what it said (wires, power, folder...), then:
call :getkey RM "  Press R to try it again, or M to go back to the menu: " 2
if "%KEYNUM%"=="2" exit /b 1
echo.
goto :runstep

:guided
cls
echo.
echo  GUIDED: setup (if it isn't done yet), test connection, back up, flash.
echo  It stops at the first step that doesn't end with %OKC%[OK]%ENDC%.
echo.
if exist "%VPY%" goto :g2
call :runstep setup || goto :gstop
:g2
call :runstep test || goto :gstop
call :runstep backup || goto :gstop
call :runstep flash || goto :gstop
goto :menu
:gstop
echo.
echo  Guided stopped. Press G again, or that step's number, to carry on.
echo.
call "%KIT%tools\pause.bat"
goto :menu

rem Reads one key: %1 = allowed keys, %2 = prompt, %3 = answer if input ends.
rem Sets KEYNUM to the key's position in %1, like choice. The automated tests
rem (FAUXPI_UNATTENDED=1) type their answers as lines instead.
:getkey
set "KEYNUM=0"
if defined FAUXPI_UNATTENDED goto :getkey_line
choice /c %~1 /n /m "%~2"
set "KEYNUM=%ERRORLEVEL%"
exit /b 0
:getkey_line
set "K="
set /p "K=%~2"
if not defined K (set "KEYNUM=%~3" & exit /b 0)
set "KS=%~1"
set /a GI=0
:getkey_scan
call set "GC=%%KS:~%GI%,1%%"
if "%GC%"=="" goto :getkey_line
set /a GI+=1
if /i "%GC%"=="%K%" (set "KEYNUM=%GI%" & exit /b 0)
goto :getkey_scan

:status
setlocal EnableDelayedExpansion
set "S1=not done yet - start with 1 or G"
if exist "%VPY%" set "S1=done"
echo   Setup:  !S1!
set "LB="
if exist "%BACKUPS%\LAST_BOARD.txt" set /p LB=<"%BACKUPS%\LAST_BOARD.txt"
if not defined LB goto :stnone
set "BD=%BACKUPS%\%LB%"
set "LBL=%LB%"
if exist "%BD%\label.txt" set /p LBL=<"%BD%\label.txt"
set "BST=none yet"
if exist "%BD%\backup_status.txt" set /p BST=<"%BD%\backup_status.txt"
echo   Dryer:  !LBL!   backup check: !BST!
set "LAST="
if exist "%BD%\flash_log.txt" for /f "usebackq delims=" %%L in ("%BD%\flash_log.txt") do set "LAST=%%L"
if not defined LAST goto :stdone
set "LA=" & set "LS=" & set "LC="
for /f "tokens=1,3,4 delims=|" %%A in ("!LAST!") do (set "LA=%%A" & set "LS=%%B" & set "LC=%%C")
echo   Last:   !LA!-!LS!-!LC!
if not "!LAST:FAILED=!"=="!LAST!" echo           (that step FAILED - see its message)
:stdone
endlocal & exit /b 0
:stnone
echo   Dryer:  none backed up on this computer yet
endlocal & exit /b 0

:blocked
call "%KIT%tools\pause.bat"
exit /b 1
