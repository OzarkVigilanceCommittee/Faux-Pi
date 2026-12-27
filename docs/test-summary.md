# Test summary

What I tested, what failed and what I changed because of it. Updated 24 December 2026.

**Read this first.** Almost everything here is from **one dryer, mine**. Public release: V8.15.1(b).
Builds marked *dev* are development builds that only my dryer has run. V8.14.dev is the build that
became V8.14(b), and V8.15.dev became V8.15(b). "Simulated" means a computer
model or an emulator, not a dryer.

| Test | Runs | Result | What changed because of it |
| --- | --- | --- | --- |
| **Temperature calibration**, thermocouple at the spool | 13 settings from 40 to 100 °C in each chamber, 26 readings | Fits the readings within 0.6 °C (left) and 1.3 °C (right) | These became the kit's starting values |
| **Calibration check, three weeks later** (dev) | 5 points, 60 to 90 °C | **Right chamber was off:** the screen said 76 °C, the probe about 74.4 °C | Corrected on the dryer. The right 40 °C reading had also been redone earlier because it hadn't settled |
| **Long runs at the top setting** | 120+ hours of long-term runs at 100 °C, both chambers | No error codes, no case damage | The total is my own count. Most of it was before the dryer could send a log |
| **Logged 100 °C run, lid opened once** (dev) | 1 run, 2 h 28 min, left chamber | Air held 97.7 to 98.4 °C against a 98 °C target, and recovered about a minute after the lid closed | **My pass rule was too narrow:** it checked the air and missed the heater power. [Power swings](case-studies/power-swings.md) |
| **Heater power, old control** (dev) | 7 logged runs, both chambers | **Failed.** Power kept cutting to zero, 24 times in 21 minutes in one run | New pass rule: no unnecessary cuts to zero |
| **Heater power, new control** (V8.14.dev) | 5 logged runs, about 3 hours: 100, 45 and 60 °C left, 60 and 75 °C right, chambers empty | **Passed.** No unnecessary cuts. Air ended within 0.3 °C of target in every run. Heater up to 131 °C | Nothing needed. This is the control in V8.14(b) |
| **Heater test** (V8.15.dev) | Both chambers at 100 °C, empty | **Passed.** No cutouts. The heaters peaked at 130.5 and 131.5 °C. A practice cutout on the left was noticed after 20 seconds | The heater rose to 120.6 °C with a new limit of 118 °C, so the docs now say within 3 °C of the limit, not under it |
| **Heater limit map** (V8.15.dev) | 6 runs, 4 left and 2 right | **The left heater switched itself off twice,** at 130.7 °C and, when that run was repeated on purpose, at 130.4 °C, after about 15 minutes at forced full power. The dryer noticed each within about 10 seconds and lowered its limit. The other 4 runs, held near 128 °C, had no cutouts | The map tool now aims for 128 °C |
| **One-chamber fault stop** (V8.15.dev) | 1 practice fault in each chamber, both running at 60 °C | **Passed.** The chamber with the fault stopped at once and the other one kept heating | Nothing needed |
| **Both chambers from cold to 98 °C** (V8.15.dev) | 2 runs together at the 100 °C setting: normal control, and fixed power taken from the map | **Normal control was faster:** 22.0 and 20.0 minutes, against 23.3 and 23.7 | I kept the normal control and dropped the idea of a power curve |
| **Edge case: quick stop and restart** | 17 on the factory fan code: 5 on a dev build, 12 on the factory firmware with only a log added | **Happened in 11 of 17,** in both chambers: fan off, heater on, no error code | [Fan edge case](case-studies/fan-off-heater-on.md). It applies to V8.8(b) and older too: wait 10 seconds before a restart |
| **Quick restart with the fix** | 3 by hand on V8.13.dev. On V8.14.dev, 20 sent by a laptop and 6 by hand, 13 in each chamber | **Passed 29 of 29.** By hand I checked the fan myself. The 20 were read from the log, which shows the fan output, not the blades | The fix is in V8.14(b) |
| **Lid left open during a run** (dev) | 1, about 6 minutes, by accident | The dryer stopped with E3, as the factory designed it. Only a power cycle clears it | Test steps now say to keep the lid closed while cooling |
| **Flashing** | Several builds, each read back byte by byte | **One failed partway** and the dryer wouldn't start. A second flash fixed it | Likely cause: a second USB adapter was still connected. It now has to be unplugged first |
| **Update over the J26 cable** (V8.14.dev) | 5 updates, one of them right after a hot run; 1 undo; 2 updates interrupted on purpose | **Passed.** With the adapter pulled out, and with the dryer unplugged, the old version came back, with calibration points and settings kept | The screen was black during the first updates. I fixed that in the updater, and it showed UPdAtE in the last two. The interrupted and hot-run tests came before that change; since then they have been repeated only in the emulator |
| **A tester's dryer** on V8.8(b), flashed from a Mac | 1 flash, first 100 °C run | The flash worked. **The left chamber's display swung between 92 and 98 °C** while the right stayed at 102 °C | One reason I built the new heat control. The cause on that dryer isn't confirmed, and it hasn't tried V8.14(b) |
| **ST-Link voltage** | Reported by a tester | **4.7 V on a pin marked 3.3V** | A required meter reading that stops above 3.6 V. [4.7 V ST-Link](case-studies/st-link-4.7-volts.md) |
| **Dangerous edge cases** (simulated) | 21 cases on each firmware | Factory firmware and V8.8(b) each **miss the same 7**: 5 are the quick-restart fan case, 2 are saved settings above the limit. V8.14(b) passes all 21 | Two of my own tests were wrong and were redone. These checks now run on every new build |
| **Kit scripts** (automated, simulated ST-Link) | Every change, on Windows, Linux and macOS | Passing | Found macOS script faults before anyone flashed from a Mac |

## Not proven yet

- **Other dryers.** The Mac tester above is the only one whose temperature results I have on record,
  and I have no record of a real dryer flashed from Linux.
- **Full chambers.** The new heat control has only run with the chambers empty.
- **Dryers whose heaters cut out again and again.** The heater watch has seen two real cutouts, both on the same heater. The rest is simulated,
  copied from a tester's recordings.
- **The J26 tools on macOS and Linux.** They pass with a simulated adapter. No real one has been tried there.
- **The safety stops.** They have only stopped simulated faults. I haven't broken a fan or a sensor
  on purpose to test them.
- **Updates over the J26 cable.** A power cut in the 0.4 seconds while the program itself is being replaced
  has only been tried in the emulator.
- **Annealing Mode.** One 45 °C run on an earlier dev build. No run at the material temperatures, and
  no printed part measured before and after.
- **Lower heat levels after a higher one.** On V8.8(b), a dryer saved at 100 °C and then flashed at
  the 90 °C level still runs at 100 °C, in simulation. V8.14(b) fixes that, also only checked in
  simulation.
