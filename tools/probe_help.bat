@echo off
rem Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
rem What to do when the computer can't see the ST-Link (shared by steps 2-5).
echo.
echo %BADC% [X] Your computer can't see the ST-Link.%ENDC%
echo      While you check it: VCC goes to the ST-Link's 3.3V pin.
echo      !!! NOTHING on 5V - 5 V DESTROYS the dryer's chip.
echo      1. Make sure it's plugged firmly into a USB port (try another port).
echo      2. If it still isn't found, it needs the WinUSB driver:
echo         in the kit folder open third_party\zadig and double-click
echo         "zadig-2.9.exe", then follow the "USB driver" part of the guide
echo         (Options - List All Devices, STM32 STLink, WinUSB). Then try again.
echo.
exit /b 1
