# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Firmware mismatch package (step 3).

When step 3 finds that a dryer's PROGRAM CODE is a version this kit doesn't know, the
backup it just read is exactly what the developer needs to add support for it. This
makes a ready-to-send package of it, in the board's backup folder:

  backups\\<board>\\FIRMWARE MISMATCH\\
      FIRMWARE MISMATCH REPORT.txt           checksums and what to do; safe to post publicly
      FauxPi-firmware-mismatch-<id>.zip      the report + the dryer's firmware: send PRIVATELY

What the firmware file holds: Creality's program code, plus the dryer's own saved settings
(temperatures and times). No serial number, no user name, nothing personal. The chip's
unique ID is not in it, and the report leaves out the board folder name and any computer
paths. It is still Creality's code, so it must not be posted publicly.

Usage (step 3 calls it): python mismatch.py <dump.bin> <backups dir>
"""
import hashlib
import os
import sys
import time
import zipfile

SIZE = 128 * 1024
# Areas that hold data, not code, in the build this kit supports (see check_backup.py).
DATA_AREAS = [(0x1DDD0, 0x1DDF4), (0x1F800, SIZE)]

# Factory builds we know of: whole-image sha256 -> name.
KNOWN = {
    "eaf47944c9102b2e1ff658e3824a0d5f3b94e74d69927b4cb3a9d7d6a2aff69e":
        "the factory build this kit supports",
    "12419a71301a1e59f252a040ea9dd440584aebcc3ee143efc84ad98dcc55224e":
        "Creality's NEWER factory build (seen on a US 120 V unit; reported by leanking)",
}
FOLDER = "FIRMWARE MISMATCH"
REPORT = "FIRMWARE MISMATCH REPORT.txt"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def code_sha(b):
    out, prev = bytearray(), 0
    for a, e in DATA_AREAS:
        out += b[prev:a]
        prev = e
    return sha(bytes(out + b[prev:]))


def name_of(data):
    return KNOWN.get(sha(data), "not a build we know yet")


def report_text(data, kitver):
    full = sha(data)
    lines = [
        "FAUX PI - FIRMWARE MISMATCH REPORT",
        "==================================",
        f"Made        : {time.strftime('%Y-%m-%d %H:%M')}",
        f"Kit         : {kitver or 'unknown'}",
        "Dryer       : Creality Space Pi X4 Lite (GD32F303)",
        f"Size        : {len(data)} bytes" + ("" if len(data) == SIZE else "  (NOT a full 128 KB read)"),
        f"sha256      : {full}",
        f"Code sha256 : {code_sha(data)}   (settings areas left out)",
        f"Build       : {name_of(data)}",
        "",
        "Step 3 found that this dryer's program code is a different version from the one",
        "this kit was made for. Nothing was changed on the dryer. Don't run step 4.",
        "",
        "HOW TO HELP ADD SUPPORT FOR YOUR DRYER",
        "  1. Public (GitHub): open New issue > Firmware mismatch and paste or attach THIS",
        "     REPORT only. It holds checksums, nothing private.",
        "  2. Private: send the zip in the same folder to whoever gave you the kit (the",
        "     developer will reply with a private way to send it). NEVER attach the zip or",
        "     any .bin file to a GitHub issue, forum or chat: it is Creality's firmware.",
        "",
        "What the zip holds: this report and your dryer's firmware as read by step 3:",
        "Creality's program code plus your dryer's saved settings (temperatures and",
        "times). No serial number, no names, nothing from your computer.",
    ]
    return "\n".join(lines) + "\n"


def make(dump_path, backups, kitver=None):
    """Write the report and the zip. Returns (folder, zip path)."""
    data = open(dump_path, "rb").read()
    kitver = kitver if kitver is not None else os.environ.get("KITVER", "")
    folder = os.path.join(backups, FOLDER)
    os.makedirs(folder, exist_ok=True)
    text = report_text(data, kitver)
    with open(os.path.join(folder, REPORT), "w", encoding="utf-8", newline="\r\n") as f:
        f.write(text)
    sid = sha(data)[:8]
    zpath = os.path.join(folder, f"FauxPi-firmware-mismatch-{sid}.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(REPORT, text.replace("\n", "\r\n"))
        z.writestr(f"dryer-firmware-{sid}.bin", data)
    return folder, zpath


if __name__ == "__main__":
    f, z = make(sys.argv[1], sys.argv[2])
    print(f"  Made {z}")
