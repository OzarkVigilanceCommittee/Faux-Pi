# Faux Pi FAQ: as Mild or as Wild as You Like

Faux Pi is a free kit that changes the program inside a Creality Space Pi X4 Lite filament dryer (model DB-06), so it can run hotter and do more. It isn't one fixed setup. **You pick how far to go, you can stop at any point, and you can go further or turn back later.** This page describes V8.15.1(b).

> [!CAUTION]
> **One Mistake Can't Be Undone**
>
> # NO 5V
>
> The kit is installed with an ST-Link, a small USB programmer. **Never connect its 5V pin to the dryer.** 5 V on the dryer's 3.3 V pin destroys the dryer's chip for good, and no undo step brings it back. **Measure the ST-Link's 3.3V pin with a multimeter before it touches the dryer:** 3.0–3.6 V only. [The guide](GUIDE.md) shows how.

[Why](#why-faux-pi) · [Pick your heat](#pick-your-heat) · [How far to go](#choosing-how-far-to-go) · [Changing your mind](#changing-your-mind) · [No pressure](#never-being-pushed) · [How it works](#how-it-works) · [Testing](#how-its-tested) · [Safety](#safety-comes-first) · [Good to know](#good-to-know)

## Why Faux Pi

### Why does this kit exist?

The factory program stops at 75 °C. Some engineering filaments, such as nylon, polycarbonate and carbon-fiber blends, dry better hotter than that. Each chamber also has its own sensor, and the two don't read the same. Faux Pi raises the limit and lets you correct each chamber.

### Why would I want it if I only print PLA or PETG?

- **Print straight from the dryer.** The lowest setting drops from 45 to 40 °C, and the timer can stay on until you stop it. That slows moisture pickup during long prints.
- **Better numbers.** Four presets, PETG among them, now follow filament makers' published drying data.
- **Steadier heat.** The kit's heater control holds a chamber without switching the heater on and off.

### Why "mild or wild"?

People want different things from a dryer. One wants 40 °C during a long print, another wants 100 °C and a graph of every run. Both install the same kit, and both use it as they need.

## Pick your heat

These are choices, not a ladder. Take any of them, in any mix, or none.

| | What you do | What you get | Extra gear | How to turn back |
| --- | --- | --- | --- | --- |
| **Mild** | Install the kit at **Original Recipe**, the default | Settings from 40 to 90 °C, updated filament presets and a timer that can stay on | None beyond the basic list | Restore the factory program |
| **Medium** | Match each chamber's reading to a thermometer, with the dryer's own buttons | A display you can trust more | A thermocouple thermometer | Clear the saved points on the dryer |
| **Hot** | Install at **Crispy** (95 °C) or **Extra Crispy** (100 °C) | A higher top setting | A thermocouple thermometer for the first runs | Install a lower heat level |
| **Habanero** | Use Annealing Mode, which heats and slowly cools printed parts | A heat-treatment program for parts | None | Leave it in the menu, unused |
| **Ghost Pepper** | Wire the J26 port, three small holes on the dryer's board, to a computer | Logs, graphs, commands, and updates without the ST-Link | A 3.3 V USB-TTL adapter (connects the port to USB), a USB isolator (protects the computer) and three wires | Unplug the adapter and stop using it |

The basic list is an ST-Link V2, a few jumper wires and header pins, a multimeter and a screwdriver.

## Choosing how far to go

### Do I have to go all the way to 100 °C?

No. Original Recipe (90 °C) is the default, and you can stay there for good. Nothing in the kit asks you to go higher.

### If I install Extra Crispy, does the dryer always run at 100 °C?

No. The heat level is only the highest setting you can pick. You still choose any temperature from 40 °C up to that level, for each chamber, for each run. Use the temperature on your filament's label, not the dryer's maximum.

### Do I have to start mild and work my way up?

No. You can install any of the three heat levels the first time. Original Recipe is a good start on a dryer the kit hasn't run on before. For your first runs above 90 °C, put a thermocouple in the chamber and stay nearby.

### Can I use the wild features at the mild heat level?

Yes. Calibration, Annealing Mode and the J26 port come with every heat level. Annealing Mode never goes above the level you installed, so a program that calls for 100 °C holds at 90 °C on Original Recipe.

### Can the two chambers be different?

The heat level covers both chambers. The temperature, timer, calibration and annealing program are separate for each one, so one side can dry PLA at 50 °C while the other runs at 90 °C.

### Can I set up two dryers differently?

Yes. The kit keeps each dryer's files in its own folder and won't put one dryer's backup on another. Each can have its own heat level.

## Changing your mind

### Can I go hotter later?

Yes. Install again and pick a higher level. All three levels are in the same kit, and there's nothing you have to do now to keep that option open.

### Can I go back down?

Yes, the same way: install again and pick a lower level. A saved setting above the new level comes down to it.

### Do I have to open the dryer each time?

With the ST-Link, yes. If you wired the J26 port, you can change the heat level or the kit version over that cable with the case closed. That works from V8.14(b) on. "Undo the last J26 update" brings back the version you had before.

Wireless flashing, with no cable from the dryer to the computer, is in progress. It isn't released yet.

### Will I lose my calibration?

Not when you only change the heat level. Your points stay as long as the kit's starting values are the same, and the kit tells you if it has to clear them. Restoring the factory program removes them. If you calibrated with readings on the computer, copy `tools/per_chamber_calibration.txt` into a new kit along with your `backups` folder. The kit warns you before it replaces your own values with its starting values.

### Can I go all the way back to the factory program?

Yes. Before it changes anything, the kit saves your dryer's own factory program. The restore step in the menu puts it back in about a minute. You need the ST-Link and the kit's `backups` folder, so **keep a copy of that folder somewhere safe**.

You then have the factory limits again: 45 to 75 °C. On factory firmware, also wait 10 seconds before you restart a chamber you just stopped: [an edge case](docs/case-studies/fan-off-heater-on.md) can leave its fan off while it heats.

### Is there anything I can't undo?

Two things. Opening the dryer and changing its program voids the warranty, and restoring the factory program doesn't bring the warranty back. And 5 V on the dryer's 3.3 V pin destroys the chip.

## Never being pushed

### Will the kit update itself or make me upgrade?

No. The dryer has no internet connection, and a new version goes on only when you install it. You can stay on the version you have.

One exception to "stay where you like": if you run a version older than V8.14(b), please update. V8.14(b) handles an edge case where a chamber restarted within a few seconds could heat with its fan off. Until then, wait 10 seconds before a restart.

### Do I have to calibrate?

No, but the display can be a few degrees off until you do, because the starting values were measured on another dryer. You can calibrate on day one, months later or never.

### Do I need the J26 port?

No. Drying, calibration, Annealing Mode and every heat level work without it. If you do wire it, read [J26 GUIDE.pdf](J26%20GUIDE.pdf) first: the dryer has wall power while you use the port, which is why a USB isolator is on the list.

### What comes with every install, whether I use it or not?

- **Safety:** the factory protections stay, with small changes the kit lists. The kit's firmware adds its own:
  - A chamber stops if its fan is off, if its heater runs hard while the air cools, or if its heater sensor doesn't follow the heater. These three stops have been tested in an emulator so far.
  - The heater is held back sooner. It turns off at 135 °C, before the factory stop at 140 °C.
  - The fan stays on when you stop a chamber and restart it right away.
  - A heater that switches itself off at high heat is noticed, and the chamber stays under that temperature.
  - A fault in one chamber stops only that chamber. The other keeps running.
- **Heater control:** the kit's own, steadier control runs both chambers.
- **Settings:** the lowest setting is 40 °C, four filament presets change, and the display is Celsius only.
- **Extras that wait for you:** the Always On timer, on-screen calibration, the heater test, Annealing Mode and the J26 port.

[WHAT THIS KIT CHANGES.pdf](docs/WHAT%20THIS%20KIT%20CHANGES.pdf) lists every change.

## How it works

### How does the kit change my dryer?

It reads the program from your dryer, saves a copy, changes a documented list of places and writes the result back. This is called flashing. The kit contains no Creality firmware and never uses a copy from another dryer.

### How do I install it?

1. Unzip the kit and start its menu: `Faux Pi.bat` on Windows, or `bash fauxpi.sh` on Linux and macOS.
2. Run Setup, which installs what the kit needs on your computer.
3. Unplug the dryer from the wall, open it, and measure the ST-Link's 3.3V pin.
4. Connect four wires to the dryer's board.
5. Test the connection, back up, then flash. Each step ends with **[OK]** or **[X]**. Only go on after **[OK]**.

[The guide](GUIDE.md) shows each step with photos. The first time takes about an hour.

### Do I need to solder or write code?

No. The guide shows a way to hold the pins in place without solder, and the menu runs everything. You do need to open the case, connect four wires and use a multimeter.

### Can a failed flash ruin the dryer?

A flash that stops partway can leave a dryer that won't start until you run the step again. That happened once on the developer's dryer, and a second flash fixed it. Wiring is the real danger: 5 V on the 3.3 V pin destroys the chip.

## How it's tested

### How does a new version get from an idea to my dryer?

1. **Emulator.** The dryer's whole program runs on a computer with modeled sensors, heaters, buttons and screen.
2. **Dangerous edge cases.** Every new build runs through a list of 21 cases, such as quick restarts and saved settings above the limit.
3. **A real dryer.** The developer runs it, with logs of temperature, heater power and fan output. New dryer firmware isn't released until it has passed there.
4. **The kit itself.** Automated tests run the menu and its steps on Windows, Linux and macOS for every change, with a simulated ST-Link and chip.

### Has anything failed?

Yes, and the failures are published. A heater control that held the right temperature had passed, until the log showed it cutting the heater to zero over and over. It was replaced and the pass rule was made stricter. One case study covers [that test](docs/case-studies/power-swings.md), and the [test summary](docs/test-summary.md) lists the rest.

### What isn't proven yet?

- **Other dryers.** Almost all testing is on one dryer, the developer's. One other dryer has a result at 100 °C, on the older V8.8(b): its left display swung between 92 and 98 °C. The cause isn't confirmed, and it hasn't tried the new heater control.
- **Full chambers.** The new heater control has only run with empty ones.
- **Linux.** There is no record of a real dryer flashed from it.
- **Annealing Mode.** It has had one 45 °C run on a real dryer, and nobody has measured an annealed part yet. Try one you can afford to lose.
- **The J26 port on macOS and Linux.** It has only been tried with a simulated adapter.

## Safety comes first

### What protects the dryer while it heats?

- **The factory protections stay:** the heater stop at 140 °C, the lid check and the sensor checks. The check for a dead heater now trips below 35 °C instead of 45 °C, so low settings don't set it off by mistake.
- **The heater is held back earlier.** The control aims for at most 130 °C at the heater and turns the heat off at 135 °C. The highest real reading so far is 131.5 °C.
- **Extra stops** turn a chamber off if its fan is off, if the heater runs hard while the air cools, or if the heater sensor doesn't follow the heater. These have only been tested in an emulator.
- **A heater that switches itself off** at high heat is noticed, and the chamber stays under that temperature from then on.

### What protects the dryer while I install?

- The kit won't flash until it has a good backup, and it refuses a program it doesn't recognize.
- It asks for your multimeter reading and stops above 3.6 V. A tester's ST-Link put out 4.7 V on the pin marked 3.3V, and a tester's dryer was damaged by a faulty one before this check existed ([the story](docs/case-studies/st-link-4.7-volts.md)).
- It reads back every byte it writes.

### What do I need to do?

- Unplug the dryer from the wall whenever the case is open or the ST-Link is attached.
- Stay nearby for the first runs at 90 °C and above.
- Stop and unplug if you smell burning, see the case warp or get an error code.
- Read [KNOWN ISSUES.pdf](KNOWN%20ISSUES.pdf) before you start.

### Can hotter settings damage my filament or spool?

Yes. Many clear spools soften around 90–100 °C, and the air leaving the heater is hotter than the setting. Use the filament maker's drying temperature, use cardboard or high-temperature spools for hot runs, and check them after the first hour.

### Can every dryer hold 100 °C?

Maybe not. On some dryers a heater switches itself off for a while at high heat. The heater test in the dryer's menu, about an hour per chamber, shows the most yours can hold. If that's less than your heat level, use a lower setting.

## Good to know

### Which dryers does it work on?

Only the Creality Space Pi X4 Lite, model DB-06. Check the label on the dryer. The kit refuses to flash a program that doesn't match the factory version it knows, so a dryer with newer factory firmware may be refused.

### What does it cost?

Nothing. The kit is free, and its code is open under the MIT license. The developer just wanted to give something back to the community and the hobby that has brought him untold hours of fun and enjoyment.

You only buy the tools you don't already have. The [tester cover note](docs/TESTER%20COVER%20NOTE.md) has a shopping list.

### What if I get an error code or a stop message?

The screen says which side it is: **L E1** is the left chamber, **r E1** the right. Turn the dryer off at the wall for any E code, and find the cause before you use that chamber again. **no FAn**, **no Air** and **SEnSor** are the kit's own stops. Leaving the lid open for several minutes can cause **no Air**. If a stop comes back with the lid closed, stop using that chamber and report it.

### Who makes Faux Pi?

OzarkVigilanceCommittee sets the goals and safety rules, runs the tests on a real dryer and decides what ships. [Contributors](docs/CONTRIBUTORS.md) lists the people who helped improve it. Creality doesn't make or endorse it.

### How do I get help or report a result?

Open an issue on [Faux Pi on GitHub](https://github.com/OzarkVigilanceCommittee/Faux-Pi/issues/new/choose). The kit's menu makes a test report you can attach. Good results help as much as problems, above all from a second dryer. Never share your `backups` folder: it holds your dryer's own firmware.

### Where do I start?

Open [the guide](GUIDE.md), or the [School Lab edition](SCHOOL%20LAB%20EDITION/GUIDE.md) if this is your first time. Press Enter when the kit asks for a heat level, and you're at Original Recipe. Stop there, or come back for more whenever you like.

Faux Pi by OzarkVigilanceCommittee · © 2026 OzarkVigilanceCommittee · Documents: CC BY 4.0 (LICENSE-DOCS.txt) · Not affiliated with or endorsed by Creality.
