# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
r"""Smoother heat hold (DEV, emulation-tested).

The factory heater control warms up by steering the heater element, then switches
to steering the chamber air once the chamber reads 2 C under its regulation target
(the setting minus 2 C). By then the element holds a lot of extra heat, so the
chamber overshoots about 2-2.5 C. This makes the switch 6 C earlier and brakes a
little harder while the temperature climbs. Heat limits, the heater-fault check
and every other setting are untouched. Applied to every step 4 image; step 3
strips it like the other patches.

Sites (file offset: factory bytes -> patched bytes):
  0x01610  6ff01309 -> 6ff03b09   mvn r9,#19 -> #59: switch-to-hold point,
                                  regulation target -2.0 C -> -6.0 C (C x 10)
  0x048F4  8fc275bf -> 0000c0bf   PID derivative gain (float) -0.96 -> -1.5

Usage: python smoothhold.py <image.bin>      (adds it, edits the file in place)
"""
import struct
import sys

SITES = {
    0x01610: (bytes.fromhex("6ff01309"), bytes.fromhex("6ff03b09")),
    0x048F4: (struct.pack("<f", -0.96), struct.pack("<f", -1.5)),
}


def is_patched(buf):
    return all(bytes(buf[o:o + 4]) == new for o, (old, new) in SITES.items())


def is_factory(buf):
    return all(bytes(buf[o:o + 4]) == old for o, (old, new) in SITES.items())


def apply(buf):
    if is_patched(buf):
        return buf
    if not is_factory(buf):
        raise SystemExit("  [X] Smoother heat hold: unexpected bytes in the heater control. Nothing was changed.")
    for o, (old, new) in SITES.items():
        buf[o:o + 4] = new
    return buf


def strip(buf):
    if is_patched(buf):
        for o, (old, new) in SITES.items():
            buf[o:o + 4] = old
    return buf


def _cli(argv):
    path = argv[0]
    data = bytearray(open(path, "rb").read())
    was = is_patched(data)
    apply(data)
    open(path, "wb").write(bytes(data))
    print("  Smoother heat hold: " + ("already in this image." if was else "added."))
    return 0


if __name__ == "__main__":
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import kitlog
    kitlog.start()            # copies this run's output to the board's session_log.txt
    sys.exit(_cli(sys.argv[1:]))
