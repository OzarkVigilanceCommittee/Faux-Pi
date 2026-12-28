<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="branding/lockups/faux-pi-horizontal-for-dark-backgrounds.svg">
    <img src="branding/lockups/faux-pi-horizontal-for-light-backgrounds.svg" alt="Faux Pi - Same Pi, Hotter Oven" width="560">
  </picture>
</p>

# Faux Pi

A free firmware kit that takes the **Creality Space Pi X4 Lite** filament dryer (model DB-06) from
75 °C to **90 °C**, with optional 95 and 100 °C levels.

<p align="center">
  <a href="https://github.com/OzarkVigilanceCommittee/Faux-Pi/releases/download/v8.15.1-beta/FauxPi-V8.15.1b.zip"><img src="docs/images/download-button.svg" alt="Download the kit" width="420"></a>
  <br>
  <b>FauxPi-V8.15.1b.zip</b> · public beta, 2026-12-27 · 16 MB · Windows, Linux and macOS
  <br>
  <a href="https://github.com/OzarkVigilanceCommittee/Faux-Pi/releases/tag/v8.15.1-beta">What's new in this version</a>
</p>

> [!CAUTION]
> **NEVER connect the ST-Link's 5V pin.** 5 V on the dryer's 3.3 V pin **destroys the dryer's chip**,
> instantly and for good. On most ST-Links the 3.3V and 5V pins sit side by side, and some clones put
> out too much on the 3.3V pin itself (a tester measured 4.7 V). **Measure your ST-Link's 3.3V pin with
> a multimeter before it touches the dryer: 3.0–3.6 V only.** The kit asks for the reading before it
> connects to the dryer and stops above 3.6 V.

**Unplug the dryer from the wall whenever the case is open or the ST-Link is attached.**

## Getting started

1. **Download** the zip with the button above, then unzip it to a folder on your computer. (Skip GitHub's green
   **Code** button: that's the project's source, not the kit.)
2. **Read** `START HERE.pdf` in that folder, then the [guide](GUIDE.md).
3. **Run** `Faux Pi.bat` on Windows and follow its menu, or press **G** for Guided (Linux and macOS:
   `bash fauxpi.sh`). Only move on when a step ends with **[OK]**.

**You need** an ST-Link V2 programmer, 4 female-to-female 0.1" jumper wires, a strip of 5 male header pins
(or male-to-female jumpers instead of both), **a multimeter** (any, with DC volts) and about an hour. A K-type thermocouple meter is optional, for calibration. First-timers and classrooms: see
[SCHOOL LAB EDITION](SCHOOL%20LAB%20EDITION/GUIDE.md).

## As mild or as wild as you like

Stay at 90 °C with the filament presets, or add calibration, 95 or 100 °C, annealing and computer logging. Pick any
mix, stop wherever you like, go further later, or restore the factory program. The [FAQ](FAQ.md) covers the
choices, why the kit exists, how it works, how it's tested and what keeps it safe.

## About Faux Pi

[![Kit tests](https://github.com/OzarkVigilanceCommittee/Faux-Pi/actions/workflows/kit-tests.yml/badge.svg)](https://github.com/OzarkVigilanceCommittee/Faux-Pi/actions/workflows/kit-tests.yml)

**Same Pi, Hotter Oven.** Faux Pi is made and tested by OzarkVigilanceCommittee. The factory firmware
stops at 75 °C; Faux Pi goes hotter and lets you calibrate each chamber.

> **Status: public beta (V8.15.1(b)).** Tested mostly on one dryer, the developer's. Yours may behave
> differently, so please [send a test report](https://github.com/OzarkVigilanceCommittee/Faux-Pi/issues/new/choose).

## How it's tested

120+ hours of long-term runs at 100 °C, a thermocouple at 13 settings in each chamber, and automated
kit tests on Windows, Linux and macOS on every change. New firmware runs in an emulator before it
goes on a dryer.

**[Test summary](docs/test-summary.md):** one page with what was tested, what failed and what isn't
proven yet.

**Three problems, start to finish:**

- [An edge case: fan off after a quick restart](docs/case-studies/fan-off-heater-on.md): stopping a
  chamber and restarting it within about 3 seconds can leave the fan off with the heater on. Seen on one
  dryer and handled in V8.14(b). **On the factory firmware or an older beta, wait 10 seconds before you
  restart a chamber.**
- [The 3.3V pin that put out 4.7 volts](docs/case-studies/st-link-4.7-volts.md): a tester's report
  that became a required safety check.
- [A test that passed and shouldn't have](docs/case-studies/power-swings.md): what the simulator and
  the pass rule both missed, and how it was fixed.

## Who does what

I set the goals and safety rules, run the hardware tests and calibration on my own dryer, and decide
what ships. New dryer firmware doesn't go to testers until it has passed on my own dryer.

## What you get

- **Pick your heat level when you flash:** Original Recipe 90 °C (default), Crispy 95 °C
  or Extra Crispy 100 °C.
- **40 °C warm hold** (factory minimum 45): print straight from the dryer and the warm,
  low-humidity chamber slows moisture pickup over long prints, at a gentler temperature.
  Pair it with the Always On timer to hold for as long as the print runs. The heater-fault
  check is retuned so low settings don't trip a false E2.
- **Per-chamber calibration:** each chamber gets its own sensor correction. The flash starts
  both chambers from values measured on the developer's dryer, then the kit asks how you'll
  calibrate yours: on the dryer itself, or with thermocouple readings entered in the kit.
- **On-screen calibration**, built into every flash: correct each chamber's reading with
  the dryer's own buttons, no re-flash; the corrections survive power cuts.
- **Fast, logged flashing:** one ST-Link connection per job at up to 1800 kHz, stepping down
  automatically if your wires can't keep up. Each connection's time and speed, and
  everything the tools print, are saved in your dryer's backup folder.
- **Always On drying timer:** press past 48 h (or below 0 h) and the timer shows a slowly
  blinking `--:On:--`; the chamber dries until you stop it. 90 °C and below,
  each chamber on its own. Nothing extra is written to the dryer's memory.
- **Updated filament presets** (ABS, PETG, PA-CF, TPU) from manufacturers' drying data.
- **Steady heater power:** the kit's own heater control holds the chamber without switching the heater
  on and off. It aims for at most 130 °C at the heater and turns the heat off at 135 °C. The highest real
  reading was 131.5 °C.
- **Safety stops:** a chamber stops by itself, and says why, if its fan is off, if the heater runs hard while
  the air cools, or if the heater sensor doesn't follow the heater (tested in an emulator only so far).
- **Heater limits for your own dryer:** some dryers' heaters switch themselves off at high heat. The dryer
  notices that and stays under it, and a heater test on its screen finds the limit in about an hour per chamber.
- **Annealing Mode** for printed parts: ramp, soak and slow cooldown from a menu on the dryer (one
  45 °C run on a real dryer so far).
- **Safety first:** the kit saves your dryer's own factory firmware before changing
  anything (the kit's undo step restores it), checks the factory version by checksum, verifies every
  write and keeps the factory protections (heater stop at 140 °C, sensor and lid checks).

## Protect your spools and filament

The kit lets the dryer run hotter than Creality designed for, and nothing stops you
picking a setting that's too hot for your filament or spool.

- **Use the filament maker's drying temperature** (label or TDS), not the dryer's
  maximum. Too hot can soften, fuse or discolor filament.
- **Plastic spools can soften or warp** at the hotter settings. Many clear spools are
  polystyrene, which softens around 90–100 °C. For hot or long runs use cardboard or
  high-temperature spools. Softening gets worse with time, so 12–48 h runs need more margin.
- **The air coming off the heater is hotter than the setting.** On the developer's dryer
  a probe in that airflow read about 102 °C at a 90 °C setting.
- **Check the spool and filament after the first hour** of a new hot run.

## Tested so far (the developer's dryer unless noted)

| Feature | Result |
| --- | --- |
| 90 °C, 95 °C and 100 °C | Passed; 100 °C on both chambers at once; 120+ hours of long-term runs at 100 °C so far |
| 40 °C minimum, no false E2 | Passed |
| Per-chamber calibration | Passed: within 1.5 °C from 40 to 100 °C on both chambers |
| Heater control (new) | Passed: about 3 hours at 45, 60, 75 and 100 °C, empty chambers, no unnecessary power cuts |
| Edge case: fan after a quick restart | Passed 29 of 29: 9 by hand, 20 by laptop |
| Safety stops | Emulator only |
| Annealing Mode | One 45 °C run, on an earlier dev build |
| J26 log, commands and updates | Passed on one dryer: many logged runs, five updates (one after a hot run), one undo, and recovery from a pulled adapter and a power cut while an update was arriving. Power cut while the program is being replaced: emulator only |
| Always On timer | Passed: both ends of the timer, power cut, two jobs at once |
| Filament presets | Passed |
| Backup, flash, verify, restore, test report | Passed (Windows) |
| On-screen calibration | Passed: calibration on screen, points kept through a power cut |
| Linux and macOS script | macOS: a tester flashed V8.8(b) on a real dryer (2026-12-09); at 100 °C the left chamber's display swung between 92 and 98 °C ([test summary](docs/test-summary.md)). Linux: checked without a dryer only |

Full details: [KNOWN ISSUES.pdf](KNOWN%20ISSUES.pdf) and
[WHAT THIS KIT CHANGES.pdf](docs/WHAT%20THIS%20KIT%20CHANGES.pdf).

## More on testing

- **Measured, not assumed.** Calibration comes from a K-type thermocouple at the spool,
  read at 13 settings from 40 to 100 °C on each chamber, then fitted per chamber (within
  1.5 °C across the range). The developer's dryer has 120+ hours of long-term runs at 100 °C.
- **Whole-firmware emulation.** Each firmware change runs in an ARM emulator with modeled
  sensors, heaters, display, keys and flash memory before it goes near a dryer. See
  [dev/EMULATION RESULTS.txt](dev/EMULATION%20RESULTS.txt). These tests need Creality's
  firmware, so they run privately.
- **Automated kit tests on every change.** GitHub runs the kit on fresh Windows, Linux and
  macOS machines (the badge above): a real setup, then every step against a simulated ST-Link
  and chip (`dev/ci/`). The tests cover a missing ST-Link, a chip that doesn't answer, made-up
  firmware that step 3 must refuse and step 4 must not flash, a test report free of personal
  paths, the menu's status, retry and Guided mode, and on Windows the network-drive stop.
- **Fail-safe by design.** The kit backs up the factory firmware before anything else,
  refuses firmware it doesn't recognize, and reads back every byte after each flash.
- **Field reports feed the process.** A tester's clone ST-Link put out 4.7 V on its 3.3V
  pin. V8.8(b) answered with a required multimeter reading in step 2 that stops above
  3.6 V, and a NO 5V screen before every step that connects to the dryer.

## Reporting results

Tested Faux Pi on your dryer? Run step 6, then open
[New issue › Test report](https://github.com/OzarkVigilanceCommittee/Faux-Pi/issues/new/choose)
and drag in `TEST REPORT.txt` plus any photos or clips. Something went wrong? Use
**New issue › Problem**. Never attach anything from your `backups` folder: that is your
dryer's own firmware.

## What's in this repo

| Path | What it is |
| --- | --- |
| `Faux Pi.bat`, `tools/steps/`, `fauxpi.sh` | The menu and its steps, for Windows, and for Linux and macOS |
| `tools/` | The patch builders, checks and helpers the steps call |
| [`GUIDE.md`](GUIDE.md), [`CALIBRATION - DMM and K-type method.md`](CALIBRATION%20-%20DMM%20and%20K-type%20method.md) | The illustrated guide and the thermocouple calibration method, to read here; the PDFs next to them are the kit's copies |
| [`FAQ.md`](FAQ.md) | Why, how, testing, safety, and how far to go or turn back; the PDF next to it is the kit's copy |
| `docs/` | [Tester cover note](docs/TESTER%20COVER%20NOTE.md), test summary, case studies, version history, release notes, credits and technical details |
| `dev/` | Patch sources and the emulator test suite (needs your own factory dump; none is included) |
| `branding/` | Logo pack: SVG and PNG, text converted to shapes |
| `photos/` | Wiring and label photos used by the guides |
| `third_party/zadig/` | Zadig USB driver tool with its license and source |
| `SHA256SUMS.txt` | Checksums of every kit file |

The kit contains **no Creality firmware**. It reads your dryer's firmware, patches a short
documented list of locations, and writes it back.

## License

Code: [MIT](LICENSE.txt). Documents, photos and logo artwork:
[CC BY 4.0](LICENSE-DOCS.txt). Third-party parts keep their own licenses
([THIRD-PARTY NOTICES.txt](THIRD-PARTY%20NOTICES.txt)). Please credit reuse as
"Faux Pi by OzarkVigilanceCommittee"; the name itself is covered in
[NOTICE.txt](NOTICE.txt).

Opening the dryer and changing its firmware voids its warranty; you use this kit at your
own risk. Faux Pi is not affiliated with or endorsed by Creality.
