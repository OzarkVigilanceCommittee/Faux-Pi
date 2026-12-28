# Per-chamber calibration with a multimeter and a K-type thermocouple

Faux Pi V8.15.1(b), Creality Space Pi X4 Lite. You don't need AI or programming. You need a digital multimeter (DMM) that can read a K-type thermocouple, about 2–4 hours (mostly waiting) and a calculator or spreadsheet.

> [!TIP]
> **Easier Option in This Beta Kit**
>
> The **on-screen calibration** built into every step 4 flash lets you do the whole calibration with the dryer's own buttons, one temperature at a time, with no math. See [ON-SCREEN CALIBRATION.pdf](ON-SCREEN%20CALIBRATION.pdf). This page is the method with readings and step 7.

**Contents:** [1 Why](#1-why-do-this) · [2 What you need](#2-what-you-need) · [3 Check the probe](#3-check-the-probe-5-minutes) · [4 Set up the dryer](#4-set-up-the-dryer) · [5 Measure](#5-measure) · [6 Worksheet](#6-worksheet) · [7 Work out the values](#7-work-out-the-values) · [8 Put them on the dryer](#8-put-the-values-on-the-dryer-kit) · [9 Check](#9-check-the-result) · [10 Problems](#10-problems) · [Appendix (technical): byte reference](#appendix-technical-you-can-skip-this-byte-reference-for-doing-it-without-the-kit)

## 1. Why do this

Each chamber has its own temperature and humidity sensor, and no two sensors are exactly alike. On the test unit the left sensor read about 3 °C too high. The right one read 3–7 °C too low, and got worse the hotter it was. One correction number for both chambers can't fix that, so the kit gives each chamber its own **straight-line correction** (the same y = mx + c you know from algebra):

```text
real temperature = a × S + b
```

Here **S** is the sensor's uncorrected reading (what the factory program would show), **a** is the slope of the line and **b** is where it crosses zero. You find a and b by measuring the real temperature with a thermocouple at several settings and fitting a line through the points. The kit's settings file stores them as **scale = a** and **offset = 50 × a − b** (that's just how the dryer's program likes them).

The kit ships with the test unit's values, which may be wrong for your dryer. This page shows how to measure your own. If you skip it, the dryer still works; its displayed temperatures will just be less accurate.

## 2. What you need

- A **multimeter with a K-type thermocouple input** (many cost about $15–30; school labs often have them) and its thin **wire probe with a small bead at the tip**. Two probes or two meters let you measure both chambers at once; one is fine if you have time.
- The dryer already flashed with **this kit's step 4** (press Enter for Original Recipe, 90 °C), with no on-screen points saved yet. Copy the four numbers from `tools\per_chamber_calibration.txt` onto the worksheet: you'll need them.
- A glass of crushed ice and water (for the probe check). Boiling water is optional.
- Masking tape, a timer, this worksheet and a pen.
- An empty cardboard spool (or a spool of filament that tolerates 90 °C) in the chamber you measure, to hold the probe in place. Keep the lid closed and the room at a normal temperature.

> [!WARNING]
> **Don't Change the Values File While You Measure**
>
> The display already includes the per-chamber correction on the dryer. Step 7 takes that correction back out using the numbers in `tools\per_chamber_calibration.txt`, so leave that file alone until step 7 has run. Steps 3 and 4 note at the end of the file which values are on the dryer. Doing the math by hand? Each chamber's uncorrected reading is **S = (display + offset) ÷ scale − 50**, with that chamber's two numbers from the file.

## 3. Check the probe (5 minutes)

Cheap meters and probes are often off by 1–3 °C. That error would end up in your calibration, so measure it first.

1. **Ice bath (do this):** fill a glass with crushed ice and top it up with cold water. Stir and wait 2 minutes. Hold the probe tip in the middle, not touching the glass, and stir gently. Wait until the reading stops changing. It should read **0 °C**. Write the reading down as **ICE**.
2. **Boiling water (optional, checks the scale):** hold the tip in a rolling boil, away from the pot. The true value is about **100 °C at sea level**, minus roughly 1 °C for every 300 m (1,000 ft) of altitude. Write the reading down as **BOIL** and the true value as **BOIL_TRUE**.

| If you did… | correct every chamber reading like this |
| --- | --- |
| neither, or ICE is within ±0.5 °C | use readings as they are |
| ice bath only | corrected = reading − ICE |
| ice and boiling water | corrected = (reading − ICE) × BOIL_TRUE ÷ (BOIL − ICE) |

Example: ICE = +1.2 → a reading of 64.9 becomes 63.7.

If the meter is off by more than 5 °C at either point, or the reading jumps around, use a different probe or meter.

## 4. Set up the dryer

1. Flash with step 4, pressing Enter for Original Recipe (90 °C). Copy the four numbers from `tools\per_chamber_calibration.txt` onto the worksheet. Close the dryer and plug it in.

2. Feed the thermocouple wire in through the chamber's **filament feed hole**. Fix the bead **where the filament sits**: in open air in the middle of the chamber, in line with the spool hub, halfway between the hub and the spool's outer edge, at **12 o'clock**, touching nothing. Tape the wire to the spool or outside the dryer so the bead can't move, and use exactly the same spot for every reading and both chambers.

   *Why there:* air near the vents can be several degrees hotter or cooler than at the spool. On the test unit, readings 1″ from the intake vent and at the spool disagreed by up to 6 °C. The air at the heater outlet runs far hotter than the setting (around 100–120 °C), which is normal and says nothing about the calibration.

3. Keep the **meter outside the dryer, at room temperature**, away from the hot outlet air. These meters correct for the temperature at their own sockets, so a warm meter reads wrong.

4. Close the lid on the wire. The feed hole is the only opening.

<p>
  <img src="../photos/11-probe-feed-hole.jpg" alt="Thermocouple wire through the filament feed hole" width="270">
  <img src="../photos/12-probe-at-spool.jpg" alt="Thermocouple tip in the air beside a cardboard spool" width="270">
  <img src="../photos/13-rear-feed-hole.jpg" alt="Rear filament feed hole below the lid hinge, rubber plug removed" width="400">
</p>

Left to right: front feed hole, probe tip at the spool, and the rear feed hole (below the lid hinge, rubber plug removed) if you'd rather feed the probe in from the back.

## 5. Measure

For each chamber, take readings at these settings: **40, 55, 70, 85 and 100 °C** (95 if you flashed Crispy, 90 for Original Recipe). Five points per chamber is plenty: the correction is a straight line, and the developer's 13-point runs showed that more points barely change it. A two-probe meter measures both chambers at the same time. You need at least 3 points per chamber, spread over at least 20 °C. Go upwards, from cool to hot: heating up settles much faster than cooling down.

1. Set the chamber's temperature to **40**, with drying time long enough (or no timer).
2. Wait until the **display** shows the setting.
3. Keep waiting until the **meter reading is steady**: it should change by less than 0.3 °C over 2 minutes. That usually takes **12–20 minutes** after the display reaches the setting. The dryer's own sensor lags behind the thermocouple: during warm-up the air overshoots and the display catches up later, so never take a reading while things are still moving. If the meter swings as the heater cycles, watch it for 2 minutes and write the middle of the swing.
4. Write down: chamber, **what the display shows**, and the meter reading.
5. Raise the setting to the next value and repeat. **Don't open the lid** and don't move the probe.
6. Do the other chamber the same way. With two probes you can run both chambers at the same time.

> [!WARNING]
> **At 40 °C Some Dryers May Stop with E2**
>
> The heater-fault check (35 °C in this kit) can trip when the chamber is held this cool. If that happens, it's harmless: switch off, start the next point at 45 °C, and write "E2 at 40" in the notes. 45–90 is enough.

> [!TIP]
> **Record the Display Reading, Not the Setting**
>
> They are normally the same once settled. If the display stays 1–2 degrees off the setting, write what it shows.

## 6. Worksheet

Probe check: ICE = ______ °C BOIL = ______ °C BOIL_TRUE = ______ °C

Values on the dryer (tools\per_chamber_calibration.txt): left scale ________ left offset ________ right scale ________ right offset ________

Date ______ Room temp ______ °C Dryer serial (optional) ____________

### Left chamber

| Setting | Display | Meter reading | Corrected reading (section 3) | S = (display + offset) ÷ scale − 50 | Notes |
| --- | --- | --- | --- | --- | --- |
| 40 |  |  |  |  |  |
| 55 |  |  |  |  |  |
| 70 |  |  |  |  |  |
| 85 |  |  |  |  |  |
| 100 (95 for Crispy, 90 for Original Recipe) |  |  |  |  |  |

### Right chamber

| Setting | Display | Meter reading | Corrected reading (section 3) | S = (display + offset) ÷ scale − 50 | Notes |
| --- | --- | --- | --- | --- | --- |
| 40 |  |  |  |  |  |
| 55 |  |  |  |  |  |
| 70 |  |  |  |  |  |
| 85 |  |  |  |  |  |
| 100 (95 for Crispy, 90 for Original Recipe) |  |  |  |  |  |

## 7. Work out the values

There are three ways. All give the same answer.

### Way 1 (easiest): let the kit do it

Skip the math. Go straight to [section 8](#8-put-the-values-on-the-dryer-kit): type your corrected readings into the file and step 7 calculates everything.

### Way 2: spreadsheet (Excel, Google Sheets, LibreOffice)

For one chamber, put **S** in A2:A7 and the **corrected reading** in B2:B7. Then:

```text
a       =SLOPE(B2:B7, A2:A7)
b       =INTERCEPT(B2:B7, A2:A7)
scale   =a                        (the cell holding SLOPE)
offset  =50*a - b
check   =MAX(ABS(B2:B7 - (a*A2:A7 + b)))   worst error in °C; in older Excel press Ctrl+Shift+Enter
```

Repeat for the other chamber.

### Way 3: calculator and paper

This is the "least squares" line of best fit you may have met in statistics: the straight line that is closest to all your points. For one chamber, with **n** points (S̄ and T̄ mean "the average of S" and "the average of T"):

1. Average all S values to get **S̄**. Average all corrected readings to get **T̄**.
2. For each row, work out dS = S − S̄ and dT = T − T̄. Then work out **dS × dT** and **dS × dS**.
3. Total each of those two columns.
4. `a = total(dS×dT) ÷ total(dS×dS)` `b = T̄ − a × S̄`
5. `scale = a` `offset = 50 × a − b`

**Worked example** (test unit, left chamber; S already worked out from each display reading):

| S | T (measured) | dS = S − 60.17 | dT = T − 57.40 | dS × dT | dS × dS |
| --- | --- | --- | --- | --- | --- |
| 36 | 33.5 | −24.17 | −23.90 | 577.66 | 584.19 |
| 46 | 42.7 | −14.17 | −14.70 | 208.30 | 200.79 |
| 56 | 53.8 | −4.17 | −3.60 | 15.01 | 17.39 |
| 66 | 63.7 | 5.83 | 6.30 | 36.73 | 33.99 |
| 76 | 72.5 | 15.83 | 15.10 | 239.03 | 250.59 |
| 81 | 78.2 | 20.83 | 20.80 | 433.26 | 433.89 |
| **S̄ = 60.17** | **T̄ = 57.40** | **totals** |  | **1509.99** | **1520.84** |

a = 1509.99 ÷ 1520.84 = **0.9929**, b = 57.40 − 0.9929 × 60.17 = **−2.34**, scale = **0.9929**, offset = 50 × 0.9929 − (−2.34) = **51.98**. (An early example measured beside the intake vent; the kit's default values now come from readings at the spool.)

### Sanity checks (all three ways)

- **scale** must be between **0.80 and 1.30**, and **offset** between **30 and 80**. The kit refuses values outside these ranges. Values outside them almost always mean a typo or a probe touching a wall.
- For each point, work out a × S + b. It should be within **\~2 °C** of the corrected reading; the test unit's worst was 1.6 °C. If one point is far off, re-measure it or leave it out.
- A healthy sensor gives **scale** near 1 (roughly 0.95–1.15) and **offset** near 50 (roughly 45–60).

## 8. Put the values on the dryer (kit)

**Route A: step 7 (recommended).**

1. Double-click **Faux Pi.bat** and press **7** (Calibration helper). Notepad opens `tools\calibration_points.csv`.

2. Delete the example lines (the test unit's data) and add one line per reading: `chamber,display,flashed,measured`. Use **L** or **R**, the display value, `PC` (per-chamber was on), and your **corrected** meter reading. For example:

   ```text
   L,40,PC,41.0
   L,50,PC,50.4
   R,40,PC,39.2
   ```

3. Save and close Notepad. Step 7 prints the fit for each chamber and its worst error, then saves `tools\per_chamber_calibration.txt`. The previous file is kept as `.previous.txt`. Found a typo? Fix it in the list and run step 7 again: your readings are still converted with the values that were on the dryer when you took them.

4. Unplug the dryer, connect the ST-Link and run step **4** (Flash the mod) from the menu. Your values become the starting values; step 4 clears any on-screen points, because they were corrections to the old values.

**Route B: type the numbers yourself** (from Way 2 or 3). Open `tools\per_chamber_calibration.txt` in Notepad, change the four numbers, save, then run step 4 again. The kit's starting values look like this:

```text
left_scale   = 1.11219
left_offset  = 59.36770
right_scale  = 1.09486
right_offset = 57.69876
```

## 9. Check the result

After flashing, leave the probe in place and set **60 °C**. Once settled, the display and the corrected meter reading should agree within about **2 °C**. Repeat at **90 °C**.

At 90 the chamber now really has to reach about 88 °C. If a chamber can't get within 5 °C of its setting, the firmware's lid-open check may stop it. Note that in your test report (step 6), including which chamber it was.

## 10. Problems

| What you see | What to do |
| --- | --- |
| E2 at the 40 °C point | Expected on some units. Start at 45 °C instead (section 5). |
| E2 at 50 °C or higher while measuring | Write down the chamber and setting, skip that point, and report it (step 6). |
| Meter keeps drifting after 20 min | The probe may be touching metal, or the meter may be in hot air. Re-position it and wait again. |
| Step 7 says "outside the allowed range" | Check for typos, something other than PC in the "flashed" column, an edited values file, or a missed probe correction. |
| One point is 3+ °C off the line | Re-measure it after a longer wait, or delete that line (you still need 3 points over 20 °C). |
| Chamber stops at 90 °C ("lid open" style stop, E2) | The heater can't reach the true 88 °C in that chamber. Use 85 °C there, and report it. |

## Appendix (technical, you can skip this): byte reference for doing it without the kit

This appendix is for people who want to use their own tools (pyOCD, OpenOCD, a hex editor). You don't need it: the kit does all of this automatically on Windows, Linux and macOS. Addresses are **offsets in a 128 KB dump starting at 0x08000000**. All values are hex.

> [!WARNING]
> **Before Changing Anything**
>
> Dump your own firmware and keep the untouched copy. Every **factory** byte below must match your dump. If even one is different, your firmware version differs: **stop**, because these offsets may not be right for it. Don't copy firmware from another dryer, since it holds that dryer's settings. Unplug the dryer from the wall, and never connect the ST-Link's 5V pin. **Measure the ST-Link's 3.3V pin with a multimeter before it touches the dryer: 3.0–3.6 V only** ([how](GUIDE.md#measure)). Your own tools won't ask for that reading.

```text
# dump (pyOCD, target gd32f303cb)
pyocd cmd -t gd32f303cb -c "savemem 0x08000000 131072 factory.bin" -c reset
# flash the edited copy
pyocd flash -t gd32f303cb --base-address 0x08000000 modded.bin
```

### A. Limits, heater-fault fix, Celsius only and filament presets (24 bytes, always)

| Offset | Factory | New | Meaning |
| --- | --- | --- | --- |
| 1090 | 2D | 28 | setting minimum, left chamber: 45 → 40 °C |
| 1096 | 4B | 5A | setting maximum, left chamber: 75 → 90 °C |
| 10A4 | 2D | 28 | setting minimum, right chamber |
| 10AC | 4B | 5A | setting maximum, right chamber |
| 1460 | 2D | 28 | heating lower bound, left |
| 14C8 | 2D | 28 | heating lower bound, right |
| 2E5E | E1 | AF | heater-fault (E2) threshold 45.0 → 35.0 °C |
| 4AEA | 06 | 05 | SET pages 6 → 5: the C/F page is gone (Celsius only). Set the dryer to °C before you flash. |
| 531C, 53F0, 5402 | 4B | 5A | menu maximum, °C: 75 → 90 |
| 531E, 5332, 53BC | A7 | B9 | menu maximum, °F: 167 → 185 (185 °F = 85 °C) |
| 536A, 5450, 5464 | 2D | 28 | menu minimum, °C: 45 → 40 |
| 536C, 5380, 5416 | 71 | 68 | menu minimum, °F: 113 → 104 |
| 69DB | 4B | 46 | preset ABS: 75 → 70 °C |
| 69E2 | 41 | 3C | preset PETG: 65 → 60 °C |
| 6A05 | 4B | 55 | preset PA-CF: 75 → 85 °C |
| 6A0C | 3C | 41 | preset TPU: 60 → 65 °C |

That's all of part A: 24 bytes. Parts A and B are only the higher limits, the presets and the per-chamber calibration. Step 4 of the kit also adds its heater control, safety stops, the fix for the fan edge case after a quick restart, on-screen calibration, the Always On timer, Annealing Mode, the heater test and J26 updates. **A dryer patched by hand has none of those**, so wait 10 seconds before you restart a chamber you just stopped. Bytes 0FA7, 14EC–14ED and 1512–1513 stay at factory (see [docs\WHAT THIS KIT CHANGES.pdf](../docs/WHAT%20THIS%20KIT%20CHANGES.pdf), KEPT AT FACTORY).

### B. Calibration: per-chamber (leave 0A94 at its factory 50.0)

| Offset | Factory | New |
| --- | --- | --- |
| 0924 | 9F ED 5B 0A | 06 F0 6C FB |
| 7000–7023 | all FF | 70 46 07 49 09 68 A1 42 06 A1 18 BF 08 31 91 ED<br>01 0A 61 EE 80 1A 91 ED 00 0A 6F F0 7F 0E 00 47<br>3C 01 00 20 |
| 7024–7027 | FF FF FF FF | left **offset** (float) |
| 7028–702B | FF FF FF FF | left **scale** (float) |
| 702C–702F | FF FF FF FF | right **offset** (float) |
| 7030–7033 | FF FF FF FF | right **scale** (float) |

Floats are IEEE-754 single precision, little-endian (low byte first). The kit's starting values are left offset 59.36770 = `86 78 6D 42`, left scale 1.11219 = `3E 5C 8E 3F`, right offset 57.69876 = `88 CB 66 42`, right scale 1.09486 = `5F 24 8C 3F`. To get the bytes for your own numbers:

```text
Windows PowerShell:  ([BitConverter]::GetBytes([single]59.36770) | % { $_.ToString("X2") }) -join " "
Python 3:            python3 -c "import struct; print(struct.pack('<f', 59.36770).hex(' '))"
```

**How the routine works:** the factory code converts both sensors with T = raw × 200 / 2²⁰ − 50. The call at 0924 jumps to the new routine. The routine checks whether the sensor being converted is the left one (its pointer is at RAM 0x2000013C), then uses that chamber's numbers: T = scale × (raw × 200 / 2²⁰) − offset. Humidity and everything else are untouched. The full commented listing is in `tools/percal.py`.

After flashing, read the chip back and compare it with your edited file; the kit's step 4 does this automatically. If anything misbehaves, flash your untouched dump back.

Faux Pi V8.15.1(b) (2026-12-27), by OzarkVigilanceCommittee. © 2026 OzarkVigilanceCommittee, CC BY 4.0 (LICENSE-DOCS.txt); the kit's code is MIT. Method developed on one test unit. Your results help: include your points in TEST REPORT.txt (step 6). Inspired by the original 90 °C mod by Alexey Verhogladov, https://github.com/verhogladov/creality-dryer-flasher
