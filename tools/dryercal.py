# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Remembers which starting values are on the dryer, so step 7 always converts readings with those.

Readings marked PC were taken with the values on the dryer. The values in
per_chamber_calibration.txt are only the ones for the NEXT flash: after step 7 they aren't on
the dryer yet, so using them for the same readings again would add the correction twice.
Steps 3 and 4 and the J26 update know what's on the dryer. They keep it in comment lines at
the end of per_chamber_calibration.txt; step 7 also keeps the readings it used there.
"""
import os

import percal

ON = "# ON THE DRYER: "
USED = "# READINGS USED, "
KEYS = ("left_scale", "left_offset", "right_scale", "right_offset")


def of(image):
    """The starting values in a 128 KB image, "factory" for the factory's own formula, or None."""
    import j26cmd
    import j26updater
    import oscal
    import safetystops
    import uartstat
    d = bytes(uartstat.without(j26cmd.without(safetystops.without(j26updater.without(image)))))
    if oscal.is_patched(d):
        return dict(oscal.base_values(d))
    if percal.is_patched(d):
        import struct
        t = percal.CAVE_OFF + len(percal.CAVE_CODE)
        lo, ls, ro, rs = struct.unpack("<ffff", d[t:t + 16])
        return dict(zip(KEYS, (ls, lo, rs, ro)))
    if d[percal.BL_OFF:percal.BL_OFF + 4] == percal.FACTORY_924 and d[0x0A94:0x0A98] == bytes.fromhex("00004842"):
        return "factory"
    return None


def text(vals):
    return vals if vals == "factory" else " ".join(f"{vals[k]:.5f}" for k in KEYS)


def parse(s):
    s = s.strip()
    if s == "factory":
        return s
    try:
        v = [float(x) for x in s.split()]
    except ValueError:
        return None
    return dict(zip(KEYS, v)) if len(v) == 4 else None


def say(vals):
    return "the factory's own formula" if vals == "factory" else \
        "left {left_scale:.5f} / {left_offset:.5f}, right {right_scale:.5f} / {right_offset:.5f}".format(**vals)


def _lines(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()
    except OSError:
        return []


def _files():
    # the copy from before the last change: the file itself may have been set back to the kit's own
    return percal.CAL_FILE, percal.CAL_FILE.replace(".txt", ".previous.txt")


def on_dryer():
    for path in _files():
        for ln in reversed(_lines(path)):
            if ln.startswith(ON) and parse(ln[len(ON):]):
                return parse(ln[len(ON):])
    return None


def used():
    """(values, set of readings) of the last step 7, or (None, empty)."""
    for path in _files():
        for ln in reversed(_lines(path)):
            if ln.startswith(USED):
                vals, _, pts = ln[len(USED):].partition(": ")
                if parse(vals):
                    return parse(vals), set(pts.split())
    return None, set()


def footer(vals, base=None, readings=()):
    out = ["", "# Kept by the kit, please leave these lines alone:", ON + text(vals)]
    if base:
        out.append(USED + text(base) + ": " + " ".join(sorted(readings)))
    return out


def remember(image):
    """After a verified write or a backup: note what's on the dryer now. Never stops a step."""
    import oscal
    try:
        vals = of(image)
        if vals is None or not os.path.isfile(percal.CAL_FILE):
            return
        base, readings = used()
        with open(percal.CAL_FILE, encoding="utf-8", errors="replace", newline="") as f:
            old = f.read()
        keep = [ln for ln in old.splitlines() if not ln.startswith((ON, USED, "# Kept by the kit, please"))]
        while keep and not keep[-1].strip():
            keep.pop()
        try:
            same = isinstance(vals, dict) and oscal.same_base(vals, percal.read_values())
        except ValueError:
            same = False
        if not same or on_dryer():             # no older note, and the values in this file: nothing to add
            keep += footer(vals, base, readings)
        new = "\r\n".join(keep) + "\r\n"
        if new != old:
            with open(percal.CAL_FILE + ".tmp", "w", encoding="utf-8", newline="") as f:
                f.write(new)
            os.replace(percal.CAL_FILE + ".tmp", percal.CAL_FILE)
    except (OSError, ValueError) as e:
        print(f"  (Couldn't note the dryer's starting values: {type(e).__name__}. Do step 3 again before step 7.)")


def warn_if_lost(current, new):
    """Before a flash: the dryer has its owner's values, and this computer would put the kit's own on it."""
    import oscal
    was, now = of(current), of(new)
    if not isinstance(was, dict) or not isinstance(now, dict):
        return []
    if oscal.same_base(was, now) or not oscal.same_base(now, percal.DEFAULTS):
        return []
    return ["  [!] THIS DRYER HAS OTHER STARTING VALUES THAN THIS COMPUTER.",
            "      Flashing now replaces them with the kit's own. If you calibrated this dryer",
            "      before (step 7), cancel and put these four lines in",
            "      tools/per_chamber_calibration.txt in place of the ones there, then run this again:"] + \
           [f"        {k} = {was[k]:.5f}" for k in KEYS]
