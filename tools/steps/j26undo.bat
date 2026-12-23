@echo off
rem Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
rem Put back the build from before the last J26 update, from its backup, over the same cable.
setlocal
title Faux Pi - Undo the last J26 update
cd /d "%~dp0..\.."
echo.
echo  =====================================================================
echo   Faux Pi by OzarkVigilanceCommittee
echo   UNDO THE LAST J26 UPDATE
echo  =====================================================================
echo.
call "%~dp0..\common.bat" || goto :fail
"%VPY%" -I "%ROOT%tools\board.py" last "%BACKUPS%" "%TEMP%\board.bat"
if errorlevel 1 goto :fail
call "%TEMP%\board.bat"
"%VPY%" -I "%ROOT%tools\j26flash.py" undo --board "%BOARD%" --backups "%BACKUPS%"
if errorlevel 5 goto :undofail
if errorlevel 4 goto :same
if errorlevel 1 goto :undofail
>>"%FLASHLOG%" echo %DATE% %TIME% ^| kit %KITVER% ^| J26 undo ^| board %BOARD% ^| RESULT OK, verified
echo.
call "%~dp0..\pause.bat"
exit /b 0
:same
>>"%FLASHLOG%" echo %DATE% %TIME% ^| kit %KITVER% ^| J26 undo ^| board %BOARD% ^| nothing to do, already on the dryer
echo.
call "%~dp0..\pause.bat"
exit /b 0
:undofail
>>"%FLASHLOG%" echo %DATE% %TIME% ^| kit %KITVER% ^| J26 undo ^| board %BOARD% ^| NOT DONE
:fail
echo.
call "%~dp0..\pause.bat"
exit /b 1
