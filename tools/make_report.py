# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Write "TEST REPORT.txt" for sending back to whoever gave you this kit.

Usage: python make_report.py <kit folder> <kit version> [<board folder> <board id>]

Collects only kit/firmware facts (no personal paths, no firmware files):
kit version, backup check result, flash log, firmware checksums, tool versions.
Leaves blanks for what you saw on the dryer.
"""
import datetime
import hashlib
import os
import platform
import sys

root, kitver = sys.argv[1], sys.argv[2]
bk = sys.argv[3] if len(sys.argv) > 3 else os.path.join(root, "backups")
board = sys.argv[4] if len(sys.argv) > 4 else "(not recorded)"


def sha(path):
    try:
        return hashlib.sha256(open(path, "rb").read()).hexdigest()
    except OSError:
        return "(not present)"


def read(path, default="(not present)"):
    try:
        return open(path, encoding="utf-8", errors="replace").read().strip() or "(empty)"
    except OSError:
        return default


try:
    import pyocd
    pyocd_ver = pyocd.__version__
except Exception:  # noqa: BLE001
    pyocd_ver = "(not installed)"

MEANING = {
    "STOCK_MATCH": "exact factory firmware this kit was made for",
    "SETTINGS_ONLY": "same factory code, only saved settings differ (normal)",
    "ALREADY_MOD": "a temperature mod was already on the dryer when backed up",
    "DIFFERENT": "program code differs from the known factory version - STOP",
    "UNREADABLE": "backup read failed",
}
status = read(os.path.join(bk, "backup_status.txt"))
try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import percal
    v = percal.read_values()
    percal_line = (f"left scale {v['left_scale']:.4f} offset {v['left_offset']:.3f} | "
                   f"right scale {v['right_scale']:.4f} offset {v['right_offset']:.3f}")
except Exception as e:  # noqa: BLE001
    percal_line = f"(couldn't read: {e})"
try:
    import oscal
    pts = oscal.read_points(open(os.path.join(bk, "ONSCREEN_POINTS.bin"), "rb").read())
    fmt = lambda p: ", ".join(f"{s:.1f}:{d:+.0f}" for s, d in p) or "none"
    onscreen_line = (f"left [{fmt(pts[0])}] | right [{fmt(pts[1])}]  (reading:correction, at last backup)"
                     if pts else "(none saved at last backup)")
except OSError:
    onscreen_line = "(none saved at last backup)"
except Exception as e:  # noqa: BLE001
    onscreen_line = f"(couldn't read: {e})"

try:
    import heaterlimits
    limits_line = heaterlimits.text(heaterlimits.read(open(os.path.join(bk, heaterlimits.FILE), "rb").read())) + "  (at last backup)"
except OSError:
    limits_line = "none saved at last backup"
except Exception as e:  # noqa: BLE001
    limits_line = f"(couldn't read: {e})"

out = f"""FAUX PI - TEST REPORT
===================================
Faux Pi by OzarkVigilanceCommittee
Generated : {datetime.datetime.now():%Y-%m-%d %H:%M}
Kit       : version {kitver}
Dryer     : Creality Space Pi X4 Lite (GD32F303)
Board ID  : {board}

--- Automatic info (don't edit) ---------------------------------------
Backup check      : {status}  ({MEANING.get(status, '?')})
Factory backup    : sha256 {sha(os.path.join(bk, 'MY_FACTORY_BACKUP.bin'))}
Mod image (base)  : sha256 {sha(os.path.join(bk, 'MY_MOD_90C.bin'))}
Mod image (per-ch): sha256 {sha(os.path.join(bk, 'MY_MOD_90C_PERCHAMBER.bin'))}
Mod image (onscr.): sha256 {sha(os.path.join(bk, 'MY_MOD_90C_ONSCREEN.bin'))}
On-screen points  : {onscreen_line}
Per-chamber values: {percal_line}
Heater limits     : {limits_line}
System            : {platform.platform()}
Python / pyOCD    : {platform.python_version()} / {pyocd_ver}

Flash log:
{read(os.path.join(bk, 'flash_log.txt'), '(no flashes logged yet)')}

--- What you saw (please fill in) -------------------------------------
Calibration used (see flash log) :
Factory baseline before modding? (chamber / temp / hours / errors?):
Thermocouple at the spool (optional), steady readings - display / probe:
  left : 45 __/__  60 __/__  75 __/__  90 __/__
  right: 45 __/__  60 __/__  75 __/__  90 __/__

Test runs after flashing - one line each:
  chamber (L/R/both) | set temp | how long | error? (code, which side of display) | temp shown at error | notes
  R | 50 C |        |        |        |
  L | 50 C |        |        |        |
  R | 90 C |        |        |        |
  L | 90 C |        |        |        |
  both | 90 C |     |        |        |
  L | 40 C | 30 min |        |        |
  R | 40 C | 30 min |        |        |

Presets: each of the 9 shows the temperature in FILAMENT PRESETS.pdf? (y/n):

Clicking near the heater? (y/n)          :
Anything odd (smell, noise, case warping):
Photos/video of any error attached? (y/n):
Other comments:
"""
path = os.path.join(root, "TEST REPORT.txt")
with open(path, "w", encoding="utf-8", newline="\r\n") as f:
    f.write(out)
print("  Wrote: TEST REPORT.txt")
