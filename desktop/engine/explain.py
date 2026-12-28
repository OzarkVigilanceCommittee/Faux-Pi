"""Turns what the kit's tools and pyOCD print into plain English for the app.

explain(job, code, out, **data) -> {title, what, dryer, steps, tone, known}
  what   what happened          dryer  what state the dryer is in now
  steps  what to do next        tone   good | info | warn | stop
  known  False = nothing here recognized the message: the app then offers the full log
note(line) -> a friendly line to show while a step is still running, or None
"""
import re

SAFE = "Nothing was changed on your dryer."
WIRES = ["Unplug the ST-Link from the Mac.",
         "Push each of the four wires back in at both ends. Check that DIO and CLK aren't swapped.",
         "Check that 3.3V goes to the square VCC hole, GND is connected, and nothing is on 5V.",
         "Plug the ST-Link back in, straight into the Mac if you were using a hub, and try again."]
REPLUG = ["Unplug the ST-Link, wait a few seconds, and plug it back in.",
          "Use a port on the Mac itself rather than a hub.", "Try again."]

# What pyOCD or the ST-Link said (first match wins): (pattern, what happened, steps)
CAUSES = [
    (r"Enter the number of the debug probe", "There are two or more ST-Links plugged in, so the app can't tell which one to use.",
     ["Unplug the ones that aren't wired to this dryer, then try again."]),
    (r"unsupported, older firmware|does not support JTAG/SWD|firmware version does not support",
     "Your ST-Link's own software is too old for this.",
     ["Update the stick with ST's free ST-LINK upgrade tool (STSW-LINK007), then try again.",
      "Or use a different ST-Link. Measure its 3.3V pin first."]),
    (r"Access denied|insufficient permissions|Errno 13|LIBUSB_ERROR_ACCESS|Resource busy|LIBUSB_ERROR_BUSY|exclusive access|Already opened in another mode",
     "Another program is using the ST-Link.",
     ["Close other tools that use it (STM32CubeProgrammer or an IDE).",
      "Unplug the ST-Link, plug it back in, and try again."]),
    (r"No such device|LIBUSB_ERROR_NO_DEVICE|Errno 19\b|USB Error|LIBUSB_ERROR_(IO|PIPE|TIMEOUT)|incomplete command response",
     "The Mac lost contact with the ST-Link partway through.", REPLUG),
    (r"Read-back didn't match|VERIFY FAILED",
     "The dryer didn't store exactly what was sent. The check afterwards caught it. This is nearly always a loose wire.", WIRES),
    (r"No cores were discovered|DP fault",
     "The ST-Link reached the dryer's chip, but the chip didn't wake up properly. The usual causes are a weak 3.3V supply from the ST-Link or an ST-Link copy with old software.",
     ["Plug the ST-Link straight into the Mac, not through a hub or dongle.",
      "Use short wires, and push each one fully onto its pin.",
      "Leave RST empty. A wire there can stop the chip from starting.",
      "Measure between VCC and GND on the dryer's board, with the dryer unplugged from the wall. Below 3.0 V means the ST-Link can't power the board. Use a different ST-Link.",
      "Still stuck? Update the ST-Link's software with ST's free ST-LINK upgrade tool, or try another ST-Link."]),
    (r"Get IDCODE error|No device connected|Target not detected|No ACK|Debug power error|Unknown JTAG chain",
     "The ST-Link works, but the dryer's chip isn't answering. This is nearly always a loose or swapped wire.", WIRES),
    (r"(?i)flash (erase|program)\w* (failure|failed|error)|FlashFailure|erase sector|Write (verification )?error",
     "The dryer's chip didn't accept the new firmware.", WIRES),
    (r"(?i)memory transfer|(AP|DP) (wait|fault|error|parity|sticky|WDATA)|TransferError|Transfer(Fault|Timeout)|SWD/JTAG",
     "The connection to the dryer's chip kept dropping out, even at the slowest speed.",
     WIRES[:3] + ["Use shorter wires if you have them, then try again."]),
    (r"(?i)No space left on device", "Your Mac's disk is full.", ["Free up some space, then try again."]),
    (r"(?i)Target type .* not recognized|unknown target",
     "The chip support file inside the app didn't load.", ["Download a fresh copy of the app, then try again."]),
]

J26 = [
    (r"still in use by another program|log window is using the cable",
     "Something else is using the USB adapter.", ["Stop the live log, close other serial programs, and try again."]),
    (r"Can't open|No USB serial port|No USB-TTL adapter", "The Mac can't open the USB adapter.",
     ["Unplug the adapter and plug it back in.", "Pick it again from the list and try again."]),
    (r"chamber is running", "A chamber is still running.", ["Stop both chambers, let the dryer cool, and try again."]),
    (r"different dryer from the one", "This isn't the dryer you last backed up on this Mac.",
     ["Connect the right dryer, or do Back up with the ST-Link on this one first."]),
    (r"no J26 updater|different factory firmware or updater|updater never answered|never answered",
     "The dryer's cable updater didn't answer.",
     ["Check that the adapter's TXD goes to J26 RX, and its RXD goes to J26 TX.",
      "If this dryer has never had Faux Pi V8.14(b) or later, flash it once with the ST-Link."]),
    (r"starting calibration values in this build are new",
     "Your new calibration values clash with the points saved on the dryer.",
     ["Clear the points on the dryer in calibration mode (hold UP and DOWN for 3 seconds, then SET), for both chambers.",
      "Run the update again, then calibrate."]),
    (r"above this build's (\d+) C heat level", "A chamber is set hotter than the limit you picked.",
     ["Lower both chambers' settings on the dryer, or pick a higher limit, then try again."]),
    (r"No backup of a build to go back to", "There's no earlier version saved for this dryer.",
     ["Use Flash with the ST-Link, or Restore to go back to factory."]),
    (r"new build is on the dryer and verified, but", "The new version is on the dryer, but it isn't running steadily.",
     ["Look at the dryer's screen.", "Use Undo to put the previous version back."]),
    (r"VERIFY FAILED", "The check after the update found a difference.", ["Leave the dryer plugged in and run the update again."]),
    (r"stopped answering|short block|dryer said no|doesn't answer in any way", "The dryer stopped answering.",
     ["Wait a minute. The dryer normally goes back to a complete version by itself.",
      "Check the cable, then run the update again.",
      "If its screen says UPdErr or stays dark after 5 minutes, run the update again. If that fails, unplug the adapter and use Flash with the ST-Link."]),
]


def _dryer(job, code, out):
    """The state of the dryer after a step that did NOT succeed. Never claims more than is known."""
    if job in ("flash", "restore"):
        if "Writing, then reading it back" not in out:
            return SAFE
        return ("It may be partly written, so it might not start until this step finishes. That's fixable: "
                "the chip can always be written again, and your factory backup is safe on this Mac.")
    if job in ("j26update", "j26undo"):
        if "Updater answered" not in out or "Nothing was changed" in out:
            return SAFE
        if "The dryer has gone back to its own program" in out:
            return "The dryer went back to a complete version by itself."
        if "[OK] Verified" in out:
            return "The new version is fully on the dryer."
        return "The update may be unfinished. The heaters stay off until a complete version is running."
    return SAFE


def _r(title, what, dryer, steps, tone, known=True):
    return dict(title=title, what=what, dryer=dryer, steps=list(steps), tone=tone, known=known)


def explain(job, code, out, detail="", **d):
    ok = d.get("ok", False)
    state = _dryer(job, code, out)
    if ok:
        return _good(job, code, out, d)
    if code == "still_running":
        return _r("The last step is still finishing", "The app was closed while a step was running, and that step is still working in the background.",
                  "It may be in the middle of a write. Don't touch the wires or unplug anything.", ["Wait a minute, then try again."], "warn")
    if code == "two_probes":
        return _r("Two ST-Links are plugged in", "The app can't tell which one is wired to the dryer.", SAFE,
                  ["Unplug the one you aren't using, then try again."], "warn")
    if code == "other_values":
        def shift(side):
            v = d.get("shift", {}).get(side, 0)
            return f"the {side} display would read {abs(v):g} °C {'higher' if v > 0 else 'lower'}" if v else f"the {side} display wouldn't change"
        which = "the kit's starting values" if d.get("kits") else "the values saved on this Mac"
        return _r("This dryer has its own calibration", f"It's different from {which}. With those, at 70 °C {shift('left')} and {shift('right')}.", SAFE,
                  ["Choose Keep the dryer's calibration if you calibrated this dryer before, with this app or with the kit."] +
                  (["To put the kit's starting values on, flash with the ST-Link instead."] if d.get("only_dryer") else
                   [f"Choose the other button only if you want {which} instead."]), "warn")
    if code == "backup_damaged":
        return _r("Your factory backup is damaged", "The file on this Mac isn't the factory firmware any more, so it wasn't written.", SAFE,
                  ["Open the backup folder and rename MY_FACTORY_BACKUP.bin, for example to OLD.bin.",
                   "Do Back up on the Flash page again. It makes a new factory copy from the dryer.", "Then restore again."], "stop")
    if code == "cal_no_dryer":
        return _r("Back up a dryer first", "A calibration belongs to one dryer, and there's none on this Mac yet.", SAFE,
                  ["Go to the Flash page and do Back up."], "warn")
    if code == "cal_unknown":
        return _r("Back up this dryer once more first", "The app doesn't know which calibration is on this dryer now, so it can't work out a new one from your readings.", SAFE,
                  ["Wire up the ST-Link and do Back up on the Flash page.", "Then enter your readings here."], "warn")
    if code == "volts_high":
        return _r("Don't use this ST-Link", "Its 3.3V pin puts out too much voltage. Connected to the dryer, it would destroy the chip.",
                  SAFE, ["Check the red probe really is on 3.3V, not 5V, and measure again.",
                         "If it still reads above 3.6 V, use a different ST-Link and measure that one too."], "stop")
    if code == "volts_low":
        return _r("That voltage is too low", "A working ST-Link reads about 3.3 V.", SAFE,
                  ["Check the ST-Link is plugged into the Mac.", "Set the meter to DC volts, black probe on GND, red on 3.3V.", "Measure again."], "warn")
    if code == "not_confirmed":
        return _r("Safety check not finished", "The step needs the measured voltage, and 3.3 typed in the safety check.", SAFE, ["Go through the checks, then try again."], "warn")
    if code == "no_probe" and "Writing, then reading it back" not in out:
        return _r("The Mac can't see the ST-Link", "No ST-Link showed up on USB.", state,
                  ["Unplug it and plug it back in. Its light should come on.", "Try another USB port or USB-C adapter, without a hub.",
                   "On a Mac laptop, click Allow if macOS asks about connecting the accessory."], "warn")
    if code == "no_id":
        return _r("Couldn't read this dryer's ID", "The chip answered, but its built-in ID didn't read correctly. The app needs it to keep each dryer's backup apart.", SAFE, WIRES, "warn")
    if code == "no_backup":
        return _r("Back up this dryer first", "There's no good backup of this exact dryer on this Mac, so writing is blocked.", SAFE,
                  ["Run Back up, wait for the green result, then come back."], "warn")
    if code == "different":
        what = ("Your dryer has Creality's newer factory firmware. This version of Faux Pi doesn't support it yet." if d.get("newer") else
                "Your dryer's firmware isn't the version Faux Pi knows, so it won't be modified.")
        return _r("This dryer isn't supported yet", what, SAFE + " Keep using it as normal.",
                  ["Unplug the ST-Link, remove the wires, and close the dryer.",
                   "To help get it supported, open the backup folder. FIRMWARE MISMATCH REPORT.txt is safe to post on GitHub.",
                   "Never post the .zip or .bin files. They contain Creality's firmware."], "stop")
    if code == "unsteady":
        return _r("The connection isn't steady enough", "The app read your dryer twice and got two different answers, so neither can be trusted. "
                  "This is a connection problem, not a problem with your dryer.", SAFE, WIRES, "warn")
    if code == "unreadable":
        return _r("The backup didn't read correctly", "What came back was blank or the wrong size.", SAFE, WIRES, "warn")
    if code == "build_failed":
        return _r("Couldn't build your firmware", detail or "One of the build checks failed.", SAFE,
                  ["Run Back up again, then try once more.", "If it stops here again, make a test report and send it to the developer."], "warn")
    if code == "timeout":
        return _r("The step stopped responding", "Nothing came back from the hardware for several minutes, so the app ended the step.", state, REPLUG, "warn")
    if code == "kit_damaged":
        return _r("The app's files are damaged", "A file inside the app doesn't match the original.", SAFE, ["Download a fresh copy of the app."], "stop")
    if code == "calibrated":
        return _r("Those readings don't work", detail or "The readings couldn't be used.", SAFE,
                  ["Enter at least 3 readings per chamber, spread over 20 °C or more.", "Check for typing mistakes and swapped chambers."], "warn")
    if job in ("j26update", "j26undo"):
        for pat, what, steps in J26:
            if re.search(pat, out):
                return _r("The cable update didn't finish", what, state, steps, "warn")
    for pat, what, steps in CAUSES:
        if re.search(pat, out):
            title = {"flash": "Flashing didn't finish", "restore": "Restoring didn't finish",
                     "backup": "The backup didn't finish"}.get(job, "Couldn't connect to the dryer")
            return _r(title, what, state, steps, "warn")
    if code == "no_probe":
        return _r("The ST-Link disappeared", "The Mac lost the ST-Link before the step finished.", state, REPLUG, "warn")
    if code == "no_chip" or code == "read_failed":
        return _r("The dryer's chip isn't answering", "The ST-Link works, but the chip didn't respond.", state, WIRES, "warn")
    return _r("Something unexpected happened", "The app doesn't recognize this one." + (f" The tool said: “{detail}”" if detail else ""),
              state, ["Check the wires and try once more.", "If it happens again, use Save log and send it to the developer with a short note on what you were doing."],
              "warn", known=False)


def _good(job, code, out, d):
    if code == "connected":
        return _r("Connected", "The Mac can talk to your dryer's chip.", SAFE, ["Next: back up your dryer."], "good")
    if code == "backup_ok":
        what = {"STOCK_MATCH": "Your dryer has exactly the factory firmware Faux Pi was made for.",
                "SETTINGS_ONLY": "Your dryer has the right factory firmware. Only your own saved settings differ, which is normal.",
                "ALREADY_MOD": "This dryer already has a temperature mod. Your factory firmware was rebuilt from it and saved."}.get(d.get("status"), "The backup is good.")
        return _r("Backed up and checked", what, SAFE + " Your factory backup is saved on this Mac.", ["Next: pick a temperature limit and flash."], "good")
    if code == "flashed":
        steps = ["Unplug the ST-Link and remove the four wires.", "Count your pins. Nothing metal may stay on the board.",
                 "Close the case, put the feet back, then plug the dryer in.", "Calibrate. Until you do, the display can be a few degrees off."]
        what = f"{d['level']} ({d['max']} °C) is on your dryer, and every byte was checked."
        if d.get("cleared"):
            what += " Your old on-screen calibration points were cleared because the starting values changed."
        elif d.get("kept"):
            what += " Your calibration points were kept."
        if d["max"] > 90:
            steps.append("Stay nearby for the first runs above 90 °C, with a thermocouple in the chamber.")
        return _r("Flashed and verified", what, "Ready to use once it's closed up.", steps, "good")
    if code == "restored":
        return _r("Factory firmware restored", "Your own factory backup is back on the dryer, and every byte was checked.", "Back to the factory 75 °C limit.",
                  ["Unplug the ST-Link, remove the wires, count your pins, and close the case."], "good")
    if code == "already":
        return _r("Already up to date", "This exact version is already on the dryer.", SAFE, [], "info")
    if code in ("j26_updated", "j26_undone"):
        return _r("Update finished" if code == "j26_updated" else "Previous version is back", "The dryer checked it, restarted, and is running steadily.",
                  "Ready to use.", ["Unplug the adapter when you're done."], "good")
    if code == "calibrated":
        return _r("Calibration saved", "Your readings are the new starting values.", "Your dryer doesn't have them yet.",
                  ["Flash again to put them on the dryer. That clears any on-screen points."], "good")
    return _r("Done", "", "", [], "good")


NOTES = [
    (r"Target voltage: (?:[01]\.|2\.[0-8])", "The dryer's board is getting less than 3 volts from the ST-Link. That's too weak to rely on."),
    (r"Didn't work at (\d+) kHz", "The connection was shaky, so it's trying again more slowly. This is normal with long wires."),
    (r"Writing, then reading it back", "Writing now. Keep the wires still."),
    (r"Read-back didn't match", "The check found a difference. Trying again."),
    (r"Reading what the dryer has saved", "Reading the calibration and heater limits saved on the dryer."),
    (r"Keeping the dryer's .* on-screen points", "Your calibration points are being kept."),
    (r"CLEARING the dryer's", "Old calibration points are being cleared because the starting values changed."),
    (r"Keeping the heater limits", "The heater limits your dryer learned are being kept."),
    (r"left PART-WRITTEN", "An earlier flash stopped partway. Flashing again will fix it."),
    (r"All? ?\[OK\] Verified|\[OK\] Verified", "Every byte matches."),
    (r"fans keep running for another", "The dryer is cooling its heaters first."),
    (r"Unplug the dryer from the wall, count to 10", "Unplug the dryer from the wall, count to 10, then plug it back in. Leave the cable connected."),
    (r"checking it, then replaces the program", "The dryer is checking the update, then installs it. Don't unplug anything."),
    (r"Putting the old build back", "The new version didn't run steadily, so the old one is going back on."),
]


def windows(x):
    """The same advice, said for a PC. The Mac wording above stays the one source."""
    def pc(t):
        for a, b in (("On a Mac laptop, click Allow if macOS asks about connecting the accessory.",
                      "Its light is on but it still isn't found? Windows needs a driver for it. Use Set up the USB driver below."),
                     ("USB-C adapter, without a hub", "cable, without a hub"), ("The Mac", "The PC"), ("Your Mac", "Your PC"),
                     ("this Mac", "this PC"), ("the Mac", "the PC")):
            t = t.replace(a, b)
        return t
    return {k: pc(v) if isinstance(v, str) else [pc(t) for t in v] if isinstance(v, list) else v for k, v in x.items()}


def note(line):
    for pat, text in NOTES:
        if re.search(pat, line):
            return text
    return None
