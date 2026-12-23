@echo off
rem Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
rem Step 3 of the kit. Run it from the menu: double-click "Faux Pi.bat".
setlocal
title Faux Pi - Step 3: Backup
cd /d "%~dp0..\.."
echo.
echo  =====================================================================
echo   Faux Pi by OzarkVigilanceCommittee
echo   STEP 3 - BACK UP THE DRYER'S CURRENT FIRMWARE   (read only, safe)
echo   Then checks it matches the factory version this kit was made for.
echo  =====================================================================
echo.
call "%~dp0..\common.bat" || goto :fail
echo   Same setup as step 2. Keep the wires steady while it runs (a few seconds).
call "%~dp0..\warn5v.bat" || goto :stopped

rem One pyOCD connection reads the chip's ID and the whole firmware.
set "RAW=%TEMP%\fauxpi_backup.bin"
"%VPY%" -I "%FLASHER%" read "%RAW%" --uid "%TEMP%\board_id.bin"
set "RC=%ERRORLEVEL%"
if "%RC%"=="4" (
  call "%~dp0..\probe_help.bat"
  goto :fail
)
if not "%RC%"=="0" goto :readfail
if not exist "%RAW%" goto :readfail
call "%~dp0..\identify.bat" new haveid || goto :fail

for /f %%T in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd-HHmmss"') do set "STAMP=%%T"
if not defined STAMP set "STAMP=%RANDOM%"
set "OUT=%BACKUPS%\backup_%STAMP%.bin"
move /y "%RAW%" "%OUT%" >nul || goto :readfail
echo  Saved backups\%BOARD%\backup_%STAMP%.bin

echo.
echo  Checking the backup...
"%VPY%" -I "%CHECKPY%" "%OUT%" "%BACKUPS%"
set "RC=%ERRORLEVEL%"
set "ST="
if exist "%STATUSFILE%" set /p ST=<"%STATUSFILE%"
>>"%FLASHLOG%" echo %DATE% %TIME% ^| kit %KITVER% ^| step 3 backup and check ^| status %ST%
if not "%RC%"=="0" goto :stop
echo.
echo  =====================================================================
echo %OKC%  [OK] BACKUP DONE AND CHECKED.%ENDC%
echo   Board %BOARD% %BOARDLABEL%
echo   Its copy is in backups\%BOARD%\MY_FACTORY_BACKUP.bin
echo   Next: choose 4 (Flash the mod) in the menu
echo  =====================================================================
echo.
call "%~dp0..\pause.bat"
exit /b 0

:readfail
echo.
echo  =====================================================================
echo %BADC%  [X] Couldn't read the firmware. Nothing was changed on the dryer.%ENDC%
echo   Re-seat the wires, run step 2 (Test connection), then try again.
echo  =====================================================================
:stop
echo.
call "%~dp0..\pause.bat"
exit /b 1

:fail
echo.
call "%~dp0..\pause.bat"
exit /b 1
:stopped
rem The person typed Q at the 5V warning: nothing was touched.
exit /b 1
