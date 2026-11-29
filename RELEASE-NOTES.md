# Faux Pi V8.4.1(b): public beta

**Same Pi, Hotter Oven.** A free firmware kit for the Creality Space Pi X4 Lite filament
dryer (model DB-06). Download **FauxPi-V8.4.1b.zip** below, unzip it, then read
**START HERE.txt** and **GUIDE.html**.

## New in V8.4.1(b)

- **No more scary tracebacks when connecting.** pyOCD used to print long
  `xml.etree.ElementTree.ParseError ... load-svd` tracebacks. They came from a malformed
  register-description file in GigaDevice's chip pack and never affected flashing. The kit
  now hides that one harmless error; every other message still shows.
- **Better help when the chip doesn't answer** (`Get IDCODE error` / "can't reach the
  dryer's chip"): check GND, measure about 3.3 V between VCC and GND, and try a USB port
  on the computer itself and other jumper wires.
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

- 100 °C on each chamber alone, on both at once (27 min from cold), and an 8-hour hold on
  both, with no error codes and no case damage.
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
