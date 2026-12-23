@echo off
rem Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
rem Step 5 of the kit. Run it from the menu: double-click "Faux Pi.bat".
setlocal
title Faux Pi - Step 5: Restore factory firmware
cd /d "%~dp0..\.."
echo.
echo  =====================================================================
echo   Faux Pi by OzarkVigilanceCommittee
echo   RESTORE FACTORY FIRMWARE  (undo the mod, back to 75 C max)
echo  =====================================================================
echo.
call "%~dp0..\common.bat" || goto :fail
echo   Keep the 4 wires steady while it writes (about 10-20 seconds).
call "%~dp0..\warn5v.bat" || goto :stopped
call "%~dp0..\identify.bat" || goto :fail
if not exist "%MYBACKUP%" goto :nobackup
echo   This puts back THIS BOARD'S OWN factory backup:
echo     backups\%BOARD%\MY_FACTORY_BACKUP.bin
echo.
echo     1 = Restore it
echo     0 = Cancel
echo.
set "CH="
set /p CH="  Type 1 or 0 and press Enter: "
if "%CH%"=="1" goto :mine
echo  Canceled. Nothing was changed.
goto :fail

:nobackup
echo %BADC% [X] There's no factory backup for this board yet.%ENDC%
echo      Run step 3 (Back up + check) first. It reads the dryer and
echo      saves a factory copy, even if the dryer already has a mod on it
echo      (the mod is undone and the result is checked against factory).
goto :fail

:mine
set "FW=%MYBACKUP%"

:go
echo.
echo   The flasher will show a safety warning. Type 1 and press Enter.
echo.
"%VPY%" -I "%FLASHER%" write "%FW%"
if errorlevel 1 goto :flashfail
>>"%FLASHLOG%" echo %DATE% %TIME% ^| kit %KITVER% ^| step 5 restore factory ^| choice %CH% ^| RESULT OK, verified
echo.
echo  =====================================================================
echo %OKC%  [OK] FACTORY FIRMWARE RESTORED AND VERIFIED.%ENDC%
echo  =====================================================================
echo.
call "%~dp0..\pause.bat"
exit /b 0

:flashfail
>>"%FLASHLOG%" echo %DATE% %TIME% ^| kit %KITVER% ^| step 5 restore factory ^| choice %CH% ^| RESULT FAILED
echo.
echo %BADC% [X] Didn't complete. Re-seat the wires and run this again.%ENDC%
echo      Still failing? Send a screenshot to whoever gave you this kit.
:fail
echo.
call "%~dp0..\pause.bat"
exit /b 1
:stopped
rem The person typed Q at the 5V warning: nothing was touched.
exit /b 1
