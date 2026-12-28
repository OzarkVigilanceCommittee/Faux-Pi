# Faux Pi V8.15.1(b): public beta

## [⬇ Download the kit: FauxPi-V8.15.1b.zip](https://github.com/OzarkVigilanceCommittee/Faux-Pi/releases/download/v8.15.1-beta/FauxPi-V8.15.1b.zip)

> [!CAUTION]
> **NEVER connect the ST-Link's 5V pin.** 5 V on the dryer's 3.3 V pin **destroys the dryer's chip**,
> instantly and for good. On most ST-Links the 3.3V and 5V pins sit side by side, and some clones put
> out too much on the 3.3V pin itself (a tester measured 4.7 V). **Measure your ST-Link's 3.3V pin with
> a multimeter before it touches the dryer: 3.0–3.6 V only.** Step 2 asks for the reading and stops above 3.6 V.

**Same Pi, Hotter Oven.** A free firmware kit for the Creality Space Pi X4 Lite filament
dryer (model DB-06). Download **FauxPi-V8.15.1b.zip** with the link above (not "Source code"), unzip it to a folder on your PC, then
double-click **Faux Pi.bat** (Linux and macOS: `bash fauxpi.sh`). START HERE.pdf and GUIDE.pdf explain each step.

## New in V8.15.1(b): safety fixes in the computer tools

**If you use the J26 log on V8.14(b) or V8.15(b), please switch to this kit.** The dryer's program is the same as in
V8.15(b), so you don't have to flash again. Unzip the new kit, copy your `backups` folder and
`tools\per_chamber_calibration.txt` into it, and run step 1.

- **Remote panel.** While the J26 log window was open, a page from another website could press the dryer's buttons. Now
  only the panel's own page can. Current versions of Chrome already ask before a website may do that.
- **Command file.** Other programs can leave commands for the dryer in `send-to-dryer.txt`. Now they can only stop a
  chamber or ask questions until you type `/allow heat` or `/allow all` in the log window.
- **Heater limit map.** Closing its window now stops the chamber.
- **Calibration helper (step 7).** Running it twice, or fixing a typo and running it again, no longer adds the correction
  twice.
- **Your own starting values.** Step 4 tells you before it replaces them with the kit's, for example on a new computer.
- **Restore (step 5).** It checks your factory backup again and refuses a damaged one.
- **Logs.** The label you give a dryer stays out of `session_log.txt`.
- **Setup (step 1).** When a website it needs doesn't answer, it gets the files for the dryer's chip another way.
- **FAQ.pdf** is new.

Tested with simulated dryers only.

## New in V8.15(b): your dryer finds its own heater limits

- **Heater cutouts are noticed.** On some dryers a heater switches itself off for about a minute at high heat, with no
  error code, and the chamber heats unevenly. The dryer now notices that, lowers its own limit for that heater and
  remembers it. If your heaters never do that, nothing changes.
- **Heater test.** It finds that limit in one go, about an hour per chamber, with the chamber empty: hold UP and DOWN for
  2 seconds, press DOWN to **tESt**, then SET twice. **HEATER TEST.pdf** explains the results.
- **A fault stops only its own chamber.** With E1 to E5 the other chamber keeps running. Before, both stopped. The screen
  says which side it is: **L E1** or **r E1**.
- **J26 tools on macOS and Linux.** Logging, commands and updates without the ST-Link now work from a terminal there
  too. They passed automated tests with a simulated adapter; nobody has used them with a real one yet, so reports help.
- **Heater limit map.** An optional J26 tool that measures how much power each heater can take.
- The heater watch and heater test come from findings by [SK360](https://github.com/SK360) in [X4L: Dry Harder](https://github.com/SK360/x4l-dry-harder).

**Tested on one dryer, the developer's, with empty chambers:** both heaters passed the heater test at 100 °C. Its left heater
cut out twice, both times near 130 °C after a tool forced full power for about 15 minutes. The dryer noticed each one within about 10 seconds. A dryer that cuts out
again and again has only been tried in simulation. The highest heater reading so far is 131.5 °C.

To update from V8.14(b): use **Update over the J26 cable.bat**, or run steps 3 and 4 again. From an older version, run steps 3 and
4. Calibration points saved on the dryer are kept if the starting values haven't changed.

<details>
<summary><b>What changed in older versions</b></summary>

## New in V8.14(b): a fan edge case fixed, and steadier heat

- **Update if you're on an older beta.** An edge case: if you stop a chamber and restart it within about 3
  seconds, its heater can run with its fan off. It applies to factory firmware V0.1.2 and every Faux Pi
  beta before this one. This version fixes it. Until you update, wait 10 seconds before you restart a chamber.
- **New heater control.** It holds the temperature without switching the heater on and off. It
  aims for at most 130 °C at the heater and turns the heat off at 135 °C. The highest real reading was
  131 °C. On the developer's dryer it ran about 3 hours at 45, 60, 75 and
  100 °C with no unnecessary power cuts. The chambers were empty, so reports from full ones help most.
- **Safety stops.** A chamber stops by itself and shows **no FAn**, **no Air** or **SEnSor**. These
  are tested in an emulator only. A lid left open for minutes can also show **no Air**.
- **Annealing Mode** for printed parts, in a new menu: hold UP and DOWN for 2 seconds. It has had one 45 °C
  run on a real dryer, so try a part you can afford to lose.
- **Celsius only.** The dryer's °F page is gone. Going to a lower heat level now also brings down a
  higher saved setting.
- **J26 serial port.** The firmware sends a log and accepts commands on the board's J26 header.
  With a 3.3 V USB-TTL adapter and the kit's Windows tools you can log runs, see graphs and update
  without the ST-Link. It's optional; read **J26 GUIDE.pdf** first.
- **Step 3 keeps unknown firmware apart.** Firmware the kit doesn't recognize is no longer saved as your
  factory backup. KNOWN ISSUES now says that error E1 stops both chambers.
- The step 3 backup fix and the E1 correction come from findings by [SK360](https://github.com/SK360) in [X4L: Dry Harder](https://github.com/SK360/x4l-dry-harder).
- **The documents are PDFs now**, and there is a one-page
  [test summary](https://github.com/OzarkVigilanceCommittee/Faux-Pi/blob/main/docs/test-summary.md).

## New in V8.8(b): 5V and 3.3V safety

- **Step 2 asks for a multimeter reading of your ST-Link's 3.3V pin** before it's wired to the
  dryer. 3.0–3.6 V goes on; **above 3.6 V the step stops** and tells you not to use that ST-Link.
  A multimeter (any, with DC volts) is now required.
- **Steps 2, 3, 4 and 5 open with a red "NO 5V" screen** and the wiring check, and wait until you
  type **3.3**. Q stops the step with nothing touched.
- Red **NO 5V** callouts at the top of the guides, START HERE and the cover note, and a "measure the
  3.3V pin" box before each wiring table. Nothing that goes onto the dryer changes.

## New in V8.7(b)

- **Step 4 no longer asks for a calibration type.** Every flash is the per-chamber build with
  on-screen calibration built in, starting from the developer's measured values (13 settings per
  chamber, 40–100 °C). With no on-screen points saved, it reads exactly like the plain per-chamber
  build.
- **Then it asks how you'll calibrate your own dryer:** 1 on the dryer itself (no re-flash), 2
  thermocouple readings at 40, 55, 70, 85 and 100 °C per chamber, then step 7 and step 4 again, or
  3 later. Your choice goes in the flash log.
- **On-screen points follow their starting values.** Step 4 keeps your dryer's points only if the
  starting values haven't changed, and tells you if it clears them.
- **Faster flashing:** one ST-Link connection per job instead of several, at 1800 kHz with automatic
  step-down (950 / 480 / 200 kHz) if the wires can't keep up. Every read is size-checked and every
  write read back. On the developer's dryer, steps 2 to 4 take about 16 seconds on the wire.
- **Logs save themselves:** your dryer's backup folder gets one `flash_log.txt` line per connection
  (time and speed) and a `session_log.txt` with everything the kit's tools print. User-folder
  paths are written as `%USERPROFILE%`, so no user name ends up in them.
- **22 automated tests** (new: on-screen points, logs, a scan of the .bat files, the user-name
  filter).

## New in V8.5.4(b)

- **Wording only.** The docs now give the developer's dryer's run time as 120+ hours of long-term
  runs at 100 °C. Nothing changes on the dryer or in the steps.

## New in V8.5.2(b)

- **Code tidy-up.** Nothing changes on the dryer or in the steps. The Python tools share one color
  file, so step 3's backup check shows its colors on every Windows console, and `setmax.py` no
  longer prints a `SyntaxWarning` line the first time it runs on Python 3.12 or newer.

## New in V8.5.1(b)

- **Automated tests on every change**, on Windows, Linux and macOS (thanks to SK360 for the
  idea): real setup, then every step with a simulated ST-Link and chip, including the menu's retry and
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

</details>

## What's in it

- **Heat levels:** Original Recipe 90 °C (default), Crispy 95 °C, Extra Crispy 100 °C
  (factory maximum: 75 °C).
- **40 °C warm hold** (factory minimum 45 °C) for printing straight from the dryer.
- **Per-chamber calibration with on-screen calibration built in:** step 4 starts both chambers
  from the developer's measured values; fine-tune on the dryer's own buttons or with
  thermocouple readings and step 7.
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

## Tested so far: mostly one dryer (the developer's)

- 100 °C on each chamber alone and on both at once (22 min from cold), with no error codes
  and no case damage.
- 120+ hours of long-term runs at 100 °C on that dryer so far.
- Per-chamber calibration within 1.5 °C from 40 to 100 °C on both chambers.
- On-screen calibration, kept through a power cut.
- Always On at both ends of the timer, after a power cut, and with the other
  chamber on a timed job.
- Steps 1–7 on Windows. The Linux script is checked without a dryer only.

A tester flashed V8.8(b) from a Mac; no other dryer has run V8.15(b) yet. Above 90 °C, use a thermocouple and stay nearby for
the first runs. Full list: **KNOWN ISSUES.pdf** in the kit.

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
