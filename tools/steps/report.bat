@echo off
rem Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
rem Step 6 of the kit. Run it from the menu: double-click "Faux Pi.bat".
setlocal
title Faux Pi - Step 6: Make a test report
cd /d "%~dp0..\.."
echo.
echo  =====================================================================
echo   Faux Pi by OzarkVigilanceCommittee
echo   STEP 6 - MAKE A TEST REPORT   (no hardware needed)
echo   Creates "TEST REPORT.txt" in this folder with the kit and firmware
echo   details filled in. Add what you saw on the dryer, then send it back
echo   to whoever gave you this kit.
echo  =====================================================================
echo.
call "%~dp0..\common.bat" nocheck || goto :fail
set "RPT=%ROOT%TEST REPORT.txt"
if not exist "%VPY%" goto :basic
"%VPY%" -I "%ROOT%tools\board.py" last "%BACKUPS%" "%TEMP%\board.bat"
if errorlevel 1 goto :noboard
call "%TEMP%\board.bat"
"%VPY%" -I "%ROOT%tools\make_report.py" "%ROOT%." "%KITVER%" "%BACKUPS%" "%BOARD%"
if errorlevel 1 goto :basic
goto :open

:noboard
echo   No dryer has been backed up in this folder yet, so the report covers the
echo   kit and this computer only. That's fine if a step stopped early.
"%VPY%" -I "%ROOT%tools\make_report.py" "%ROOT%." "%KITVER%"
if errorlevel 1 goto :basic
goto :open

:basic
rem Setup not run, or Python failed: write a short report with Windows tools only.
echo   Making a short report (Setup hasn't been run in this folder, or Python
echo   couldn't start). Run step 1 (Setup) first for a full report.
>"%RPT%" echo FAUX PI - TEST REPORT [SHORT]
>>"%RPT%" echo ==========================================
>>"%RPT%" echo Faux Pi by OzarkVigilanceCommittee
>>"%RPT%" echo Generated : %DATE% %TIME%
>>"%RPT%" echo Kit       : %KITVER%
>>"%RPT%" echo Setup     : NOT RUN or Python not working in this kit folder
>>"%RPT%" ver
>>"%RPT%" echo.
>>"%RPT%" echo Which step stopped, and the last lines it showed: ________________
>>"%RPT%" echo.
>>"%RPT%" echo What you were doing, and anything else you noticed: ______________
>>"%RPT%" echo.
>>"%RPT%" echo Please attach a screenshot of the window that stopped.

:open
echo.
echo %OKC% [OK] Opening the report in Notepad - fill in the blanks and save it.%ENDC%
if not defined FAUXPI_UNATTENDED start "" notepad "%ROOT%TEST REPORT.txt"
echo.
call "%~dp0..\pause.bat"
exit /b 0

:fail
echo.
echo %BADC% [X] Couldn't make the report. Send a screenshot to whoever gave you this kit.%ENDC%
call "%~dp0..\pause.bat"
exit /b 1
