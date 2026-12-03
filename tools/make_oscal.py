# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Build the on-screen calibration image for step 4 (beta).

Usage: python make_oscal.py <MY_MOD_90C.bin> <output.bin> [ONSCREEN_POINTS.bin]
Base line per chamber: tools/per_chamber_calibration.txt (falls back to the test unit's values).
Points saved on the dryer are carried over by the flasher when it writes the image,
as long as the starting values haven't changed (otherwise they're cleared).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kitlog  # noqa: E402
kitlog.start()                # copies this tool's output to the board's session_log.txt
import oscal  # noqa: E402
import percal  # noqa: E402

src, dst = sys.argv[1], sys.argv[2]
try:
    vals = percal.read_values()
except ValueError as e:
    print(f"  [X] per_chamber_calibration.txt: {e}")
    sys.exit(1)
# The copy of on-screen points from the last backup is only reused while the
# starting values are the same ones the points were made against.
keep = None
if len(sys.argv) > 3 and os.path.isfile(sys.argv[3]):
    page = open(sys.argv[3], "rb").read()
    base_file = os.path.join(os.path.dirname(sys.argv[3]), "ONSCREEN_BASE.txt")
    try:
        base = oscal.read_base_text(open(base_file, encoding="utf-8").read())
    except (OSError, ValueError):
        base = None
    if oscal.read_points(page):
        if base is not None and oscal.same_base(base, vals):
            keep = page
        else:
            print("  (The on-screen points in the last backup were made against other starting")
            print("   values, so they aren't carried over.)")
buf = bytearray(open(src, "rb").read())
percal.strip(buf)
oscal.strip(buf)
try:
    oscal.apply(buf, vals, keep_record=keep)
except ValueError as e:
    print(f"  [X] Can't apply the on-screen calibration build: {e}")
    sys.exit(1)
open(dst, "wb").write(buf)
print("  On-screen calibration build. Starting line per chamber (tools\\per_chamber_calibration.txt):")
for line in percal.describe(vals):
    print("    " + line)
