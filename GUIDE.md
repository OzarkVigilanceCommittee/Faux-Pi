<picture>
  <source media="(prefers-color-scheme: dark)" srcset="branding/lockups/faux-pi-horizontal-for-dark-backgrounds.svg">
  <img src="branding/lockups/faux-pi-horizontal-for-light-backgrounds.svg" alt="Faux Pi: Same Pi, Hotter Oven" width="380">
</picture>

# Faux Pi V8.15.1(b): 90 °C mod for the Creality Space Pi X4 Lite

Kit version V8.15.1(b) beta · 2026-12-27 · **Beta series.** The kit flashes per-chamber calibration with on-screen fine-tuning built in, then asks how you'll calibrate your own dryer (see [ON-SCREEN CALIBRATION.pdf](ON-SCREEN%20CALIBRATION.pdf)). A step-by-step edition for students and first-timers is in the folder [SCHOOL LAB EDITION](SCHOOL%20LAB%20EDITION/GUIDE.md). Raises the max temperature from 75 °C to 90 °C on both chambers (the flash also offers Crispy 95 °C and Extra Crispy 100 °C) (minimum setting 40 °C instead of 45 °C), lowers the heater-fault (E2) threshold so low settings don't trip it, and gives each chamber its own temperature calibration. Also sets the filament presets from manufacturer drying data.

[Words](#words-youll-see) · [What you need](#what-you-need) · [Safety](#golden-rules) · [1 Setup](#step-1-setup-once-about-5-minutes-no-hardware) · [Wiring](#open-the-dryer-and-wire-it) · [2–4 Flash](#steps-24-test-back-up-flash) · [Test plan](#test-plan) · [Report](#step-6-report-back) · [Problems](#if-something-goes-wrong) · [Undo](#how-to-undo)

> [!CAUTION]
> **Stop: Read This Before You Connect Anything**
>
> # NO 5V
>
> **Never connect the ST-Link's 5V pin.** 5 V on the dryer's 3.3 V pin **destroys the dryer's chip**, instantly and for good. A dead chip can't be restored or reflashed.
>
> On most ST-Links the 3.3V and 5V pins sit **side by side**, and some clone ST-Links put out too much on the 3.3V pin itself (a tester measured 4.7 V). So **measure your ST-Link's 3.3V pin with a multimeter before it touches the dryer**: it must read 3.0–3.6 V. The kit asks for that reading before it connects to the dryer.

> [!WARNING]
> **Read This First**
>
> This modifies the dryer's firmware and voids its warranty. The kit saves your original firmware first and can always put it back. Flashing can't break the dryer: if a flash fails or stops partway, run the step again, and the kit's undo step puts the factory program back. Wiring can: 5 V on the 3.3 V pin destroys the chip for good (see NO 5V). It's for the **Space Pi X4 Lite only**; the kit refuses to flash if your dryer's program code doesn't match the known factory version.

> [!WARNING]
> **Heat Levels Above 90 °C**
>
> Original Recipe (90 °C) is the default. Crispy (95) and Extra Crispy (100) are tested on the developer's dryer. In emulation the firmware's heater over-temperature stop (E1) tripped; on the developer's dryer Extra Crispy ran with no E code on each chamber alone and on both at once, and that dryer has 120+ hours of long-term runs at 100 °C so far. Other dryers are untested, so choose them only with a thermocouple in the chamber and someone nearby. Details: [KNOWN ISSUES.pdf](KNOWN%20ISSUES.pdf).

> [!WARNING]
> **Protect Your Spools and Filament**
>
> The wrong setting can ruin a spool or the filament on it. Use the filament maker's drying temperature, not the dryer's maximum. Hot settings can soften or warp plastic spools (many clear spools are polystyrene, which softens around 90–100 °C) and soften, fuse or discolor filament. The air coming off the heater is hotter than the setting: about 102 °C was measured in that airflow at a 90 °C setting on the developer's dryer. For hot or long runs, use cardboard or high-temperature spools, and check the spool after the first hour.

Each script ends with a big **[OK]** or **[X]**. Only move on after an **[OK]**. The kit won't let you flash before a good backup exists, won't flash firmware that doesn't match your dryer, and tells you if your computer can't see the ST-Link instead of freezing.

## Words you'll see

- **Firmware, flashing:** the program inside the dryer's chip, and writing a new one into it.
- **ST-Link:** a small USB programmer that talks to the chip through 4 wires.
- **J25 and J26:** two rows of holes on the dryer's board. J25 (5 holes) is for the ST-Link. J26 (3 holes) is an optional port for logs and updates.
- **Multimeter, or DMM (digital multimeter):** a meter that measures volts. Some also read a **K-type thermocouple**, a thin wire temperature probe.
- **USB-TTL adapter, USB isolator:** only for J26. The adapter connects the port to a computer; the isolator goes between the two to protect the computer.
- **Per-chamber calibration:** a separate temperature correction for the left and the right chamber.
- **E1 to E5:** error codes on the dryer's screen. E2 means it thinks a heater isn't working.

## What you need

- [ ] A Windows, Linux or macOS computer with internet, for setup only (Linux and macOS: see [below](#on-linux-or-macos))
- [ ] An **ST-Link V2** USB stick (the common blue clone works) and 4 female-to-female jumper wires
- [ ] A way to touch the board's holes without soldering: a strip of 5 male header pins (2.54 mm), or male-to-female jumpers. You can also solder a header if you prefer.
- [ ] Phillips screwdriver; hair dryer and rubbing alcohol to lift the rubber feet cleanly. If a foot's adhesive tears, replace it with **3M 300LSE** double-sided tape (made to stick to this kind of plastic).
- [ ] Your phone, to record the display during test runs
- [ ] **A multimeter** (any cheap one with DC volts), **required**: you measure the ST-Link's 3.3V pin before it touches the dryer

<img src="photos/01-model-label.jpg" alt="Dryer rating label: Creality Space Pi X4L, model DB-06" width="420">

Check the label: **Creality Space Pi X4L, model DB-06** (factory range 45–75 °C). This kit is only for this model.

## Golden rules

1. The dryer's power cord stays **unplugged from the wall** whenever the case is open or wires are attached. The ST-Link powers the chip.
2. **NEVER connect the ST-Link's 5V pin.** 5 V on the chip's 3.3 V supply **destroys it**, for good. **Measure the ST-Link's 3.3V pin before it touches the dryer** (3.0–3.6 V): some clones put out far more. See [how](#measure).
3. The display stays dark while you're flashing. That's normal.
4. If a window says **[X]** or **STOP**, stop and send a screenshot to whoever gave you the kit. Don't improvise.
5. Flash only with this kit, and only your own dryer's files. Never use a backup or firmware from another dryer or the internet.
6. Before closing the case, **count your pins**. Nothing metal may be left on the board.

## Step 1: Setup (once, about 5 minutes, no hardware)

1. Unzip the kit to a folder on your PC, for example the Desktop. Not a network drive or NAS share: setup can't build its Python environment there. If Windows shows an *Unblock* checkbox in the zip's Properties, check it before unzipping.

2. Double-click `Faux Pi.bat`. It opens the kit's menu, which shows what's done so far; press <kbd>1</kbd> (Setup). <kbd>G</kbd> (Guided) instead runs steps 1–4 in order and stops at the first **[X]**. If a step ends with **[X]**, fix what it says and press <kbd>R</kbd> to try it again, or <kbd>M</kbd> to go back to the menu. If a blue "Windows protected your PC" box appears, click *More info → Run anyway*. It finds or installs Python 3.12, installs pyOCD into a private folder, downloads support for the dryer's chip, and runs a self-test. Wait for **[OK] SETUP COMPLETE**.

Spaces in your Windows user name are handled automatically. If Setup fails, screenshot the window. Nothing has touched the dryer yet.

### On Linux or macOS?

Use `fauxpi.sh` instead of the .bat files: open a terminal in the kit folder and run `bash fauxpi.sh`. Its menu has the same steps (setup, test, backup, flash, restore, report, calibrate) with the same checks and logs. Setup needs Python 3.8–3.13 with venv (Debian/Ubuntu: `sudo apt install python3-venv`), installs pyOCD in a private `.venv-linux` folder, and on Linux offers a one-time USB rule so the ST-Link works without sudo (macOS needs no rule or driver). No Zadig needed. macOS is covered by the kit's automated tests, and a tester has flashed a dryer from a Mac with V8.8(b); reports from more Macs are very welcome. Everywhere this guide names a .bat step, use the matching menu item.

## Open the dryer and wire it

1. Unplug the dryer and remove any filament. Warm the rubber feet with a hair dryer, peel them off, and park them on tape. If the adhesive tears, it can be replaced with **3M 300LSE** double-sided tape.
2. Remove the 4 case screws under the feet and open it until you see the board (marked `Dryer_Pro_V14`). Don't unplug anything on it.
3. Find **J25**, a row of 5 holes near FAN1. With the **square** VCC pad on the right, the labels read, left to right, **RST · GND · CLK · DIO · VCC**. The 3-hole row labeled TX RX GND (J26) is the wrong one.

| <img src="photos/02-rubber-feet.jpg" alt="Bottom of the dryer with its two rubber feet strips" width="380"> | <img src="photos/03-case-screws.jpg" alt="Bottom of the dryer with the feet removed, showing 4 screws" width="380"> |
| --- | --- |
| Bottom of the dryer: the two rubber feet strips hide the case screws. | Feet removed: the 4 case screws sit in the feet channels. |
| <img src="photos/04-board-overview.jpg" alt="The control board in place inside the dryer" width="380"> | <img src="photos/05-board-closeup.jpg" alt="Close-up of the Dryer_Pro_V14 board" width="380"> |
| The board in place. Don't unplug any of its cables. | Board `Dryer_Pro_V14`. The green screw terminals on the left carry wall (AC line) power: one more reason the cord stays unplugged. |

<img src="photos/06-j25-header.jpg" alt="J25 header: five holes, left to right RST GND CLK DIO VCC (square pad)" width="520">

**J25**, left to right: RST · GND · CLK · DIO · VCC. The **square** pad on the right is VCC. J26 (TX RX GND, the 3-hole column to the left) is not for the ST-Link. It's the optional log and update port: see [J26 GUIDE.pdf](J26%20GUIDE.pdf).

<a id="measure"></a>

> [!CAUTION]
> **Before You Wire: Measure the ST-Link's 3.3V Pin**
>
> # NO 5V · 3.0–3.6 V
>
> 1. Plug the ST-Link into the computer. **Nothing connected to the dryer yet.**
> 2. Multimeter on **DC volts** (V with a straight line, 20 V range).
> 3. Black probe on the ST-Link's **GND** pin, red probe on its **3.3V** pin.
> 4. It should read about 3.3 V; anything from 3.0 to 3.6 V is fine. **Above 3.6 V: don't use that ST-Link.** It's faulty and would destroy the dryer's chip. Use a different one and measure that one too.
> 5. Unplug the ST-Link from the computer, then wire it as in the table below. **The 5V pin stays empty.**

| ST-Link pin (read the chart on your stick) | Usual pin # on blue clones | → Dryer J25 |
| --- | --- | --- |
| 3.3V | 8 (or 7) | **VCC** (square pad) |
| SWDIO | 4 | **DIO** |
| SWCLK | 2 | **CLK** |
| GND | 6 (or 5) | **GND** |
| RST | 1 | nothing |
| 5.0V | 9, 10 | <img src="photos/nothing-ever.svg" alt="NOTHING, EVER" width="130"> |

| <img src="photos/07-wires-on-board.jpg" alt="Four jumper wires on J25" width="380"> | <img src="photos/08-wires-on-stlink.jpg" alt="Jumper wires on the ST-Link header, with its pin chart" width="380"> |
| --- | --- |
| Wires on J25. In these photos: **black = GND, green = CLK, white = DIO, red = VCC**. Your colors may differ; go by the labels. | The ST-Link end, with its pin chart. Green to SWCLK, white to SWDIO, black to GND, red to **3.3V**. The 3.3V pins sit right next to the 5.0V pins: check red isn't on 5.0V. |
| <img src="photos/09-board-to-stlink.jpg" alt="Wires running from the opened dryer to the ST-Link" width="380"> | <img src="photos/10-stlink-plugged-in.jpg" alt="ST-Link plugged into the computer, light on" width="380"> |
| The whole hookup, dryer open and unplugged from the wall. | Plug the ST-Link into the PC **last**. Its light comes on. |

**No-solder trick:** push a 5-pin header strip into J25, tilted slightly so the pins press against the sides of the holes, then push the wires onto the pins. The pins only need to stay put for about 30 seconds at a time. If one slips, nothing breaks: re-seat it and run that step again. Plug the ST-Link into the PC **last**.

## Steps 2–4: Test, back up, flash

> [!CAUTION]
> # NO 5V
>
> Every step that connects (2, 3, 4, 5) shows the red **NO 5V** warning first and waits for you to type **3.3**. Step 2 also asks for your multimeter reading of the ST-Link's 3.3V pin and stops if it's above 3.6 V.

Steps 4 and 5 show a second red warning just before they write: **ABOUT TO OVERWRITE THE DRYER'S FIRMWARE**. Type <kbd>1</kbd> at that one.

### Step 2: Test the connection

Press <kbd>2</kbd> (Test connection). It only looks and changes nothing. You want **[OK] CONNECTED**.

If it says it *can't see the ST-Link*: try another USB port, then run `third_party\zadig\zadig-2.9.exe` (Zadig, included unmodified). In Zadig, open *Options → List All Devices*, choose **STM32 STLink** (not your mouse or keyboard), check that it says **WinUSB**, and click *Install/Replace Driver*. Replug the stick and run step 2 again.

If it says it *can't reach the dryer's chip*, it's a wire: re-seat the pins, check DIO and CLK aren't swapped, and check 3.3V is on the square pad.

### Step 3: Back up and check

Press <kbd>3</kbd> (Back up + check). It reads your dryer's firmware, saves it, and checks it.

| Ends with | Meaning |
| --- | --- |
| **PERFECT MATCH / SAME FACTORY FIRMWARE** | Your dryer runs the known factory code. Go to step 4. (Saved settings may differ; that's normal and they're kept.) |
| Already has the 90 C mod | The original mod or an older kit is on it. Step 4 puts on this version. |
| **STOP … different version** | Different program code. Don't flash. Send the screenshot and the report from step 6. |

Your untouched original is saved as `backups\<board id>\MY_FACTORY_BACKUP.bin` and is never overwritten. Keep a copy somewhere safe.

### Step 4: Flash the mod

Press <kbd>4</kbd> (Flash the mod). Each chamber gets its own temperature correction, starting from `tools\per_chamber_calibration.txt` (values measured on the developer's dryer, or your own from step 7), with on-screen calibration built in so you can fine-tune on the dryer later. At *Heat level*, press <kbd>Enter</kbd> for **Original Recipe (90 °C)**, the default. Crispy (95 °C) and Extra Crispy (100 °C) are tested on the developer's dryer; for your first runs at those levels, use a thermocouple and stay nearby (see [KNOWN ISSUES.pdf](KNOWN%20ISSUES.pdf)). At the red overwrite warning (**ABOUT TO OVERWRITE THE DRYER'S FIRMWARE**), type <kbd>1</kbd> and press <kbd>Enter</kbd>. Hold the wires steady for 10–20 seconds. You want **[OK] SUCCESS – Original Recipe (90 C) IS ON THE DRYER AND VERIFIED** (or the heat level you chose). Step 4 then asks how you'll **calibrate your own dryer**: <kbd>1</kbd> on the dryer itself with its buttons (no re-flash, see [ON-SCREEN CALIBRATION.pdf](ON-SCREEN%20CALIBRATION.pdf)), <kbd>2</kbd> thermocouple readings at 40, 55, 70, 85 and 100 °C entered in step 7, then step 4 again, or <kbd>3</kbd> later. Until you calibrate, the display can be a few degrees off, because the starting values come from another dryer.

Then unplug the ST-Link, remove the wires and header, **count your pins**, close the case, and put the feet back. Clean the old glue off with rubbing alcohol first; if the original tape is damaged, use **3M 300LSE** double-sided tape.

## Heater test (about an hour per chamber)

On some dryers a heater switches itself off for a minute at high heat. The dryer notices that by itself and stays under that temperature from then on. The heater test finds it in one go, before you dry anything:

1. Chamber empty, lid closed, both chambers off, and cooled to under 50 °C.
2. Select the chamber. Hold <kbd>UP</kbd> and <kbd>DOWN</kbd> for 2 seconds until **CAL** blinks, then press <kbd>DOWN</kbd>: **tESt** blinks. Press <kbd>SET</kbd> twice, no more than 5 seconds apart.
3. The chamber heats to the kit's heat level and stays there for 20 minutes. Any key stops the test. Stay nearby.
4. It ends by itself and the chamber turns off. **PASS**: it holds the heat level. **HoLd** and two digits: the most it holds, in °C. **no End**: not finished in 2.5 hours. A key clears the message.

[HEATER TEST.pdf](HEATER%20TEST.pdf) has the details and what each word on the screen means.

## An E code stops only its own chamber

The dryer checks each chamber separately for E1 to E5. With this kit only the chamber with the fault stops, and the other one keeps running. **L E1** means E1 in the left chamber, **r E1** in the right one. It blinks whichever chamber is selected. The fan of the stopped chamber runs on for 2 minutes. Both chambers still stop when both have a fault, or when a heater stays hot with its power off.

E1, E2 and E3 stay until you unplug the dryer. E4 and E5 go away when the sensor reads again; then press a key and start the chamber yourself. Find the cause before you use that chamber again.

## Flashing several boards

Each board's files are kept apart automatically. Steps 2–5 read the chip's factory-programmed unique ID and use the folder `backups\<board id>`. Step 3 asks for an optional label, such as "left bench" or "dryer 2". `backups\BOARDS.csv` lists every board. Steps 4 and 5 refuse a board that hasn't been backed up on this computer, so one board's backup can never be restored onto another. Finish steps 3 and 4 for one board before connecting the next.

## Filament presets

The kit sets the dryer's 9 presets from manufacturer drying data (Polymaker, Bambu Lab and Prusa, with Overture and Siraya Tech for comparison), taking the middle value and then going 5 °C lower. A preset sets the starting temperature only; adjust temperature and time with the buttons as usual. Full method and sources: [FILAMENT PRESETS.pdf](FILAMENT%20PRESETS.pdf).

| Preset | Factory | Kit | Time | Keep below |
| --- | --- | --- | --- | --- |
| PLA | 50 °C | 50 °C | 6 h | 30 % RH |
| ABS | 75 °C | **70 °C** | 7 h | 20 % RH |
| PETG | 65 °C | **60 °C** | 6 h | 20 % RH |
| PET | 75 °C | 75 °C | 8 h | 20 % RH |
| PC | 75 °C | 75 °C | 6 h | 20 % RH |
| ASA | 75 °C | 75 °C | 7 h | 20 % RH |
| PA | 75 °C | 75 °C | 10 h | 20 % RH + desiccant |
| PA-CF | 75 °C | **85 °C** | 10 h | 20 % RH + desiccant |
| TPU | 60 °C | **65 °C** | 8 h | 20 % RH |

Check the spool can take 85 °C before using PA-CF: some plastic spools soften from about 80 °C, and cardboard holds up better. The filament's own label or TDS wins if it differs.

## Test plan

Record the display with your phone (time-lapse is fine) and stay nearby for the first hour of each 90 °C run.

| # | Run | Why |
| --- | --- | --- |
| 1 | Right chamber, 50 °C, 1 h | Where E2 appeared in early testing (with a high calibration offset). The key test. |
| 2 | Left chamber, 50 °C, 1 h | Baseline |
| 3 | Right chamber, 90 °C, 2 h | Full temperature |
| 4 | Left chamber, 90 °C, 2 h | Full temperature |
| 5 | Both chambers, 90 °C, 1 h | Both heaters at once |
| 6 | Each chamber, 40 °C, 30 min | The new minimum setting. Tells us whether 40 °C trips E2 on other dryers. |
| 7 | Step through all 9 presets on each side | Each should show the temperature in the presets table; then adjust with the buttons. |

**Optional, but very useful: measure your own calibration.** If you have a thermocouple, push it through the filament feed hole and fix its tip **where the filament sits**: in open air in the middle of the chamber, in line with the spool hub, halfway between the hub and the spool's outer edge, at 12 o'clock, touching nothing. Near the vents the air can be several degrees hotter or cooler, so readings there don't tell you what the filament gets. For each chamber, set 40, 55, 70, 85 and 100 °C in turn (95 if you flashed Crispy, 90 for Original Recipe; a two-probe meter does both chambers at once), wait until the thermocouple is steady at each (12–20 minutes), and note the display and thermocouple readings. [CALIBRATION - DMM and K-type method](CALIBRATION%20-%20DMM%20and%20K-type%20method.md) walks through it with a cheap multimeter: probe check, printable worksheet, and the math by hand or spreadsheet. Put the readings in `tools\calibration_points.csv` with step 7 (Calibration helper), then run step 4 again: your values become the starting values, and any on-screen points are cleared because they were corrections to the old ones. Take these readings with no on-screen points saved. Please include the readings in your report: they show whether other dryers differ the way the test unit does.

| <img src="photos/11-probe-feed-hole.jpg" alt="Thermocouple wire entering through the filament feed hole" width="270"> | <img src="photos/13-rear-feed-hole.jpg" alt="Back of the dryer below the lid hinge with the rear feed-hole rubber plugs pulled out" width="270"> | <img src="photos/12-probe-at-spool.jpg" alt="Thermocouple tip held in the air beside a cardboard spool" width="270"> |
| --- | --- | --- |
| The thermocouple goes in through the filament feed hole; the lid stays closed. | Alternative: the rear filament feed hole, below the lid hinge. Pull out its rubber plug to feed the thermocouple in from the back. | Probe tip at the spool: in open air at 12 o'clock, halfway between hub and outer edge. |

**The display lags:** the dryer's sensor responds more slowly than a bare thermocouple, so during warm-up the air overshoots and the display catches up later. Only use readings taken once the thermocouple has been steady for a few minutes (less than 0.3 °C change in 2 minutes).

**Watch at 90 °C:** the firmware aims its reading 2 °C below the setting and shows the reading + 2, so at 90 °C the reading has to reach about 88 °C. If it stays more than 5 °C short, the firmware's lid-open detection may stop the chamber. Note how far the display gets if it stalls.

**The display leans toward the setting while heating:** it shows only part of the difference between the reading and the target, so it usually just shows the setting. Judge how close a chamber really is with the thermocouple, not the display.

**Normal:** clicking near the heater (it cycles around 115–120 °C at the element), and a back panel hotter than the front.

**Unplug it:** burning smell, case warping, or any error. Note the error code, **which side of the display** it appears on, the temperature shown, and the time into the run.

## Step 6: Report back

Run step 6 (Make test report). It writes `TEST REPORT.txt` with the kit version, backup check, flash log and firmware checksums filled in. It doesn't include your firmware files or personal paths. Fill in what you saw, then post it on [Faux Pi on GitHub](https://github.com/OzarkVigilanceCommittee/Faux-Pi/issues/new/choose): **New issue › Test report**, and drag `TEST REPORT.txt` and any photos or clips into the form (a free GitHub account is needed). No account? Send it to whoever gave you this kit. Never attach anything from the `backups` folder: that is your dryer's own firmware.

## If something goes wrong

| What you see | Do this |
| --- | --- |
| "folder … has a SPACE" | Move the kit folder to `C:\FauxPi-Beta` and run the step again. This only happens if your PC has short file names turned off. |
| Setup can't install Python | Install Python 3.12 from python.org (check "Add python.exe to PATH") and run Setup again. |
| "can't see the ST-Link" | Another USB port, then Zadig (step 2). |
| "can't reach the dryer's chip" / "Get IDCODE error" | Re-seat the pins, check DIO/CLK aren't swapped, check 3.3V is on the square pad and GND is connected. With a multimeter: about 3.3 V between VCC and GND on the board. Try a USB port on the computer itself, not a hub. |
| Message about ST-Link firmware too old | Update the stick with ST's free ST-Link upgrade tool, then retry. |
| Step 4 ends in **[X]** | Re-seat the wires and run it again. A failed flash can't break the dryer; step 5 puts the factory program back. |
| E2 (the manual calls it a PTC/heater error) or another error during a test | Unplug it. Note which side of the display shows it. Run step 5 to go back to factory, then send the report and photos. |

## How to undo

Wire it up and run step 5 (Restore factory firmware). Choose <kbd>1</kbd> to put back **your own factory backup** from step 3. The kit contains no firmware of its own: if a dryer arrived already modded, step 3 undoes the mod, checks the result against the factory checksum and saves that as the backup. It takes about a minute and returns the dryer to 75 °C max.

## Credits and the original mod

This kit was inspired by Alexey Verhogladov's original 90 °C mod, which first showed the limit could be raised. It's a separate project with its own flasher, checks and patch set, and it contains no firmware: it only edits the copy read from your own dryer. If a dryer already has the original mod, step 3 recognizes it and step 4 replaces it with this kit's version. Main differences: per-chamber calibration instead of one shared offset (the beta no longer offers a single offset), a choice of heat levels, three right-chamber-only changes left at factory so both chambers run the same code, the heater-fault threshold lowered to 35 °C, a 40 °C minimum instead of 1 °C, and curated presets.

Full details, with addresses: [docs\WHAT THIS KIT CHANGES.pdf](docs/WHAT%20THIS%20KIT%20CHANGES.pdf).

Faux Pi by OzarkVigilanceCommittee · © 2026 OzarkVigilanceCommittee · Code: MIT license (LICENSE.txt) · Documents and photos: CC BY 4.0 (LICENSE-DOCS.txt) · Credit and use of the name: NOTICE.txt · Inspired by the original 90 °C mod by Alexey Verhogladov, github.com/verhogladov/creality-dryer-flasher · Uses pyOCD (Apache-2.0) · Includes Zadig 2.9 by Pete Batard in third_party\zadig (a separate GPL-3.0 program, with its source; not covered by the kit's MIT license) · Not affiliated with or endorsed by Creality.
