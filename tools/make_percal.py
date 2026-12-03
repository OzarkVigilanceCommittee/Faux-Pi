# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Build the per-chamber calibration image for step 4.

Usage: python make_percal.py <MY_MOD_90C.bin> <output.bin>
Reads tools/per_chamber_calibration.txt (falls back to the test unit's values).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kitlog  # noqa: E402
kitlog.start()                # copies this tool's output to the board's session_log.txt
import percal  # noqa: E402

src, dst = sys.argv[1], sys.argv[2]
try:
    vals = percal.read_values()
except ValueError as e:
    print(f"  [X] per_chamber_calibration.txt: {e}")
    sys.exit(1)
buf = bytearray(open(src, "rb").read())
percal.strip(buf)
try:
    percal.apply(buf, vals)
except ValueError as e:
    print(f"  [X] Can't apply per-chamber calibration: {e}")
    sys.exit(1)
open(dst, "wb").write(buf)
print("  Per-chamber calibration from tools\\per_chamber_calibration.txt:")
for line in percal.describe(vals):
    print("    " + line)
