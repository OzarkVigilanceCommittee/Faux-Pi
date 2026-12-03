DEVELOPMENT FILES FOR THE ON-SCREEN CALIBRATION (not needed to flash)
=====================================================================
oscal_build.py      the patch source (Thumb-2 assembly + layout); python oscal_build.py
gen_kit_module.py   regenerates ..\tools\oscal.py (pre-assembled, used by the kit)
oscal_legacy.py     earlier on-screen patches, still recognized and stripped by step 3
ao_build.py         DEV: Always On timer as a stand-alone patch for the per-chamber build
gen_ao_module.py    regenerates ..\tools\aotimer.py from ao_build.py
test_alwayson.py    DEV: Always On tests, both builds, Celsius and Fahrenheit
test_concurrent.py  DEV: both chambers busy at once with different jobs
verify_asm.py       checks every branch in the assembled patch lands on its target
emu.py, periph.py   whole-firmware emulator: GD32F303 core + SysTick, GPIO, ADC buffer,
                    flash controller, AHT30 sensors (same I2C commands as the AHT20) and LCD driver on their bit-banged
                    I2C lines, touch keys
harness.py, plant.py, ntc.py   test board, heater/chamber thermal model, heater NTC
test_oscal.py       the emulation test suite (python test_oscal.py [test names])
mkimg.py            builds test images from a factory dump

Needs: pip install unicorn keystone-engine capstone
Run:   set DFK_FACTORY=..\backups\<board id>\MY_FACTORY_BACKUP.bin
       python test_oscal.py
No firmware images are included; the tests build everything from your own dump.
