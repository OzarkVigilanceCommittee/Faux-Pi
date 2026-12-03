@echo off
rem Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
rem The 5V warning (tools\warn5v.py), shown before every step that connects to
rem the dryer. Step 2 passes --measure: the ST-Link's 3.3V pin is measured first.
rem Waits until the person types 3.3; Q stops the step. Exit 1 = stopped.
"%VPY%" -I "%~dp0warn5v.py" %*
exit /b %ERRORLEVEL%
