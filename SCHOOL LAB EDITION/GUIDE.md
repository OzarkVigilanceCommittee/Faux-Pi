<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../branding/lockups/faux-pi-horizontal-for-dark-backgrounds.svg">
  <img src="../branding/lockups/faux-pi-horizontal-for-light-backgrounds.svg" alt="Faux Pi: Same Pi, Hotter Oven" width="380">
</picture>

# Faux Pi V8.15.1(b): 90 °C mod for the Creality Space Pi X4 Lite

Kit version V8.15.1(b) · 2026-12-27 · **School lab edition** of the guide. The menu script (`Faux Pi.bat`) is in the main kit folder, one level up from this one.

The Creality Space Pi X4 Lite filament dryer normally stops at 75 °C. This kit changes the program inside the dryer so it can go up to **90 °C** (and down to 40 °C). It also gives each of the two chambers its own temperature correction, and updates the 9 filament presets. You connect a small USB programmer to the dryer's circuit board, and the kit's scripts do the rest. Each script tells you what to check, then ends with a clear **[OK]** or **[X]**.

[Words](#words-youll-see) · [What you need](#what-you-need) · [Safety](#safety-rules) · [1 Setup](#step-1-setup-once-about-5-minutes-dryer-not-needed) · [Wiring](#open-the-dryer-and-connect-the-wires) · [2–4 Flash](#steps-24-test-back-up-flash) · [Close up](#close-up) · [Test](#test-runs) · [6 Report](#step-6-report-back) · [Problems](#if-something-goes-wrong) · [5 Undo](#step-5-how-to-undo)

> [!CAUTION]
> **Stop: Read This Before You Connect Anything**
>
> # NO 5V
>
> **Never connect the ST-Link's 5V pin.** 5 V on the dryer's 3.3 V pin **destroys the dryer's chip**, instantly and for good. A dead chip can't be restored or reflashed.
>
> On most ST-Links the 3.3V and 5V pins sit **side by side**, and some clone ST-Links put out too much on the 3.3V pin itself (a tester measured 4.7 V). So **measure your ST-Link's 3.3V pin with a multimeter before it touches the dryer**: it must read 3.0–3.6 V. The kit asks for that reading before it connects to the dryer.

> [!WARNING]
> **Before You Start**
>
> Changing the dryer's program voids its warranty. The kit saves the dryer's original program first and can always put it back. Flashing can't break the dryer: if a flash fails or stops partway, run the step again, and the kit's undo step puts the factory program back. Wiring can: 5 V on the 3.3 V pin destroys the chip for good (see NO 5V). The kit only works on the **Space Pi X4 Lite, model DB-06**, and refuses to continue if it finds anything else.
>
> **In a school lab:** show your teacher the safety rules and the wiring table below, and have them look at your wiring before you plug the programmer into the computer.

> [!WARNING]
> **Protect the Spool and Filament**
>
> A setting that's too hot can soften or bend a plastic spool and damage the filament on it. Always use the drying temperature on the filament's label, not the dryer's highest setting. Many clear plastic spools are polystyrene, which softens around 90–100 °C. The air coming out of the heater is even hotter than the setting: on the developer's dryer it measured about 102 °C at a 90 °C setting. For hot runs, use a cardboard spool and check it after the first hour.

## Words you'll see

- **Firmware:** The program stored inside the dryer's chip. It reads the buttons and sensors and switches the heaters.
- **Flash / flashing:** Writing new firmware into the chip. "Flash memory" is the chip's storage.
- **Backup:** A copy of the dryer's firmware saved on your computer, so it can always be put back.
- **ST-Link:** A small USB programmer (usually a blue stick with a metal cover). It talks to the chip through 4 wires. The method it uses is called SWD.
- **J25:** The name printed on the board next to the row of 5 small holes where the wires go. "Header" means a row of pins or holes like this.
- **Jumper wire:** A short wire with a plug on each end. *Female* ends are sockets that slide onto pins; *male* ends are pins.
- **Chamber:** The dryer has two: left and right. Each has its own heater and sensor.
- **Calibration:** A correction that makes the dryer's temperature reading match the real temperature.
- **Thermocouple, multimeter:** A thermocouple is a temperature probe made of two joined wires (a "K-type" is the common kind). Many multimeters can read one. You only need these for the optional measuring and calibration.
- **E2:** An error code the dryer shows when it thinks a heater isn't working. The manual calls it a PTC error.

## What you need

- [ ] A Windows, Linux or macOS computer with internet (internet is only needed for setup). Linux and macOS: see [below](#on-linux-or-macos).
- [ ] An **ST-Link V2** USB programmer. The cheap blue copies work.
- [ ] **4 female-to-female jumper wires**.
- [ ] A **strip of 5 male header pins** (2.54 mm spacing) to push into the board's holes, so you don't have to solder. Male-to-female jumpers also work.
- [ ] A Phillips screwdriver, a hair dryer, and rubbing alcohol (to take the rubber feet off and clean them).
- [ ] Your phone, to take photos and record the display during test runs.
- [ ] **A multimeter** (any cheap one with DC volts). **Required:** you measure the ST-Link's 3.3V pin before it touches the dryer. One with a K-type thermocouple input also helps with the test runs.

<img src="../photos/01-model-label.jpg" alt="Dryer rating label: Creality Space Pi X4L, model DB-06" width="420">

Check the label on the back of the dryer: **Creality Space Pi X4L, model DB-06** (normal range 45–75 °C). This kit is only for this model.

## Safety rules

1. **The dryer's power cord stays unplugged from the wall** the whole time the case is open or wires are attached. The board has parts connected to wall power (the green screw terminals). The ST-Link gives the chip all the power it needs.
2. **NEVER connect the ST-Link's 5V pin.** The chip runs on 3.3 volts; 5 volts **destroys it**, for good. Use only the pin marked **3.3V**, and **measure that pin with a multimeter before it touches the dryer** (3.0–3.6 V): some cheap copies put out far more. See [how](#measure).
3. The dryer's display stays dark while you work. That's normal.
4. If a window says **[X]** or **STOP**, stop there. Take a screenshot and send it to whoever gave you the kit (or show your teacher). Don't try other things.
5. Before closing the case, **count the pins and wires you used**. Nothing metal may be left inside.

## Step 1: Setup (once, about 5 minutes, dryer not needed)

1. Unzip the kit onto the computer itself, for example the Desktop, not a network drive or a shared school folder. (Right-click the zip → *Extract All*. If the zip's *Properties* window shows an *Unblock* box, check it first.)

2. Open the kit folder and double-click `Faux Pi.bat`. A menu opens; press <kbd>1</kbd> (Setup). Come back to this menu for every step: it shows what's done so far. If a step ends with **[X]**, fix what it says, then press <kbd>R</kbd> to try that step again. If a blue "Windows protected your PC" box appears, click *More info*, then *Run anyway*.

3. Wait. It installs the tools it needs into the kit folder (Python and pyOCD, the program that talks to the ST-Link) and tests them. You want **[OK] SETUP COMPLETE**.

School computers sometimes block installs. If Setup can't install Python, ask your IT staff to install Python 3.12 from python.org with "Add python.exe to PATH" checked, then run Setup again. Nothing touches the dryer in this step.

### On Linux or macOS?

Use `fauxpi.sh` instead of the .bat files. Open a terminal in the kit folder and type `bash fauxpi.sh`. Its menu has the same steps (setup, test, backup, flash, restore, report, calibrate) and the same checks. You need Python 3.8–3.13 with venv (Debian/Ubuntu: `sudo apt install python3-venv`). Setup offers a one-time USB permission rule so the ST-Link works without sudo. Everywhere this guide names a .bat step, use the matching menu item.

## Open the dryer and connect the wires

1. **Unplug the dryer from the wall** and take out any filament.
2. Turn it over. Warm each rubber foot strip with a hair dryer for about 30 seconds, then peel it off slowly. Stick the feet onto a piece of tape so they stay clean.
3. Remove the 4 screws that were under the feet. Lift the bottom until you can see the circuit board (it says `Dryer_Pro_V14`). Don't unplug any of its cables.
4. Find **J25**: a row of 5 holes near the label FAN1. With the **square** VCC hole on the right, the labels read, left to right, **RST · GND · CLK · DIO · VCC**. (The 3-hole row labeled TX RX GND, called J26, is not for the ST-Link: leave it empty. It's an optional port for logs and updates, see [J26 GUIDE.pdf](../J26%20GUIDE.pdf).)

| <img src="../photos/02-rubber-feet.jpg" alt="Bottom of the dryer with its two rubber feet strips" width="380"> | <img src="../photos/03-case-screws.jpg" alt="Bottom of the dryer with the feet removed, showing 4 screws" width="380"> |
| --- | --- |
| The bottom of the dryer. The two rubber strips hide the screws. | Feet removed: the 4 case screws. |
| <img src="../photos/04-board-overview.jpg" alt="The control board in place inside the dryer" width="380"> | <img src="../photos/05-board-closeup.jpg" alt="Close-up of the Dryer_Pro_V14 board" width="380"> |
| The board inside. Leave all its cables plugged in. | The board, `Dryer_Pro_V14`. The green screw terminals on the left carry wall power when the dryer is plugged in. Another reason it stays unplugged. |

<img src="../photos/06-j25-header.jpg" alt="J25 header: five holes, left to right RST GND CLK DIO VCC (square pad)" width="520">

**J25**, left to right: RST · GND · CLK · DIO · VCC. The **square** hole on the right is VCC.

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

5. Push the 5-pin header strip into J25. Tilt it slightly so the pins press against the sides of the holes and stay put. (No soldering needed. If a pin slips later, nothing breaks: push it back and run that step again.)
6. Connect 4 jumper wires as in the table below. The ST-Link has a small pin chart printed on it: go by the **names** on that chart, not by wire color.

| ST-Link pin name (on its chart) | Usual pin number on blue sticks | Connect to J25 |
| --- | --- | --- |
| 3.3V | 8 (or 7) | **VCC** (the square hole) |
| SWDIO | 4 | **DIO** |
| SWCLK | 2 | **CLK** |
| GND | 6 (or 5) | **GND** |
| RST | 1 | nothing |
| 5.0V | 9, 10 | <img src="../photos/nothing-ever.svg" alt="NOTHING, EVER" width="130"> |

| <img src="../photos/07-wires-on-board.jpg" alt="Four jumper wires on J25" width="380"> | <img src="../photos/08-wires-on-stlink.jpg" alt="Jumper wires on the ST-Link header, with its pin chart" width="380"> |
| --- | --- |
| Wires on J25. In these photos **black = GND, green = CLK, white = DIO, red = VCC**. Your colors may be different. | The ST-Link end. The 3.3V pins are right next to the 5.0V pins, so check the VCC wire is on **3.3V**. |
| <img src="../photos/09-board-to-stlink.jpg" alt="Wires running from the opened dryer to the ST-Link" width="380"> | <img src="../photos/10-stlink-plugged-in.jpg" alt="ST-Link plugged into the computer, light on" width="380"> |
| Everything connected. The dryer is open and unplugged from the wall. | Plug the ST-Link into the computer **last**. Its light comes on. |

7. **Check before you plug in:** dryer unplugged from the wall · 4 wires only · nothing on RST · **NOTHING ON 5V** · VCC on the square hole · the ST-Link's 3.3V pin measured 3.0–3.6 V. (In a school lab, this is the moment to ask your teacher to look.)
8. Plug the ST-Link into the computer.

## Steps 2–4: test, back up, flash

> [!CAUTION]
> # NO 5V
>
> Every step that connects (2, 3, 4, 5) shows the red **NO 5V** warning first and waits for you to type **3.3**. Step 2 also asks for your multimeter reading of the ST-Link's 3.3V pin and stops if it's above 3.6 V.

Steps 4 and 5 show a second red warning just before they write: **ABOUT TO OVERWRITE THE DRYER'S FIRMWARE**. Type <kbd>1</kbd> at that one.

### Step 2: Test the connection

In the menu, press <kbd>2</kbd> (Test connection). It only looks; it changes nothing. You want **[OK] CONNECTED**.

*Says it can't see the ST-Link?* Try another USB port. If that doesn't help, open the main kit folder, then the folders `third_party` → `zadig`, and double-click `zadig-2.9.exe` (a free program called Zadig, included unchanged): open *Options → List All Devices*, pick **STM32 STLink** from the list (not your mouse or keyboard), make sure the box on the right says **WinUSB**, and click *Install/Replace Driver*. Unplug the stick, plug it back in, and run step 2 again.

*Says it can't reach the dryer's chip?* That's a wire. Push the pins back in, check DIO and CLK aren't swapped, and check VCC is on the square hole.

### Step 3: Back up and check

In the menu, press <kbd>3</kbd> (Back up + check). It copies the dryer's firmware to the computer and checks it. Keep the wires still while it runs (a few seconds). It ends with one of these:

| It says | What it means |
| --- | --- |
| **PERFECT MATCH or SAME FACTORY FIRMWARE** | The dryer has the normal factory program. Go on to step 4. (Its saved settings may differ from other dryers; that's normal, and they're kept.) |
| Already has the 90 C mod | Someone already modded it. Step 4 replaces that with this version. |
| **STOP … different version** | The dryer has a program this kit doesn't know. Don't go on. Send the screenshot and the step 6 report. |

The backup is saved in the kit folder as `backups\<board id>\MY_FACTORY_BACKUP.bin` and is never overwritten. Copy it somewhere safe too (a USB stick or cloud folder).

### Step 4: Flash the mod

In the menu, press <kbd>4</kbd> (Flash the mod). Each chamber gets its own temperature correction, starting from `tools\per_chamber_calibration.txt` (values measured on the developer's dryer, or your own from step 7). On-screen calibration is built in too, so you can fine-tune each chamber with the dryer's buttons later. It asks for the *heat level*. Press <kbd>Enter</kbd> for **Original Recipe (90 °C)**. (Crispy 95 °C and Extra Crispy 100 °C run hotter and aren't for a school lab.) Then the red overwrite warning appears (**ABOUT TO OVERWRITE THE DRYER'S FIRMWARE**). Type <kbd>1</kbd> and press <kbd>Enter</kbd>. Hold the wires still for 10–20 seconds. You want **[OK] SUCCESS – Original Recipe (90 C) IS ON THE DRYER AND VERIFIED**. ("Verified" means the kit read everything back and checked every byte.) Then it asks how you'll calibrate this dryer: <kbd>1</kbd> with the dryer's own buttons, <kbd>2</kbd> with thermocouple readings and step 7, or <kbd>3</kbd> later. If you're not sure, press <kbd>3</kbd> and ask your teacher; the dryer works either way, but its display may be a few degrees off until it's calibrated.

### Close up

1. Unplug the ST-Link from the computer. Remove the wires and the header strip.
2. **Count the pins and wires**: everything you put in must be back out.
3. Close the case and put the 4 screws back.
4. Clean the old glue off the feet channels with rubbing alcohol and press the feet back on. If a foot's sticky tape is torn, use **3M 300LSE** double-sided tape (it's made to stick to this kind of plastic).

## Doing several dryers

The kit keeps every board's files apart by itself. Each chip has a unique ID number built in at the factory, and steps 2–5 use it to pick the folder `backups\<board id>`. Step 3 lets you type a label, such as "left bench" or "dryer 2". `backups\BOARDS.csv` lists every board. Steps 4 and 5 refuse a board that hasn't been backed up on this computer, so one dryer's backup can never end up on another. Finish steps 3 and 4 on one dryer before connecting the next.

## Filament presets

The kit sets the 9 presets from the filament makers' own drying advice (Polymaker, Bambu Lab and Prusa, compared with Overture and Siraya Tech): the middle value, then 5 °C lower to be gentle. A preset only sets the starting temperature; you can still change temperature and time with the buttons. "Keep below" is the humidity (RH, relative humidity) the filament should be stored under. Details and sources: [FILAMENT PRESETS.pdf](FILAMENT%20PRESETS.pdf).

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

Check the spool can take 85 °C before using PA-CF (some plastic spools soften from about 80 °C; cardboard holds up better). If the filament's own label says something different, follow the label.

## Test runs

Plug the dryer back into the wall and try these. Record the display with your phone (time-lapse is fine), and stay nearby for the first hour of each 90 °C run.

| # | Run | Why |
| --- | --- | --- |
| 1 | Right chamber, 50 °C, 1 hour | Where the E2 error appeared in early testing. The most important test. |
| 2 | Left chamber, 50 °C, 1 hour | For comparison |
| 3 | Right chamber, 90 °C, 2 hours | Full temperature |
| 4 | Left chamber, 90 °C, 2 hours | Full temperature |
| 5 | Both chambers, 90 °C, 1 hour | Both heaters at once |
| 6 | Each chamber, 40 °C, 30 minutes | The new lowest setting. Shows whether 40 °C causes E2 on other dryers. |
| 7 | Step through all 9 presets on each side | Each should show the temperature in the presets table. |

**Normal:** clicking near the heater (the heater element itself runs at about 115–120 °C), the back panel feeling warmer than the front.

**Unplug it if you see:** a burning smell, the case bending, or any error code. Write down the code, **which side of the display** it was on, the temperature shown and how long the run had been going.

### Optional: measure the real temperature

If you have a thermocouple, you can check how accurate the dryer is, and your numbers help improve the kit.

1. Push the thermocouple wire in through the chamber's filament feed hole (front, or the rear one under the lid hinge after pulling out its rubber plug). Keep the lid closed.
2. Fix the tip **where the filament sits**: in open air, in line with the spool's center, halfway between the center and the outer edge, at the top (12 o'clock), touching nothing. Tape the wire so the tip can't move. (Near the air vents it can be several degrees hotter or cooler, which doesn't tell you what the filament gets.)
3. Keep the meter outside the dryer, at room temperature.
4. Set a temperature and wait until the meter is **steady**: changing by less than 0.3 °C in 2 minutes. This usually takes 12–20 minutes. The dryer's own sensor reacts more slowly than the thermocouple, so the air overshoots during warm-up and the display catches up later. Only use steady readings.
5. Write down the display and the meter reading. Try 40, 55, 70, 85 and 90 °C (90 is the top for Original Recipe).

| <img src="../photos/11-probe-feed-hole.jpg" alt="Thermocouple wire entering through the filament feed hole" width="270"> | <img src="../photos/13-rear-feed-hole.jpg" alt="Back of the dryer below the lid hinge with the rear feed-hole rubber plugs pulled out" width="270"> | <img src="../photos/12-probe-at-spool.jpg" alt="Thermocouple tip held in the air beside a cardboard spool" width="270"> |
| --- | --- | --- |
| The thermocouple goes in through the filament feed hole; the lid stays closed. | The rear feed hole, below the lid hinge, with its rubber plug pulled out. | Probe tip at the spool: in open air at 12 o'clock, halfway between the center and the outer edge. |

To turn these readings into a better calibration, either use the **on-screen calibration** that every step 4 flash includes (see [ON-SCREEN CALIBRATION.pdf](ON-SCREEN%20CALIBRATION.pdf)), or work out your own values for each chamber (next section) and flash them by running step 4 again. [CALIBRATION - DMM and K-type method](CALIBRATION%20-%20DMM%20and%20K-type%20method.md) has the full method and a worksheet.

While a chamber is heating, the dryer's display leans toward the setting: it shows only part of the difference between its reading and the target. Use the thermocouple, not the display, to judge how close the chamber really is. If a chamber can't get within 5 °C of 90, the dryer's lid-open check may stop it: note how far it got.

### The math: turning your readings into corrections

Step 7 does all of this for you. This section shows what it calculates, so you can check its answer or do it by hand. You need a calculator and the readings you just took.

**The idea.** Each chamber's sensor is a little off, and by a different amount at different temperatures. The kit fixes this with a straight line for each chamber: **real temperature = a × S + b**. Here **S** is the dryer's own uncorrected reading, and **a** (the slope) and **b** (where the line starts) are the two numbers you work out.

1. **Correct the thermocouple first.** Cheap thermocouples are off by a degree or two. Section 3 of [CALIBRATION - DMM and K-type method](CALIBRATION%20-%20DMM%20and%20K-type%20method.md) shows how to check yours in ice water and boiling water, and how to correct each reading. Call each corrected reading **T**.

2. **Turn each display reading into S.** The display already includes the correction now on the dryer, so take it back out. Use the two numbers for that chamber in `tools\per_chamber_calibration.txt`:

   ```text
   S = (display + offset) ÷ scale − 50
   ```

   Example, left chamber with the kit's values (scale 1.1122, offset 59.37), display 50: S = (50 + 59.37) ÷ 1.1122 − 50 = **48.34**.

3. **Find the line of best fit** through your (S, T) points. This is the "least squares" line from statistics: the straight line closest to all the points.

   1. Average all the S values: **S̄**. Average all the T values: **T̄**.
   2. For each row: dS = S − S̄ and dT = T − T̄, then dS × dT and dS × dS.
   3. Add up the dS × dT column and the dS × dS column.
   4. `a = total(dS × dT) ÷ total(dS × dS)` and `b = T̄ − a × S̄`

4. **Turn a and b into the kit's two numbers:**

   ```text
   scale = a     offset = 50 × a − b
   ```

**Worked example** (the test unit's left chamber, six points, S already worked out):

| S | T | dS = S − 60.17 | dT = T − 57.40 | dS × dT | dS × dS |
| --- | --- | --- | --- | --- | --- |
| 36 | 33.5 | −24.17 | −23.90 | 577.66 | 584.19 |
| 46 | 42.7 | −14.17 | −14.70 | 208.30 | 200.79 |
| 56 | 53.8 | −4.17 | −3.60 | 15.01 | 17.39 |
| 66 | 63.7 | 5.83 | 6.30 | 36.73 | 33.99 |
| 76 | 72.5 | 15.83 | 15.10 | 239.03 | 250.59 |
| 81 | 78.2 | 20.83 | 20.80 | 433.26 | 433.89 |
| **S̄ = 60.17** | **T̄ = 57.40** | **totals** |  | **1509.99** | **1520.84** |

a = 1509.99 ÷ 1520.84 = **0.9929**, b = 57.40 − 0.9929 × 60.17 = **−2.34**, so scale = **0.9929** and offset = 50 × 0.9929 − (−2.34) = **51.98**.

**Check your answer:** put one of your S values back into a × S + b. You should get close to the T you measured for it, usually within about a degree. If one row is far off, look for a typo or a reading taken before the chamber was steady. Scale should come out between about 0.9 and 1.2. If it doesn't, something went wrong.

**Putting the numbers on the dryer:** run step 7 (Calibration helper) from the menu. Notepad opens a list; write one line per reading: L or R, the display, `PC`, and your corrected reading T (for example `L,50,PC,48.9`). Save and close Notepad. Step 7 does the same math, shows scale and offset for each chamber to compare with yours, and saves them. Then run **step 4** again: press <kbd>Enter</kbd> at the heat level for Original Recipe, and type <kbd>1</kbd> at the overwrite warning. That makes two flashes in all: one with the starting values to measure, and one with your own values.

## Step 6: report back

In the menu, press <kbd>6</kbd> (Make test report). It creates `TEST REPORT.txt` with the kit version, backup check, flash history and firmware checksums already filled in. It doesn't include your firmware files or your computer's folder names. Fill in what you saw and send it, with any photos or videos, to whoever gave you the kit. With a GitHub account (your teacher's is fine), you can also post it on [Faux Pi on GitHub](https://github.com/OzarkVigilanceCommittee/Faux-Pi/issues/new/choose): **New issue › Test report**. Never attach anything from the `backups` folder.

## If something goes wrong

| What you see | What to do |
| --- | --- |
| "folder … has a SPACE" | Move the kit folder to `C:\FauxPi-Beta` and run the step again. |
| Setup can't install Python | Install Python 3.12 from python.org (check "Add python.exe to PATH"), or ask IT, then run Setup again. |
| "can't see the ST-Link" | Another USB port, then the Zadig fix in step 2. |
| "can't reach the dryer's chip" / "Get IDCODE error" | Push the pins back in; check DIO/CLK aren't swapped, VCC is on the square hole and GND is connected. Ask your teacher to measure about 3.3 V between VCC and GND on the board with a multimeter. |
| A message saying the ST-Link's firmware is too old | Update the stick with ST's free "ST-Link upgrade" tool, then try again. |
| Step 4 ends in **[X]** | Push the wires back in and run step 4 again. This can't break the dryer. |
| E2 or another error code during a test | Unplug the dryer. Note which side of the display showed it. Run step 5 to go back to factory, then send the report and photos. |

## Step 5: how to undo

Open the dryer and connect the wires as before, then press <kbd>5</kbd> (Restore factory firmware) in the menu and choose <kbd>1</kbd>. It puts back **your own backup** from step 3 (about a minute), and the dryer is back to 75 °C maximum. The kit contains no firmware of its own. If a dryer arrived already modded, step 3 undoes the mod, checks the result against the factory version and saves that as the backup.

## Credits

This kit was inspired by Alexey Verhogladov's original 90 °C mod, which first showed the limit could be raised. It's a separate project with its own tools, checks and changes, and it contains no firmware: it only edits the copy read from your own dryer. If a dryer already has the original mod, step 3 recognizes it and step 4 replaces it. Every change, with addresses: [docs\WHAT THIS KIT CHANGES.pdf](../docs/WHAT%20THIS%20KIT%20CHANGES.pdf).

Faux Pi by OzarkVigilanceCommittee · © 2026 OzarkVigilanceCommittee · Code: MIT license (LICENSE.txt) · Documents and photos: CC BY 4.0 (LICENSE-DOCS.txt) · Credit and use of the name: NOTICE.txt · Inspired by the original 90 °C mod by Alexey Verhogladov, github.com/verhogladov/creality-dryer-flasher · Uses pyOCD (Apache-2.0) · Includes Zadig 2.9 by Pete Batard in third_party\zadig (a separate GPL-3.0 program, with its source; not covered by the kit's MIT license) · Not affiliated with or endorsed by Creality.
