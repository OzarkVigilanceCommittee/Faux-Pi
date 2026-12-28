# Changelog

The full, step-by-step history is in [VERSION.txt](VERSION.txt). Highlights:

## Beta series

- **V8.15.1(b), 2026-12-27 (current, public beta):** safety fixes in the computer tools; the dryer's program is the same
  as in V8.15(b). Other websites can't use the remote panel. Commands left in a file need `/allow` in the log window. Step 7
  can be run again without adding the correction twice, and step 4 says so before it replaces your own starting values.
  Step 5 refuses a damaged factory backup. A dryer's label stays out of the logs. Step 1 still finds the chip's files
  when one of the websites it needs doesn't answer. New FAQ, on GitHub and as a PDF.
- **V8.15(b), 2026-12-24 (public beta):** a dryer whose heater switches itself off at high heat notices
  it and stays under that temperature. A heater test on the dryer's screen finds that limit in about an
  hour per chamber. E1 to E5 stop only their own chamber. The J26 tools also run on macOS and Linux, and a new one
  measures how much power each heater can take. Built from V8.15.dev, tested on the developer's dryer.
  Docs: the guide, the calibration guide, the School Lab guides and the tester cover note are markdown pages on
  GitHub and PDFs in the kit; the HTML files are gone, and with them the calibration page's built-in
  calculator (step 7 does the same math). The calibration worksheet lists the settings the method asks for.
- **V8.14(b), 2026-12-23 (public beta):** fixes an edge case that could
  leave a chamber's heater on with its fan off after a quick stop and restart. New heater control
  without power swings (about 3 hours of real runs, empty chambers). Safety stops for a fan that is
  off, heat without airflow and a heater sensor that doesn't follow (emulator only). Annealing
  Mode in a new on-screen menu. Celsius only. A setting saved above the heat level comes down to it. The board's J26 serial port
  sends a log and accepts commands; new Windows tools log runs and update the dryer without the ST-Link (J26 GUIDE.pdf). Step 3 makes a report for
  factory firmware it doesn't know. Built from V8.14.dev. 27 tests.
  Docs: test summary and three case studies in `docs/`; README opens with how the kit is tested and who
  does what; the documents people read are PDFs; safety lines no longer say the dryer "can't be
  bricked"; LICENSE.txt is the plain MIT text; `dev/ci/docs_lint.py` checks the writing rules on every push.
- **V8.8(b), 2026-12-03 (public beta):** safety gate for the 5V pin and the ST-Link's
  3.3V pin. Step 2 asks for a multimeter reading of the ST-Link's 3.3V pin and stops above 3.6 V
  (a tester's clone read 4.7 V). Steps 2–5 open with a red NO 5V screen and wait for "3.3". Red NO 5V
  callouts in the guides, START HERE and the cover note. Multimeter now required. 23 tests.
- **V8.7(b), 2026-12-03:** built from V8.7.4.dev. Step 4 flashes the
  per-chamber build with on-screen calibration built in (no calibration-type menu), starting from
  the developer's 13-point values, then asks how you'll calibrate; on-screen points are kept only
  while their starting values are unchanged. Faster flashing (one connection per job, 1800 kHz with
  step-down). Logs save themselves (flash_log.txt per connection, session_log.txt). 22 tests.
- **V8.5.4(b), 2026-12-02:** wording only: the run time reads "120+ hours
  of long-term runs at 100 °C". Nothing changes on the dryer.
- **V8.5.3(b), 2026-12-01:** wording only: docs give the developer's
  dryer's total run time, 120+ hours of high-temp use. Nothing changes on the dryer.
- **V8.5.2(b), 2026-11-30:** code tidy-up (shared color codes, named
  constants, no SyntaxWarning on Python 3.12+). Nothing changes on the dryer.
- **V8.5.1(b), 2026-11-30:** automated tests on Windows, Linux and
  macOS on every push (real setup, simulated ST-Link, menu, retry, Guided, network drive); setup
  rebuilds a half-made environment (no pip); macOS
  fixes in `fauxpi.sh` (bash 3.2, BSD sed, no udev rule); wiring lists in board-header order, starting at VCC. Firmware unchanged.
- **V8.5(b), 2026-11-30 (public beta):** one `Faux Pi.bat` menu replaces the seven
  numbered scripts (status line, Guided mode, R = retry a step that didn't finish); step scripts moved to `tools/steps/`; Linux menu
  gets the same status and Guided option. Includes V8.4.2's network-drive check and "your
  computer" wording. Firmware unchanged.
- **V8.4.2(b), 2026-11-30 (built, not released):** Windows steps stop with a clear
  message when the kit is on a network drive (setup used to fail with `WinError 2` /
  `No module named pip`); docs say to unzip to the PC. Firmware unchanged.
- **V8.4.1(b), 2026-11-29 (public beta):** hides a harmless pyOCD SVD
  `ParseError` traceback when connecting (first Linux tester report); better advice when
  the chip doesn't answer (GND, 3.3 V check, USB port, wires). Firmware unchanged.
- **V8.4(b), 2026-11-27 (public beta from 2026-11-29):** fixed the Always On display, which
  blinked the gear and UP icons along with `--:On:--`. Docs refreshed with real-dryer
  results; Crispy and Extra Crispy no longer marked experimental; Extra Crispy logo pack; 100 °C held
  8 hours on both chambers on the developer's dryer. Public beta docs (2026-11-29): spool
  and filament warning, heater description corrected, release notes.
- **V8.3(b), 2026-11-26:** Always On drying timer in both calibration options, with
  Fahrenheit support; step 3 recognizes it. Alpha series closed.
- **V8.2(b), 2026-11-25:** heat levels named Original Recipe 90 / Crispy 95 /
  Extra Crispy 100 °C (105 °C dropped); the single calibration offset removed;
  model number corrected to DB-06; calibration math added to the School Lab guide.
- **V8.1(b), 2026-11-25:** step 4 asks for the maximum temperature; sensors confirmed
  as AHT30; Windows line endings restored.
- **V8.0(b) to V8.0.8(b), 2026-11-23 to 24:** first beta with on-screen calibration;
  renamed Faux Pi ("Same Pi, Hotter Oven") in V8.0.8(b).

## Alpha series (closed)

- **7 to 7.5.8 alpha, 2026-11-20 to 26:** a separate project inspired by the original
  90 °C mod, with its own flasher, checksum recognition, backup and restore per board,
  filament presets (7.2), Linux script (7.3) and default per-chamber calibration (7.4).
  The alpha series closed at 7.5.8 on 2026-11-26; everything it did continues in the
  beta.
