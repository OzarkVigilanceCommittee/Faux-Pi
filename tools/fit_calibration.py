# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Fit per-chamber calibration from thermocouple points and write per_chamber_calibration.txt.

Usage: python fit_calibration.py [calibration_points.csv]
"""
import datetime
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kitlog  # noqa: E402
kitlog.start()                # copies this tool's output to the board's session_log.txt
import dryercal  # noqa: E402
import percal  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
csv_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "calibration_points.csv")

try:
    current = percal.read_values()
except ValueError:
    current = dict(percal.DEFAULTS)

rows, pts, readings = [], {"L": [], "R": []}, set()
for n, line in enumerate(open(csv_path, encoding="utf-8", errors="replace"), 1):
    line = line.split("#", 1)[0].strip()
    if not line or line.lower().startswith("chamber"):
        continue
    parts = [p.strip() for p in line.split(",")]
    if len(parts) != 4:
        print(f"  [X] line {n}: expected 4 values, got: {line}")
        sys.exit(1)
    ch, disp, flashed, meas = parts
    ch = ch.upper()[:1]
    if ch not in pts:
        print(f"  [X] line {n}: chamber must be L or R")
        sys.exit(1)
    disp, meas = float(disp), float(meas)
    if flashed.upper() == "PC":
        readings.add(f"{ch}:{disp:g}:{meas:g}")
        rows.append((ch, disp, None, meas))
    else:
        rows.append((ch, disp, float(flashed), meas))

# PC readings were taken with the values ON THE DRYER. Those are not the ones in the file once
# step 7 has saved new ones, or the correction would be added twice (see dryercal.py).
on_dryer = dryercal.on_dryer() or current
used, before = dryercal.used()
again = bool(used and readings and 2 * len(readings & before) >= len(readings))
base = used if again else on_dryer              # the same readings again, for example with a typo fixed
if readings:
    print("  Your PC readings are converted with the values " +
          ("used for them last time:" if again else "on the dryer:"))
    print(f"    {dryercal.say(base)}")
for ch, disp, flashed, meas in rows:
    side = "left" if ch == "L" else "right"
    if flashed is not None:
        S = disp - flashed
    elif base == "factory":
        S = disp
    else:
        S = (disp + base[side + "_offset"]) / base[side + "_scale"] - 50.0
    pts[ch].append((S, meas))

vals, report = {}, []
for ch, side in (("L", "left"), ("R", "right")):
    p = pts[ch]
    if len(p) < 3:
        print(f"  [X] {side} chamber: need at least 3 points, have {len(p)}")
        sys.exit(1)
    xs = [s for s, _ in p]
    if max(xs) - min(xs) < 20:
        print(f"  [X] {side} chamber: points should span at least 20 C")
        sys.exit(1)
    mx = sum(xs) / len(xs)
    my = sum(m for _, m in p) / len(p)
    a = sum((s - mx) * (m - my) for s, m in p) / sum((s - mx) ** 2 for s in xs)
    b = my - a * mx
    k, c = a, 50 * a - b
    vals[side + "_scale"], vals[side + "_offset"] = k, c
    worst = max(abs(a * s + b - m) for s, m in p)
    report.append(f"#   {side:5s}: real = {a:.4f} x S {b:+.2f}  ({len(p)} points, worst fit error {worst:.1f} C)")
    print(f"  {side:5s}: real = {a:.4f} x factory reading {b:+.2f}   ({len(p)} points, worst fit error {worst:.1f} C)")

lo, hi = percal.LIMITS["scale"]
lo2, hi2 = percal.LIMITS["offset"]
for side in ("left", "right"):
    if not (lo <= vals[side + "_scale"] <= hi and lo2 <= vals[side + "_offset"] <= hi2):
        print(f"  [X] {side} result is outside the allowed range - check your readings.")
        sys.exit(1)

if os.path.isfile(percal.CAL_FILE):
    shutil.copyfile(percal.CAL_FILE, percal.CAL_FILE.replace(".txt", ".previous.txt"))
with open(percal.CAL_FILE, "w", encoding="utf-8", newline="\r\n") as f:
    f.write("# Per-chamber temperature calibration\n")
    f.write(f"# Fitted {datetime.datetime.now():%Y-%m-%d %H:%M} from {os.path.basename(csv_path)}:\n")
    f.write("\n".join(report) + "\n")
    f.write("# displayed = scale x (factory reading + 50) - offset\n")
    f.write("# Previous values saved as per_chamber_calibration.previous.txt\n\n")
    for key in ("left_scale", "left_offset", "right_scale", "right_offset"):
        f.write(f"{key:12s} = {vals[key]:.5f}\n")
    f.write("\n".join(dryercal.footer(on_dryer, base if readings else None, readings)) + "\n")
print("  Saved tools\\per_chamber_calibration.txt")
