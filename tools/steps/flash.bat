@echo off
rem Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
rem Step 4 of the kit. Run it from the menu: double-click "Faux Pi.bat".
rem FAUXPI_VIA=J26 (set by j26update.bat): same build, but it goes in over the J26 cable.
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
if /i "%FAUXPI_VIA%"=="J26" goto :viaj26
echo   Keep the 4 wires steady while it writes (about 10-20 seconds).
call "%~dp0..\warn5v.bat" || goto :stopped
call "%~dp0..\identify.bat" || goto :fail

goto :boardok
:viaj26
echo   Over the J26 cable: the dryer stays closed and plugged in, no ST-Link.
echo   Both chambers must be off. It works only if the dryer already has the
echo   J26 updater, which this step puts on over the ST-Link the first time.
echo.
"%VPY%" -I "%ROOT%tools\board.py" last "%BACKUPS%" "%TEMP%\board.bat"
if errorlevel 1 goto :fail
call "%TEMP%\board.bat"
:boardok
rem --- Safety gate: only flash after a good, checked backup OF THIS BOARD ---
set "STATUS="
if exist "%STATUSFILE%" set /p STATUS=<"%STATUSFILE%"
if not exist "%MYMOD%" set "STATUS="
if "%STATUS%"=="STOCK_MATCH" goto :gateok
if "%STATUS%"=="SETTINGS_ONLY" goto :gateok
if "%STATUS%"=="ALREADY_MOD" goto :gateok
echo %BADC% [STOP] No good backup of this board yet, or step 3 said STOP.%ENDC%
echo         Run step 3 (Back up + check) first and make sure it ends
echo         with  %OKC%[OK] BACKUP DONE AND CHECKED%ENDC%.
echo.
goto :fail
:gateok
echo   Backup check for this board: %STATUS%  (good)
echo.
"%VPY%" -I "%ROOT%tools\update_mymod.py" "%MYMOD%"
if errorlevel 1 goto :fail

rem Every flash gets the on-screen calibration build. With no on-screen points
rem saved it reads exactly like the plain per-chamber build; how to calibrate is
rem chosen after the flash. Fallback for an on-screen problem only (not in the
rem menu): set FAUXPI_PLAIN_PERCHAMBER=1 before running this step.
if defined FAUXPI_PLAIN_PERCHAMBER goto :percal

:oscal
"%VPY%" -I "%ROOT%tools\make_oscal.py" "%MYMOD%" "%MYMODOS%" "%BACKUPS%\ONSCREEN_POINTS.bin"
if errorlevel 1 goto :fail
"%VPY%" -I "%ROOT%tools\uartstat.py" "%MYMODOS%"
if errorlevel 1 goto :fail
"%VPY%" -I "%ROOT%tools\j26cmd.py" "%MYMODOS%"
if errorlevel 1 goto :fail
"%VPY%" -I "%ROOT%tools\steadyheat.py" "%MYMODOS%"
if errorlevel 1 goto :fail
"%VPY%" -I "%ROOT%tools\safetystops.py" "%MYMODOS%"
if errorlevel 1 goto :fail
set "FWFILE=%MYMODOS%"
set "CALNOTE=on-screen calibration"
echo.
echo   Calibration: per-chamber starting values (above), with on-screen
echo   calibration built in for fine-tuning on the dryer after this step.
goto :doflash

:percal
"%VPY%" -I "%ROOT%tools\make_percal.py" "%MYMOD%" "%MYMODPC%"
if errorlevel 1 goto :fail
"%VPY%" -I "%ROOT%tools\aotimer.py" "%MYMODPC%"
if errorlevel 1 goto :fail
"%VPY%" -I "%ROOT%tools\steadyheat.py" "%MYMODPC%"
if errorlevel 1 goto :fail
"%VPY%" -I "%ROOT%tools\safetystops.py" "%MYMODPC%"
if errorlevel 1 goto :fail
set "FWFILE=%MYMODPC%"
set "CALNOTE=per-chamber, see tools\per_chamber_calibration.txt"
echo.
echo   Using the PLAIN per-chamber build (FAUXPI_PLAIN_PERCHAMBER is set):
echo   no on-screen calibration on the dryer.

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
echo   yet. See KNOWN ISSUES.pdf.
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
if defined FAUXPI_PLAIN_PERCHAMBER goto :noupd
rem Always the last change to the image: it saves a checksum of the finished program.
"%VPY%" -I "%ROOT%tools\j26updater.py" "%FWFILE%" "%KITVER% %MAXC% C"
if errorlevel 1 goto :fail
:noupd
if /i "%FAUXPI_VIA%"=="J26" goto :j26write
echo   The flasher will show a safety warning. Type 1 and press Enter to flash.
echo.
"%VPY%" -I "%FLASHER%" write "%FWFILE%"
if errorlevel 1 goto :flashfail
goto :written
:j26write
"%VPY%" -I "%ROOT%tools\j26flash.py" write "%FWFILE%" --board "%BOARD%" --backups "%BACKUPS%"
if errorlevel 5 goto :j26fail
if errorlevel 4 goto :j26same
if errorlevel 1 goto :j26fail
>>"%FLASHLOG%" echo %DATE% %TIME% ^| kit %KITVER% ^| J26 update ^| %LEVEL% %MAXC% C ^| board %BOARD% ^| RESULT OK, verified
echo.
call "%~dp0..\pause.bat"
exit /b 0
:j26same
>>"%FLASHLOG%" echo %DATE% %TIME% ^| kit %KITVER% ^| J26 update ^| %LEVEL% %MAXC% C ^| board %BOARD% ^| nothing to do, already on the dryer
echo.
call "%~dp0..\pause.bat"
exit /b 0
:written
>>"%FLASHLOG%" echo %DATE% %TIME% ^| kit %KITVER% ^| step 4 flash mod ^| %LEVEL% %MAXC% C ^| calibration %CALNOTE% ^| board %BOARD% ^| backup check %STATUS% ^| RESULT OK, verified

echo.
echo  =====================================================================
echo %OKC%  [OK] SUCCESS - %LEVEL% (%MAXC% C) IS ON THE DRYER AND VERIFIED.%ENDC%
echo   Unplug the ST-Link from your computer, remove the 4 wires and put the
echo   dryer back together.
echo  =====================================================================
if defined FAUXPI_PLAIN_PERCHAMBER goto :plaindone
echo.
echo   NEXT: CALIBRATE YOUR OWN DRYER
echo   The temperatures now come from starting values measured on the
echo   developer's dryer. Yours can be a few degrees off. With a K-type
echo   thermocouple at the spool, pick how you want to correct them:
echo.
echo     1 = On the dryer itself (no re-flash). At 4-5 settings per chamber,
echo         match the display to the probe with the dryer's buttons.
echo         How: "ON-SCREEN CALIBRATION.pdf".
echo     2 = Readings on the computer. Write down the probe reading at 40, 55,
echo         70, 85 and 100 C in each chamber (a two-probe meter does both
echo         chambers at once), enter them in step 7, then run step 4 again.
echo         Step 4 then clears any on-screen points, because they were
echo         corrections to the old starting values.
echo         How: "CALIBRATION - DMM and K-type method.html".
echo     3 = Later. The dryer works now; just know the display may be off by a
echo         few degrees until you calibrate.
echo.
set "CALPICK="
set /p CALPICK="  Type 1, 2 or 3 [press Enter for 3]: "
rem Labels, not ( ) blocks: KITVER holds "(date)", and a ")" inside a block ends it.
if "%CALPICK%"=="1" goto :calonscreen
if "%CALPICK%"=="2" goto :calreadings
echo.
echo   OK - calibrate later. Choose 4 again after step 7, or use the dryer's
echo   on-screen calibration any time.
>>"%FLASHLOG%" echo %DATE% %TIME% ^| kit %KITVER% ^| calibration next: later
goto :calend
:calonscreen
echo.
echo   On the dryer: probe at the spool, set the chamber, wait until steady,
echo   hold UP+DOWN about 2 s until CAL blinks, press SET twice, then UP/DOWN
echo   until the display matches the probe. SET saves. Opening the guide...
if not defined FAUXPI_UNATTENDED start "" "%ROOT%ON-SCREEN CALIBRATION.pdf"
>>"%FLASHLOG%" echo %DATE% %TIME% ^| kit %KITVER% ^| calibration next: on the dryer
goto :calend
:calreadings
echo.
echo   Readings on the computer: measure 40, 55, 70, 85 and 100 C in each
echo   chamber, then choose 7 in the Faux Pi menu, then 4 again.
>>"%FLASHLOG%" echo %DATE% %TIME% ^| kit %KITVER% ^| calibration next: readings + step 7
:calend
echo.
call "%~dp0..\pause.bat"
exit /b 0

:plaindone
echo.
call "%~dp0..\pause.bat"
exit /b 0

:flashfail
>>"%FLASHLOG%" echo %DATE% %TIME% ^| kit %KITVER% ^| step 4 flash mod ^| %LEVEL% %MAXC% C ^| calibration %CALNOTE% ^| RESULT FAILED
echo.
echo  =====================================================================
echo %BADC%  [X] FLASH DID NOT COMPLETE OR DIDN'T VERIFY.%ENDC%
echo   DON'T PANIC - the dryer can't be bricked this way; SWD always works.
echo   Leave everything connected, re-seat the wires, and run this script
echo   again. If it keeps failing, run step 5 (Restore factory firmware)
echo   and send a screenshot to whoever gave you this kit.
echo  =====================================================================
echo.
call "%~dp0..\pause.bat"
exit /b 1

:j26fail
>>"%FLASHLOG%" echo %DATE% %TIME% ^| kit %KITVER% ^| J26 update ^| %LEVEL% %MAXC% C ^| NOT DONE
:fail
echo.
call "%~dp0..\pause.bat"
exit /b 1
:stopped
rem The person typed Q at the 5V warning: nothing was touched.
exit /b 1
