@echo off
rem Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
rem Put this kit's build on the dryer over the J26 cable, no ST-Link. The dryer needs
rem the J26 updater first: any step 4 of a kit that has this file puts it on.
setlocal
set "FAUXPI_VIA=J26"
call "%~dp0flash.bat"
exit /b %ERRORLEVEL%
