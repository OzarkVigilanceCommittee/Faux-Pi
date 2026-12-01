@echo off
rem Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
rem Step 4 of the kit. Run it from the menu: double-click "Faux Pi.bat".
setlocal
title Faux Pi - Step 4: Flash the mod
cd /d "%~dp0..\.."
echo.
echo  =====================================================================
echo   Faux Pi by OzarkVigilanceCommittee
echo   STEP 4 - FLASH THE MOD
echo  =====================================================================
echo.
call "%~dp0..\common.bat" || goto :fail
echo   Before you press a key:
echo     [ ] Dryer power cord UNPLUGGED from the wall
echo     [ ] 4 wires on, held steady (takes about 10-20 seconds)
echo.
call "%~dp0..\pause.bat"
call "%~dp0..\identify.bat" || goto :fail

rem --- Safety gate: only flash after a good, checked backup OF THIS BOARD ---
set "STATUS="
if exist "%STATUSFILE%" set /p STATUS=<"%STATUSFILE%"
if not exist "%MYMOD%" set "STATUS="
if "%STATUS%"=="STOCK_MATCH" goto :gateok
if "%STATUS%"=="SETTINGS_ONLY" goto :gateok
if "%STATUS%"=="ALREADY_MOD" goto :gateok
echo  [STOP] No good backup of this board yet, or step 3 said STOP.
echo         Run step 3 (Back up + check) first and make sure it ends
echo         with  [OK] BACKUP DONE AND CHECKED.
echo.
goto :fail
:gateok
echo   Backup check for this board: %STATUS%  (good)
echo.
"%VPY%" -I "%ROOT%tools\update_mymod.py" "%MYMOD%"
if errorlevel 1 goto :fail

echo  ---------------------------------------------------------------------
echo   CALIBRATION TYPE
echo     1 = Per-chamber: each chamber gets its own temperature correction.
echo         Uses tools\per_chamber_calibration.txt: values measured on the
echo         test unit, or your own from step 7.  [Enter]
echo         Includes the Always On drying timer (beta).
echo     2 = ON-SCREEN calibration (beta): per-chamber start values as in 1,
echo         then fine-tune on the dryer itself. See
echo         "ON-SCREEN CALIBRATION.txt". Includes the Always On
echo         drying timer too. Timer details: "ALWAYS ON TIMER.txt".
echo  ---------------------------------------------------------------------
:askct
set "CT="
set /p CT="  Type 1 or 2 [press Enter for 1]: "
if not defined CT set "CT=1"
if "%CT%"=="1" goto :percal
if "%CT%"=="2" goto :oscal
goto :askct

:oscal
"%VPY%" -I "%ROOT%tools\make_oscal.py" "%MYMOD%" "%MYMODOS%" "%BACKUPS%\ONSCREEN_POINTS.bin"
if errorlevel 1 goto :fail
set "FWFILE=%MYMODOS%"
set "CALNOTE=on-screen calibration"
echo.
echo   Using the on-screen calibration build.
goto :doflash

:percal
"%VPY%" -I "%ROOT%tools\make_percal.py" "%MYMOD%" "%MYMODPC%"
if errorlevel 1 goto :fail
"%VPY%" -I "%ROOT%tools\aotimer.py" "%MYMODPC%"
if errorlevel 1 goto :fail
set "FWFILE=%MYMODPC%"
set "CALNOTE=per-chamber, see tools\per_chamber_calibration.txt"
echo.
echo   Using per-chamber calibration.

:doflash
echo.
"%VPY%" -I "%ROOT%tools\setmax.py" --menu
:askmax
set "MX="
set /p MX="  Type the number [press Enter for 1]: "
set "MAXC="
set "LEVEL="
set "TESTED="
set "LVLFILE=%TEMP%\fauxpi_level.bat"
"%VPY%" -I "%ROOT%tools\setmax.py" --pick "%MX%" --bat "%LVLFILE%"
if errorlevel 1 goto :askmax
call "%LVLFILE%"
del "%LVLFILE%" >nul 2>&1
if not defined MAXC goto :askmax
if "%MAXC%"=="90" goto :maxdone
if "%TESTED%"=="1" goto :makemax
echo.
echo   *********************************************************************
echo   NOT YET TESTED: %LEVEL% (%MAXC% C) hasn't been run on a real dryer
echo   yet. See KNOWN ISSUES.txt.
echo     - Put a thermocouple in each chamber and watch the first runs.
echo     - Stay nearby. Stop if you see an E code, smell hot plastic, or see
echo       any warping.
echo     - Step 5 puts the factory firmware back at any time.
echo   *********************************************************************
set "YN="
set /p YN="  Type Y to use %LEVEL% (%MAXC% C), or just press Enter to choose again: "
if /i not "%YN%"=="Y" goto :askmax
:makemax
set "MAXFILE=%BACKUPS%\MY_MOD_%MAXC%C.bin"
copy /y "%FWFILE%" "%MAXFILE%" >nul || goto :fail
"%VPY%" -I "%ROOT%tools\setmax.py" "%MAXFILE%" %MAXC%
if errorlevel 1 goto :fail
set "FWFILE=%MAXFILE%"
:maxdone
echo.
echo   Heat level: %LEVEL% (%MAXC% C)
echo.
echo   The flasher will show a safety warning. Type 1 and press Enter to flash.
echo.
"%VPY%" -I "%FLASHER%" write "%FWFILE%"
if errorlevel 1 goto :flashfail
>>"%FLASHLOG%" echo %DATE% %TIME% ^| kit %KITVER% ^| step 4 flash mod ^| %LEVEL% %MAXC% C ^| calibration %CALNOTE% ^| board %BOARD% ^| backup check %STATUS% ^| RESULT OK, verified

echo.
echo  =====================================================================
echo   [OK] SUCCESS - %LEVEL% (%MAXC% C) IS ON THE DRYER AND VERIFIED.
echo   Unplug the ST-Link from your computer, remove the 4 wires, put the
echo   dryer back together, then do the first test run (see the test plan in GUIDE.html).
echo  =====================================================================
echo.
call "%~dp0..\pause.bat"
exit /b 0

:flashfail
>>"%FLASHLOG%" echo %DATE% %TIME% ^| kit %KITVER% ^| step 4 flash mod ^| %LEVEL% %MAXC% C ^| calibration %CALNOTE% ^| RESULT FAILED
echo.
echo  =====================================================================
echo   [X] FLASH DID NOT COMPLETE OR DIDN'T VERIFY.
echo   DON'T PANIC - the dryer can't be bricked this way; SWD always works.
echo   Leave everything connected, re-seat the wires, and run this script
echo   again. If it keeps failing, run step 5 (Restore factory firmware)
echo   and send a screenshot to whoever gave you this kit.
echo  =====================================================================
echo.
call "%~dp0..\pause.bat"
exit /b 1

:fail
echo.
call "%~dp0..\pause.bat"
exit /b 1
