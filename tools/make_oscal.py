# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Build the on-screen calibration image for step 4 (beta).

Usage: python make_oscal.py <MY_MOD_90C.bin> <output.bin> [ONSCREEN_POINTS.bin]
Base line per chamber: tools/per_chamber_calibration.txt (falls back to the test unit's values).
Points saved on the dryer are carried over by the flasher when it writes the image.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oscal  # noqa: E402
import percal  # noqa: E402

src, dst = sys.argv[1], sys.argv[2]
keep = None
if len(sys.argv) > 3 and os.path.isfile(sys.argv[3]):
    page = open(sys.argv[3], "rb").read()
    if oscal.read_points(page):
        keep = page
try:
    vals = percal.read_values()
except ValueError as e:
    print(f"  [X] per_chamber_calibration.txt: {e}")
    sys.exit(1)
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
