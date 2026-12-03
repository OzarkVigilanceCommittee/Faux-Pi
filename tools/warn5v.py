# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""The 5V warning and the 3.3V pin check, shown before every step that connects
to the dryer (2, 3, 4, 5).

  warn5v.py --measure   step 2: measure the ST-Link's 3.3V pin with a multimeter
                        BEFORE it's wired to the dryer and type the reading.
                        Above 3.6 V stops the step: that ST-Link must not be used.
                        Then the wiring check and "type 3.3".
  warn5v.py             steps 3-5: the warning, the wiring check and "type 3.3".

Why: 5 V on the dryer's 3.3 V VCC pin destroys its chip, at once and for good.
On most ST-Links the 3.3V and 5V pins sit side by side, and some clone ST-Links
put out far more than 3.3 V on the pin marked 3.3V (a tester measured 4.7 V).
No software check can catch either in time: the damage happens the moment the
ST-Link powers the board. Q at any prompt stops the step, nothing touched.

Exit 0 = go on, 1 = stopped. With FAUXPI_UNATTENDED (automated tests only) it
prints the screens and doesn't wait.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kitlog  # noqa: E402
import ui      # noqa: E402,F401  (turns on color codes in the Windows console)

kitlog.start()

ON = "\033[1;97;41m"      # bold white on red
GO = "\033[1;30;42m"      # bold black on green
OFF = "\033[0m"
W = 70
VMIN, VMAX = 3.0, 3.6     # GD32F303 supply range tops out at 3.6 V

BIG = [
    "##    ##   ######         #######  ##     ##",
    "###   ##  ##    ##        ##       ##     ##",
    "####  ##  ##    ##        ######   ##     ##",
    "## ## ##  ##    ##             ##   ##   ## ",
    "##  ####  ##    ##             ##    ## ##  ",
    "##   ###   ######         ######      ###   ",
]

BOX = [
    "",
    "!!!  STOP - READ THIS BEFORE YOU CONNECT  !!!",
    "",
    *BIG,
    "",
    "NEVER CONNECT THE ST-LINK'S 5V PIN.",
    "",
    "5 V on the dryer's 3.3 V pin DESTROYS THE DRYER'S CHIP,",
    "instantly and for good. A dead chip can't be restored.",
    "",
    "On most ST-Links the 3.3V and 5V pins sit SIDE BY SIDE,",
    "and some clones put out too much on the 3.3V pin itself.",
    "",
]

MEASURE = f"""
  FIRST, MEASURE THE ST-LINK'S 3.3V PIN (with a multimeter):

    1. The ST-Link is plugged into the computer, and NOT wired to the dryer
       (no wires on J25 yet - or at least not the VCC wire).
    2. Set the multimeter to DC volts (V with a straight line, 20 V range).
    3. Black probe on the ST-Link's GND pin, red probe on its 3.3V pin.
    4. It should read about 3.3 V. Anything from {VMIN:.1f} to {VMAX:.1f} V is fine.
       ABOVE {VMAX:.1f} V: that ST-Link is faulty and would destroy the dryer's
       chip. Don't use it. (A tester's clone read 4.7 V on its "3.3V" pin.)
"""

CHECK = """
  Check your wires against the label printed on the ST-Link:

     ST-Link 3.3V   ->  VCC  (square pad)
     ST-Link SWDIO  ->  DIO
     ST-Link SWCLK  ->  CLK
     ST-Link GND    ->  GND
     ST-Link 5V     ->  NOTHING.  NEVER.
     ST-Link RST    ->  nothing

  And the dryer's power cord is UNPLUGGED from the wall.
"""

REMIND = (f"  This ST-Link's 3.3V pin must have measured {VMIN:.1f}-{VMAX:.1f} V in step 2."
          "\n  New or different ST-Link? Stop (Q) and run step 2 first.\n")

OK_ANSWERS = {"3.3", "3,3", "3v3", "3.3v", "3.3 v"}
QUIT = {"q", "quit", "stop"}


def red(text):
    print(f"\n  {ON} {text} {OFF}")


def ask(prompt):
    try:
        return input(prompt).strip().lower()
    except EOFError:
        return "q"


def volts(answer):
    """'3.29', '3,3', '3.3v', '3.3 V' -> 3.29 / 3.3; None if it isn't a number."""
    m = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*v?\s*", answer)
    return float(m.group(1).replace(",", ".")) if m else None


def measure():
    """Step 2: get a reading of the ST-Link's 3.3V pin. True = in range."""
    print(MEASURE)
    while True:
        ans = ask("  Type the voltage your meter shows on the ST-Link's 3.3V pin\n"
                  "  (for example 3.29), or Q to stop: ")
        if ans in QUIT:
            return False
        v = volts(ans)
        if v is None:
            print("\n  Type the number the meter shows, like 3.29.\n")
            continue
        if v > VMAX:
            red(f"{v:.2f} V IS TOO HIGH. DON'T CONNECT THIS ST-LINK TO THE DRYER.")
            print(f"""
  Its "3.3V" pin is putting out {v:.2f} V. The dryer's chip is made for
  {VMIN:.1f}-{VMAX:.1f} V: this ST-Link would destroy it. Check the red probe
  really is on the pin marked 3.3V (not 5V) and measure again. If it still
  reads above {VMAX:.1f} V, the ST-Link is faulty: use a different one, and
  measure that one too. Nothing was touched.
""")
            kitlog.note(f"3.3V pin check: {v:.2f} V - STOPPED, too high (ST-Link not used)")
            return False
        if v < VMIN:
            print(f"""
  {v:.2f} V is too low. Check: the ST-Link is plugged into the computer, the
  meter is on DC volts, black probe on GND, red probe on the pin marked 3.3V.
  Then measure again.
""")
            continue
        print(f"\n  {GO} {v:.2f} V - good. {OFF}\n")
        kitlog.note(f"3.3V pin check: {v:.2f} V ok")
        return True


def confirm():
    while True:
        ans = ask("  Type 3.3 and press Enter when VCC is on the ST-Link's 3.3V pin\n"
                  "  and NOTHING is on 5V (or Q to stop): ")
        if ans in OK_ANSWERS:
            print("  OK.\n")
            return True
        if ans in QUIT:
            return False
        red("Not yet: type 3.3 once VCC is on 3.3V and 5V is EMPTY.")
        print()


def main(argv):
    step2 = "--measure" in argv
    print("\a", end="")                      # one beep
    print()
    for line in BOX:
        print("  " + ON + line.center(W) + OFF)
    if os.environ.get("FAUXPI_UNATTENDED"):
        print(MEASURE if step2 else "")
        print(CHECK)
        print("  (automated test: not waiting for answers)")
        return 0
    if step2:
        if not measure():
            print("\n  Stopped. Nothing was touched.\n")
            return 1
        print("  Now connect the 4 wires to J25.")
    print(CHECK)
    if not step2:
        print(REMIND)
    if not confirm():
        print("\n  Stopped. Nothing was touched.\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
