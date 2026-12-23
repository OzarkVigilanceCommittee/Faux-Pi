@echo off
rem Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
rem Makes sure the ST-Link is visible before anything talks to the dryer.
rem Without this, pyOCD just sits there "waiting for a probe" forever.
echo  Looking for the ST-Link...
"%VPY%" -I "%ROOT%tools\pyocd_run.py" list > "%TEMP%\probes.txt" 2>&1
type "%TEMP%\probes.txt"
findstr /i /c:"No available debug probes" "%TEMP%\probes.txt" >nul
if errorlevel 1 (
  echo %OKC% [OK] ST-Link found.%ENDC%
  echo.
  exit /b 0
)
call "%~dp0probe_help.bat"
exit /b 1
