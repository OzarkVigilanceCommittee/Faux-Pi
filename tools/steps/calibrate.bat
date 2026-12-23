@echo off
rem Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
rem Step 7 of the kit. Run it from the menu: double-click "Faux Pi.bat".
setlocal
title Faux Pi - Step 7: Per-chamber calibration helper
cd /d "%~dp0..\.."
echo.
echo  =====================================================================
echo   Faux Pi by OzarkVigilanceCommittee
echo   STEP 7 - PER-CHAMBER CALIBRATION HELPER  (optional, no hardware)
echo   For people with a thermocouple. Turns your readings into a separate
echo   temperature correction for each chamber, used by step 4.
echo  =====================================================================
echo.
echo   How to measure: "CALIBRATION - DMM and K-type method.html"
echo.
echo   Measure each chamber at 40, 55, 70, 85 and 100 C (95 for Crispy, 90 for
echo   Original Recipe), with no on-screen points saved on the dryer.
echo.
echo   1. Notepad opens tools\calibration_points.csv. It has the
echo      developer's readings as examples - replace them with yours.
echo   2. Save and CLOSE Notepad to continue.
echo.
call "%~dp0..\pause.bat"
call "%~dp0..\common.bat" || goto :fail
start /wait "" notepad "%ROOT%tools\calibration_points.csv"
echo.
echo  Calculating...
"%VPY%" -I "%ROOT%tools\fit_calibration.py" "%ROOT%tools\calibration_points.csv"
if errorlevel 1 goto :fail
echo.
echo  =====================================================================
echo %OKC%  [OK] Saved. Run step 4 (Flash the mod) to put these values on the%ENDC%
echo   dryer. They become its starting values; step 4 clears any on-screen
echo   points, because those were corrections to the old values.
echo  =====================================================================
echo.
call "%~dp0..\pause.bat"
exit /b 0

:fail
echo.
echo %BADC% [X] Nothing was changed. Fix the readings in the file and try again,%ENDC%
echo      or send a screenshot to whoever gave you this kit.
echo.
call "%~dp0..\pause.bat"
exit /b 1
