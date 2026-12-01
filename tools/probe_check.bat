@echo off
rem Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
rem Makes sure the ST-Link is visible before anything talks to the dryer.
rem Without this, pyOCD just sits there "waiting for a probe" forever.
echo  Looking for the ST-Link...
"%VPY%" -I "%ROOT%tools\pyocd_run.py" list > "%TEMP%\probes.txt" 2>&1
type "%TEMP%\probes.txt"
findstr /i /c:"No available debug probes" "%TEMP%\probes.txt" >nul
if errorlevel 1 (
  echo  [OK] ST-Link found.
  echo.
  exit /b 0
)
echo.
echo  [X] Your computer can't see the ST-Link.
echo      1. Make sure it's plugged firmly into a USB port (try another port).
echo      2. If it still isn't found, it needs the WinUSB driver:
echo         in the kit folder open third_party\zadig and double-click
echo         "zadig-2.9.exe", then follow the "USB driver" part of the guide
echo         (Options - List All Devices, STM32 STLink, WinUSB). Then try again.
echo.
exit /b 1
