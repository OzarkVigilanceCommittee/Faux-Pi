@echo off
rem Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
rem Step 2 of the kit. Run it from the menu: double-click "Faux Pi.bat".
setlocal
title Faux Pi - Step 2: Test connection
cd /d "%~dp0..\.."
echo.
echo  =====================================================================
echo   Faux Pi by OzarkVigilanceCommittee
echo   STEP 2 - TEST THE CONNECTION   (only looks, changes nothing)
echo  =====================================================================
echo.
call "%~dp0..\common.bat" || goto :fail
echo   Plug the ST-Link into your computer. Don't wire it to the dryer yet:
echo   first you'll measure its 3.3V pin.
call "%~dp0..\warn5v.bat" --measure || goto :stopped
call "%~dp0..\probe_check.bat" || goto :fail

rem One connection: chip status + its ID. Starts at the fastest SWD clock and
rem steps down (1800, 950, 480, 200 kHz) until the wires keep up.
"%VPY%" -I "%FLASHER%" check "%TEMP%\board_id.bin"
set "RC=%ERRORLEVEL%"
if "%RC%"=="4" (
  call "%~dp0..\probe_help.bat"
  goto :fail
)
if not "%RC%"=="0" goto :nochip
"%VPY%" -I "%ROOT%tools\board.py" show "%TEMP%\board_id.bin" "%BACKUPS%"
echo.
echo  =====================================================================
echo %OKC%  [OK] CONNECTED. Your computer can talk to the dryer's chip.%ENDC%
echo   Next: choose 3 (Back up + check) in the menu
echo  =====================================================================
echo.
call "%~dp0..\pause.bat"
exit /b 0

:nochip
echo.
echo  =====================================================================
echo %BADC%  [X] The ST-Link works, but it can't reach the dryer's chip.%ENDC%
echo   Usually a wire problem. Check:
echo     - Each pin is actually touching metal inside its hole (wiggle/press)
echo     - SWDIO and SWCLK aren't swapped
echo     - The 3.3V wire goes to the SQUARE hole (VCC), and GND is connected
echo     - !!! NOTHING on the ST-Link's 5V pin: 5 V DESTROYS the dryer's chip.
echo       On most ST-Links 3.3V and 5V sit side by side - check the label.
echo     - With a multimeter: about 3.3 V between VCC and GND on the board
echo       while the ST-Link is plugged in (0 V = the board has no power)
echo     - Try a USB port on your computer itself (not a hub) or other jumper wires
echo   Then run this again. Still failing? Send a screenshot to whoever gave you this kit.
echo  =====================================================================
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
