# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Step 4 pre-check: make sure backups/MY_MOD_90C.bin is this kit version's build.

Usage: python update_mymod.py <MY_MOD_90C.bin>
An image built by an older kit is brought up to date in place (your saved settings
are kept). Anything not recognized -> exit 1 (run step 3 again).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kitlog  # noqa: E402
kitlog.start()                # copies this tool's output to the board's session_log.txt
import check_backup as cb  # noqa: E402

path = sys.argv[1]
data = open(path, "rb").read()
if len(data) != cb.SIZE:
    print("  [X] This board's saved mod image is damaged. Run step 3 again.")
    sys.exit(1)
result = cb.build_mod_from(data)
if result is None:
    print("  [X] This board's saved mod image doesn't match this kit. Run step 3 again.")
    sys.exit(1)
if result[2] != data:
    with open(path, "wb") as f:
        f.write(result[2])
    print("  Updated your saved mod image to this kit version (settings kept).")
sys.exit(0)
