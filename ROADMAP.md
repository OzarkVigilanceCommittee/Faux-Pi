# Faux Pi Roadmap: X4 Lite

Where Faux Pi for the Creality Space Pi X4 Lite (model DB-06) is headed. Updated 27 December 2026. The current release is V8.15(b).

This is a plan, not a promise. There are no dates, the order can change, and version numbers for future builds are placeholders. For what works today, see the [README](README.md) and [KNOWN ISSUES.pdf](KNOWN%20ISSUES.pdf).

## Four levels, stop at any one

Each level adds to the one before it. You never need to go past the first.

| Level | What you add | What it's for | Status |
| --- | --- | --- | --- |
| **1. Dryer only** | Nothing | Faux Pi on the dryer, used from its own buttons and screen | Public beta |
| **2. Wi-Fi bridge** | A small ESP32 board on the dryer's J26 port | A web page, run logs, and start, change and stop over Wi-Fi | In development |
| **3. Raspberry Pi, "a la Mode"** | A small Linux computer on J26 | The dryer in Klipper's Fluidd page, with alerts and spool tags | Planned |
| **4. Full Klipper** | The same computer, with Klipper's firmware on the dryer's chip | Klipper runs the dryer directly | Planned |

J26 is a three-pin serial port on the dryer's board. It takes one add-on at a time, so the Raspberry Pi replaces the Wi-Fi bridge.

At levels 2 and 3, the dryer's own firmware still runs the heaters and checks every command. If the add-on or the Wi-Fi stops, the dryer keeps working by itself.

## Done since the first public beta

- **New heater control** that holds a chamber without switching the heater on and off (V8.14(b)).
- **The Faux Pi menu, Annealing Mode and Celsius only** (V8.14(b)).
- **Extra safety stops** and a fix for the fan after a quick restart (V8.14(b)).
- **J26 log, commands and updates by cable,** so a new version can go on without the ST-Link (V8.14(b)).
- **A safe-to-post report** for dryers with factory firmware the kit doesn't know (V8.14(b)).
- **Heater limits for each dryer,** a heater test on the screen, and faults that stop only their own chamber (V8.15(b)).

The [changelog](docs/CHANGELOG.md) has the details. Some of these have only been tested in an emulator; the [test summary](docs/test-summary.md) says which.

## Next: the V8 line

V8 is Creality's factory firmware with Faux Pi's changes on top.

- **More proof.** Runs with full chambers, results from other dryers, a real dryer flashed from Linux, and annealing at real material temperatures with parts measured before and after.
- **Newer factory firmware.** The kit accepts only the factory version it knows. Supporting a newer one means checking every change against it first, and that needs reports from dryers that have it.
- **Easier installing.** Desktop apps for [Mac](https://github.com/OzarkVigilanceCommittee/Faux-Pi/pull/15) and [Windows](https://github.com/OzarkVigilanceCommittee/Faux-Pi/pull/16) are proposed and in review. They aren't part of the kit.

## The Wi-Fi bridge

1. Test the ESP32 board on the bench, then on the dryer: status page, logs, and start, change and stop.
2. Release it as an optional add-on with its own version number.
3. Wireless flashing: put a new Faux Pi version on the dryer with no cable to the computer.

## V9: From Scratch

New dryer firmware, written from scratch in Rust, that uses none of the factory firmware. It is in development and has not run on a real dryer. Steps, in order:

1. **First flash with the heaters locked,** to check the screen, buttons and sensors, then a practice restore to the factory firmware.
2. **Heat on,** compared with a thermocouple in the chamber.
3. **The V8 features:** menu, on-screen calibration, Annealing Mode and Always On.
4. **J26 log and commands,** and picking a run back up after a power cut.
5. **Public beta.** V8 stays available.
6. **Two firmware copies on the dryer.** If a new version doesn't start properly, the dryer goes back to the last good one by itself. This step also adds custom annealing programs sent over J26.

## a la Mode: a Raspberry Pi on J26

1. **Watch:** both chambers in Fluidd, logged runs, and a phone alert when a run ends.
2. **Control:** start, change and stop from Fluidd and Klipper macros.
3. **NFC spool tags:** tap a spool and that side starts the right drying run.
4. **Smart anneal:** work out an annealing program from the sliced part. This needs the custom programs from V9.

## V10: full Klipper

Klipper's own firmware runs on the dryer's chip, with V9 kept as a fallback. If the Raspberry Pi stops answering, the heaters turn off. If it doesn't come back in time, the dryer restarts into V9 and works from its own buttons.

V10 comes last because it needs V9's two firmware copies and a la Mode's controls. It also starts with the heaters locked.

## Rules for every step

- **NO 5V.** Nothing connects to the ST-Link's 5V pin, and no supply pin connects to J26.
- **Emulator first, then the developer's dryer.** New dryer firmware isn't released until it has passed on both.
- **The heater protections stay** at every level.
- **There is always a way back.** No version turns off the port used to restore your dryer's own factory firmware.

## How you can help

Results from a second dryer help most, good or bad. Run the kit's test report and post it with [New issue › Test report](https://github.com/OzarkVigilanceCommittee/Faux-Pi/issues/new/choose). If the kit says it doesn't know your factory firmware, post the report it makes with the firmware mismatch form. Never share your `backups` folder or the private zip: they hold your dryer's own firmware.

Faux Pi by OzarkVigilanceCommittee · Documents: CC BY 4.0 ([LICENSE-DOCS.txt](LICENSE-DOCS.txt)) · Not affiliated with or endorsed by Creality.
