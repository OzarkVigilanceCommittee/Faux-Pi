# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""The heater limits a dryer has found for itself (heater test and heater watch, firmware/guard/heat_fw.c).

Records of 16 bytes at 0x0801F400, in the second half of the flash page with the on-screen
calibration points; the last valid one counts:
  0  magic "HTL1"
  4  left  limit while heating hard, C      5  left  limit while holding, C
  6  right limit while heating hard, C      7  right limit while holding, C
  8  left / 9 right test: 0 not finished, 1 passed, 2 passed but holds less than the heat level
  10 left / 11 right: chamber temperature held in the test, C
  12 checksum (the dryer's own CRC-32) of bytes 0-11
Reads only. Usage: python heaterlimits.py <dump.bin or HEATER_LIMITS.bin>
"""
import struct
import sys

import oscal

OFF, END, STEP = 0x1F400, 0x1F800, 16
MAGIC = 0x314C5448
TOP, LOW = 130, 100             # no limit is ever higher or lower
FILE = "HEATER_LIMITS.bin"      # in the board's backup folder: a copy of the area, from step 3


def area(dump):
    return bytes(dump[OFF:END])


def read(area):
    """The last valid record of the area, as {"left": (hard, holding, test, held), "right": ...}, or None."""
    for o in range(len(area) // STEP * STEP - STEP, -1, -STEP):
        r = bytes(area[o:o + STEP])
        magic, a, b, c, d, t0, t1, h0, h1, crc = struct.unpack("<I8BI", r)
        if magic != MAGIC or crc != oscal._crc(r[:12]) or t0 > 2 or t1 > 2:
            continue
        if LOW <= a <= b <= TOP and LOW <= c <= d <= TOP:
            return {"left": (a, b, t0, h0), "right": (c, d, t1, h1)}
    return None


def text(rec):
    if not rec:
        return "none saved (no heater test finished, no heater cutout found)"
    out = []
    for side, (a, b, test, held) in rec.items():
        lim = "no limit needed" if (a, b) == (TOP, TOP) else f"heater limit {a} C heating up, {b} C holding"
        out.append(f"{side}: {lim}, " + ("test not finished" if not test else f"test passed, held {held} C" if test == 1
                                         else f"test done, holds {held} C at most"))
    return " | ".join(out)


def keep(buf, current):
    """Put the limits found by the dryer (in current, a dump of it) into the image buf; none found = blank."""
    now = area(current)
    buf[OFF:END] = now if read(now) else b"\xff" * (END - OFF)
    return read(now)


if __name__ == "__main__":
    data = open(sys.argv[1], "rb").read()
    print(text(read(area(data) if len(data) == 0x20000 else data)))
