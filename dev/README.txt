DEVELOPMENT FILES (not needed to flash)
=======================================
docs-src\           the text of the PDF documents; make_doc_pdfs.py builds the PDFs from it
oscal_build.py      the patch source (Thumb-2 assembly + layout); python oscal_build.py
gen_kit_module.py   regenerates ..\tools\oscal.py (pre-assembled, used by the kit)
oscal_legacy.py     earlier on-screen patches, still recognized and stripped by step 3
anneal_build.py     Faux Pi menu (UP + DOWN: CAL / AnnEAL) and Annealing Mode, part of the
                    on-screen build (code at 0x08007880, presets at 0x08008280); also holds the
                    Always On time-adjust routine, moved out of the full on-screen code area
test_smoothhold.py  smoother heat hold tests (python test_smoothhold.py [test names]; t_heat is slow)
..\firmware\cc2\   Convection Cooking 3 source (C; the folder kept its name). cc2_core.h = the
                    control and the heat curve (same file for the dryer and the PC), cc2_fw.c = dryer
                    side, cc2_host.c = PC test reference, fit\ = how the curve and plant.FittedChamber
                    were fitted to the logs (needs numpy, scipy, gcc)
cc2_build.py        builds ..\firmware\cc2\ for the dryer (needs arm-none-eabi-gcc) and the PC reference (gcc)
gen_steadyheat_module.py  regenerates ..\tools\steadyheat.py: Convection Cooking 3 plus the earlier
                    versions' bytes, so step 3 / step 4 recognize and replace it
test_cc2.py         Convection Cooking 3 in the whole firmware (t_heat_60/100 compare stock, V8.13.dev
                    and this with plant.FittedChamber in real dryer time: slow, 30-50 min each)
test_cc3_sim.py     the same control source on the PC: every setting, odd dryers, rooms, lids, limit
                    test, broken sensors, in seconds. Fails on any needless cut to 0 % or power swing
steadyheat_build.py the first Convection Cooking (V8.11.dev) source, kept so the kit can recognize it
test_anneal.py      menu and Annealing Mode tests (python test_anneal.py [test names])
ao_build.py         Always On timer as a stand-alone patch for the per-chamber build
gen_ao_module.py    regenerates ..\tools\aotimer.py from ao_build.py
test_alwayson.py    Always On tests, both builds, Celsius and Fahrenheit
test_concurrent.py  both chambers busy at once with different jobs
verify_asm.py       checks every branch in the assembled patch lands on its target
emu.py, periph.py   whole-firmware emulator: GD32F303 core + SysTick, GPIO, ADC buffer,
                    flash controller, AHT30 sensors (same I2C commands as the AHT20) and LCD driver on their bit-banged
                    I2C lines, touch keys
harness.py, plant.py, ntc.py   test board, heater/chamber thermal model, heater NTC
test_oscal.py       the emulation test suite (python test_oscal.py [test names])
mkimg.py            builds test images from a factory dump
uartstat_build.py   J26 status line source; gen_uartstat_module.py writes tools\uartstat.py
test_uartstat.py    status line tests (python test_uartstat.py [test names])
j26cmd_build.py     J26 commands source; gen_j26cmd_module.py writes tools\j26cmd.py
..\firmware\guard\ safety stops source (C); guard.h is shared with cc2\ (heater limit test)
guard_build.py      builds ..\firmware\guard\ (needs arm-none-eabi-gcc) and says what each stop does;
                    gen_guard_module.py writes ..\tools\safetystops.py
test_stops.py       safety stops and heater limit test, whole firmware (python test_stops.py [test names])
test_stops_sim.py   the same C source on the PC against plant.RealChamber: hours of dryer time in
                    seconds, for false stops, odd dryers, lids, stuck sensors (Linux, gcc)
test_heat.py        heater watch and heater test (..\firmware\guard\heat_fw.c), whole firmware
test_heat_sim.py    the same C source on the PC, full length, on hundreds of odd dryers (Linux, gcc)
test_faults.py      one-chamber fault stop, whole firmware
with_stops.py       runs an older test script with the safety stops in its images (python with_stops.py test_anneal.py)
with_updater.py     runs a test script on the build with the J26 updater, powered on through it (python with_updater.py test_edge.py)
test_edge.py        dangerous edge cases (heater on with fan off, no target, or a fault = fail)
test_updater.py     J26 updates end to end in the emulator (Linux); ..\firmware\updater\test_cuts.c cuts the power at every write
ci\test_j26_bat.py, ci\test_j26_loop.py   the J26 update files and log window against a simulated dryer (not run by GitHub)
test_j26cmd.py      J26 command tests (j26emu.py adds J26 receive/transmit to the emulator)
j26cmd_v1_build.py  J26 commands as flashed in V8.11.dev / V8.12.dev (set 1), kept so the kit recognizes them
old\cc2-V8.12.dev\   Convection Cooking 2 as flashed in V8.12.dev (built code as hex text), recognized by step 3
old\V8.13.dev\       Convection Cooking 2 and J26 command code of V8.13.dev, recognized by step 3
(Free flash: 0x08009000-0x080097FF kept for the status line, 0x0800E000-0x0801EFFF unused. The safety
stops are at 0x0800A000-0x0800AFFF.)
ci\test_j26_posix.py  the J26 log window on macOS and Linux (fauxpi.sh log, map, graphs, ports) against a
                    simulated adapter; needs no firmware file, dryer or setup, about a minute
test_partial.py     step 3 and a chip left part-written by a stopped flash (python test_partial.py)

Needs: pip install -r requirements-dev.txt  (in the kit folder; Python 3.12 or 3.13)
Run:   set DFK_FACTORY=..\backups\<board id>\MY_FACTORY_BACKUP.bin
       python test_oscal.py
No firmware images are included; the tests build everything from your own dump.
