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
echo   Before you press a key, check:
echo     [ ] Dryer power cord is UNPLUGGED from the wall
echo     [ ] ST-Link is plugged into your computer
echo     [ ] 4 wires:  3.3V-VCC (square hole)   SWDIO-DIO   SWCLK-CLK   GND-GND
echo     [ ] Nothing on RST, nothing on 5V
echo.
call "%~dp0..\pause.bat"
call "%~dp0..\common.bat" || goto :fail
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
echo   [OK] CONNECTED. Your computer can talk to the dryer's chip.
echo   Next: choose 3 (Back up + check) in the menu
echo  =====================================================================
echo.
call "%~dp0..\pause.bat"
exit /b 0

:nochip
echo.
echo  =====================================================================
echo   [X] The ST-Link works, but it can't reach the dryer's chip.
echo   Usually a wire problem. Check:
echo     - Each pin is actually touching metal inside its hole (wiggle/press)
echo     - SWDIO and SWCLK aren't swapped
echo     - The 3.3V wire goes to the SQUARE hole (VCC), and GND is connected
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
