@echo off
rem Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
rem "Press any key" unless the kit is running unattended. Only the automated
rem tests on GitHub set FAUXPI_UNATTENDED=1; for everyone else this is a pause.
if not defined FAUXPI_UNATTENDED pause
