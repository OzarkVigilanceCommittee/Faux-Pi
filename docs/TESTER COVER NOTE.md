<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../branding/lockups/faux-pi-horizontal-for-dark-backgrounds.svg">
  <img src="../branding/lockups/faux-pi-horizontal-for-light-backgrounds.svg" alt="Faux Pi: Same Pi, Hotter Oven" width="340">
</picture>

# Faux Pi - Tester Cover Note

2026-12-28 · OzarkVigilanceCommittee

Thanks for testing. Faux Pi raises the Creality Space Pi X4 Lite (model DB-06) maximum setting to 90 °C (95 and 100 °C are optional heat levels), lowers the minimum to 40 °C, gives each chamber its own temperature calibration, and sets filament presets from the makers' drying data. It has been tested on one dryer, so your unit is the real test.

> [!CAUTION]
> **Before You Connect Anything**
>
> # NO 5V
>
> **Never connect the ST-Link's 5V pin.** 5 V on the dryer's 3.3 V pin **destroys the dryer's chip**, instantly and for good.
>
> On most ST-Links the 3.3V and 5V pins sit side by side, and some clones put out too much on the 3.3V pin itself: a tester measured 4.7 V. **Measure your ST-Link's 3.3V pin with a multimeter before it touches the dryer** (3.0–3.6 V). Step 2 asks for the reading and stops above 3.6 V.

## What we're asking

Flash your dryer with the kit, run the short test plan in [GUIDE](../GUIDE.md), and send back the test report.

| You have | Use this kit | Notes |
| --- | --- | --- |
| Windows PC | Faux Pi V8.15.1(b) | Double-click Faux Pi.bat and follow its menu |
| Linux PC | Same kit, `bash fauxpi.sh` | Not yet tested on hardware: screenshot each step |
| K-type thermocouple meter, and want to help test calibration | Same kit: the multimeter method with step 7, or on-screen calibration (built into step 4) | Your readings help confirm calibration on more dryers |

Start with [START HERE.pdf](../START%20HERE.pdf), then [GUIDE](../GUIDE.md). Only move on after a step says **[OK]**.

## Time and what to send back

- **Time:** about 1 hour to set up and flash, then roughly 8 hours of test runs spread over a few days. You must be nearby for every run at 90 °C and above (Crispy 95 °C and Extra Crispy 100 °C too).
- **Send back:** TEST REPORT.txt (made by step 6), with the blanks filled in. Add screenshots of any **[X]** or **STOP** message, and any error code (E1, E2...) with which side, what temperature, and how long into the run.
- **Where:** [Faux Pi on GitHub](https://github.com/OzarkVigilanceCommittee/Faux-Pi/issues/new/choose): New issue › Test report, then drag in TEST REPORT.txt (free GitHub account). No account? Send it back the way you received the kit.
- **By:** no fixed deadline. Reports in the first few weeks help most.
- **Never send** anything from the backups folder. It is your dryer's own firmware.

## Risks and how to undo

- **Warranty:** opening the dryer and changing its firmware voids it.
- **Heat:** 90 °C and above (Crispy 95 °C and Extra Crispy 100 °C too) is above what Creality ships. Stay nearby for the first runs at these settings, and stop if you smell burning or see an error.
- **Spools and filament:** use the filament maker's drying temperature, not the dryer's maximum. Hot settings can warp plastic spools and soften or fuse filament, and the air coming off the heater is hotter than the setting.
- **Wiring:** unplug the dryer from the wall whenever the case is open or the ST-Link is attached. **NEVER connect the ST-Link's 5V pin**: 5 V destroys the dryer's chip. Measure the ST-Link's 3.3V pin before wiring it (3.0–3.6 V).
- **Undo:** step 5 (Restore Factory Firmware) puts back the exact firmware that step 3 saved from your dryer. Keep your backups folder safe.
- The kit contains no Creality firmware. It is not affiliated with or endorsed by Creality, and you use it at your own risk.

## Known issues

The full list is in [KNOWN ISSUES.pdf](../KNOWN%20ISSUES.pdf) in the kit. In short:

- Tested mostly on the developer's dryer, on Windows. A tester flashed V8.8(b) from a Mac. Linux is tested without a dryer only.
- Last run on a real dryer: V8.8(b) on macOS (2026-12-09), and this version's dryer program on Windows (2026-12-23 and 12-24, empty chambers).
- A single offset of +11 caused error E2 on the test unit's right chamber (old alpha kits only; this kit has no single offset). Use the default per-chamber calibration.
- While heating, the display leans toward the setting. That's stock behavior; use a thermocouple to judge the real temperature.
- 40 °C settings and the presets haven't been tested on other units.
- On-screen calibration and the Always On timer are tested on one dryer so far.
- The new safety stops are tested in an emulator only, and Annealing Mode has had one low-heat run on a real dryer.

## Shopping list

All parts are on Amazon. Check the price and stock on each page before you order; listings change.

| Item | Needed? | Amazon listing |
| --- | --- | --- |
| ST-Link V2 programmer (USB) | Required | [ST-Link V2 (ASIN B0D22S8WVX)](https://www.amazon.com/dp/B0D22S8WVX) |
| Jumper wire kit, 0.1" (2.54 mm): all the jumpers and extensions you need | Required | [Jumper wire kit (ASIN B07RX78T9L)](https://www.amazon.com/dp/B07RX78T9L) |
| **Multimeter** (any cheap one with a DC volts setting) | **Required**: to measure the ST-Link's 3.3V pin before it touches the dryer | Any brand. One with a K-type input also covers the meter below. |
| K-type thermocouple meter with probes | Optional, for calibration | [KAMTOP dual-channel, 2 K-type probes](https://www.amazon.com/Kamtop-Thermometer-Thermocouples-Temperature-Thermocouple/dp/B07DLW3MNV) |
| 3M 300LSE double-sided tape, 0.75" wide | Only if a rubber foot's adhesive tears | [3M 300LSE, 3/4" × 20 ft (ASIN B00MVAW802)](https://www.amazon.com/dp/B00MVAW802) |

Very cheap ST-Link clones sometimes use a non-ST chip and may not be recognized. If step 2 can't see yours after Zadig, try a different brand. A multimeter with a K-type input does the same job as the meter above.

Faux Pi by OzarkVigilanceCommittee. © 2026 OzarkVigilanceCommittee, CC BY 4.0 (LICENSE-DOCS.txt).
