# Faux Pi V8.5.4(b): public beta

**Same Pi, Hotter Oven.** A free firmware kit for the Creality Space Pi X4 Lite filament
dryer (model DB-06). Download **FauxPi-V8.5.4b.zip** below, unzip it to a folder on your PC, then
double-click **Faux Pi.bat** (Linux and macOS: `bash fauxpi.sh`). START HERE.txt and GUIDE.html explain each step.

## New in V8.5.4(b)

- **Wording only.** The docs now give the developer's dryer's run time as 120+ hours of long-term
  runs at 100 °C. Nothing changes on the dryer or in the steps.

## New in V8.5.2(b)

- **Code tidy-up.** Nothing changes on the dryer or in the steps. The Python tools share one colour
  file, so step 3's backup check shows its colours on every Windows console, and `setmax.py` no
  longer prints a `SyntaxWarning` line the first time it runs on Python 3.12 or newer.

## New in V8.5.1(b)

- **Automated tests on every change**, on Windows, Linux and macOS (thanks to SK360 for the
  idea): real setup, then every step with a fake ST-Link and chip, including the menu's retry and
  Guided mode and the network-drive stop. Real flashing still needs a dryer.
- **Setup repairs a half-made environment.** If a first setup stopped partway (for example Ubuntu
  without `python3.12-venv`), trying again used to fail with `No module named pip`. Setup now checks
  and rebuilds the environment, and on Linux names the exact package to install.
- **macOS fixes:** setup no longer crashes at the USB-rule question on the Mac's older bash, the
  USB rule is now Linux-only, and the menu shows the right kit version. macOS passes the automated
  tests, but no Mac has flashed a dryer yet: reports very welcome.
- **Wiring lists follow the board.** The wiring table in GUIDE.html and START HERE now lists the
  pins in the same order as the dryer's header, starting at the square VCC pad (VCC, DIO, CLK, GND,
  RST), with 5V last.
  Same wires as before.

## New in V8.5(b)

- **One script to double-click: `Faux Pi.bat`.** It replaces the seven numbered scripts with a
  menu of the same steps 1–7, shows where you are (setup done, your dryer's backup check, the
  last flash and whether it failed), and adds **G = Guided**: steps 1–4 in order, stopping at the
  first [X]. If a step ends with [X], fix what it says and press **R** to try it again, right
  there (or **M** for the menu). Every safety check is unchanged. Linux (`bash fauxpi.sh`) gets the same status and
  Guided option.
- **Clear stop on network drives (Windows).** If the kit folder is on a network drive or NAS share
  (a mapped drive like `Z:` or a `\\server\share` path), the kit stops right away and says to copy
  the folder to your PC. Before, setup failed with `WinError 2` and `No module named pip`.
- Messages say "your computer" instead of "the laptop".

## Also since V8.4(b)

- The long, harmless `ParseError ... load-svd` tracebacks when connecting are hidden.
- Better help when the dryer's chip doesn't answer (`Get IDCODE error`): check GND,
  measure about 3.3 V between VCC and GND, try a USB port on the computer and other wires.
- Firmware, heat levels and steps are unchanged from V8.4(b).

## What's in it

- **Heat levels:** Original Recipe 90 °C (default), Crispy 95 °C, Extra Crispy 100 °C
  (factory maximum: 75 °C).
- **40 °C warm hold** (factory minimum 45 °C) for printing straight from the dryer.
- **Per-chamber calibration** (step 4, option 1) or **on-screen calibration** with the
  dryer's own buttons (option 2).
- **Always On drying timer:** press past 48 h and the chamber dries until you stop it.
- **Updated filament presets** (ABS, PETG, PA-CF, TPU) from manufacturers' drying data.
- **Backup first, one-step restore:** step 3 saves your dryer's own firmware; step 5
  puts it back.

## ⚠️ Protect your spools and filament

The kit lets the dryer run hotter than Creality designed for, and **nothing stops you
picking a setting that's too hot for your filament or spool.** Incorrect settings can
warp or deform plastic spools and soften, fuse or discolor filament.

- Use the **filament maker's drying temperature** (label or TDS), not the dryer's maximum.
  The presets are starting points.
- **Plastic spools can soften or warp** at the hotter settings. Many clear spools are
  polystyrene, which softens around 90–100 °C. Use cardboard or high-temperature spools
  for hot or long runs; softening gets worse with time at temperature.
- **The air coming off the heater is hotter than the setting.** On the developer's dryer
  a probe in that airflow read about 102 °C at a 90 °C setting.
- On the first hot run with a new spool, **check the spool and filament after an hour.**

## Tested so far: one dryer (the developer's)

- 100 °C on each chamber alone and on both at once (27 min from cold), with no error codes
  and no case damage.
- 120+ hours of long-term runs at 100 °C on that dryer so far.
- Per-chamber calibration within 1.5 °C from 40 to 100 °C on both chambers.
- On-screen calibration, kept through a power cut.
- Always On at both ends of the timer, in °C and °F, after a power cut, and with the other
  chamber on a timed job.
- Steps 1–7 on Windows. The Linux script is checked without a dryer only.

Other dryers haven't been tried yet. Above 90 °C, use a thermocouple and stay nearby for
the first runs. Full list: **KNOWN ISSUES.txt** in the kit.

## Safety

- **Unplug the dryer from the wall** whenever the case is open or the ST-Link is attached.
  **Never connect the ST-Link's 5V pin.**
- Opening the dryer and changing its firmware voids its warranty. You use this kit at your
  own risk.
- The kit contains **no Creality firmware**. Faux Pi is not affiliated with or endorsed by
  Creality.

## Send feedback

Run step 6, then open
[New issue › Test report](https://github.com/OzarkVigilanceCommittee/Faux-Pi/issues/new/choose)
and drag in `TEST REPORT.txt`. Something went wrong? **New issue › Problem.** Never attach
anything from your `backups` folder: that is your dryer's own firmware.

Faux Pi by OzarkVigilanceCommittee. Code: MIT. Documents and photos: CC BY 4.0.
