# Changelog

The full, step-by-step history is in [VERSION.txt](VERSION.txt). Highlights:

## Beta series

- **Unreleased (docs only):** review fixes. Safety lines no longer say the dryer "can't be bricked":
  a failed flash can be run again and step 5 restores, but 5 V on the 3.3 V pin destroys the chip.
  README download name, School Lab step 4 menu, calibration page step 4 prompt, tester cover note
  (date, heat-level warnings, last hardware run), on-screen calibration and filament preset notes.
  Nothing changes on the dryer.
- **Unreleased (docs only, guide polish):** both guides no longer name a step before the steps
  are introduced; School Lab guide gains the spool facts (polystyrene, 102 °C airflow) and macOS;
  info box headers in Title Case; every [OK]/[X] colored; spool photo cropped. README gains
  "How it's tested". Nothing changes on the dryer.
- **Unreleased (docs only, repo review):** LICENSE.txt is the plain MIT text (GitHub now
  shows MIT); what each license covers moved to NOTICE.txt. README names no step before the
  steps are listed and gets a one-line testing summary near the top. The first macOS flash on
  a tester's dryer (2026-12-09) is in README, START HERE, KNOWN ISSUES and the cover note.
  EMULATION RESULTS says what changed since its last full run. Nothing changes on the dryer.
- **Unreleased (repo):** Kit checks now runs `dev/ci/docs_lint.py`, which checks the writing
  rules on every push (NO 5V first, claim wording, step order, box headers, on-screen colors,
  US spelling, privacy). Cover note colors its [OK],
  [X] and STOP. Nothing changes on the dryer.
- **V8.8(b), 2026-12-03 (current, public beta):** safety gate for the 5V pin and the ST-Link's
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
  macOS on every push (real setup, fake ST-Link, menu, retry, Guided, network drive); setup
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
