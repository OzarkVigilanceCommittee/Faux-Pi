# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Step 7 and the starting values on the dryer, with the fake ST-Link (no firmware needed).

  1. readings are converted with the values on the dryer, so saving twice changes nothing
  2. the same readings with a typo fixed, before or after a flash, give the right values
  3. new readings after a flash use the new values
  4. a dryer with its owner's values: step 4 says so before the kit's own go on
  5. restore refuses a factory backup that was damaged on disk
  6. a dryer's label stays out of the logs
It works in a copy of the kit. Run: python dev/ci/test_calibration.py   (exit 0 = all passed)
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_points as tp  # noqa: E402

TMP = tempfile.mkdtemp(prefix="fauxpi-cal-")
KIT = os.path.join(TMP, "kit")
for d in ("tools", os.path.join("dev", "ci")):
    shutil.copytree(os.path.join(tp.KIT, d), os.path.join(KIT, d), ignore=shutil.ignore_patterns("__pycache__"))
tp.KIT = KIT
CAL = os.path.join(KIT, "tools", "per_chamber_calibration.txt")
CSV = os.path.join(TMP, "points.csv")
sys.path.insert(0, os.path.join(KIT, "tools"))
import percal  # noqa: E402
KITS_OWN = open(os.path.join(KIT, "tools", "per_chamber_calibration.txt"), "rb").read()


def fresh(vals=None):
    open(CAL, "wb").write(KITS_OWN)
    if vals:
        open(CAL, "w").write("".join(f"{k} = {v:.5f}\n" for k, v in vals.items()))
    if os.path.exists(CAL.replace(".txt", ".previous.txt")):
        os.remove(CAL.replace(".txt", ".previous.txt"))


def fit(error, typo=False, flashed="PC"):
    """Step 7 with a dryer that shows `error` C too much. Returns the values it saves."""
    with open(CSV, "w") as f:
        f.write("chamber,display,flashed,measured\n")
        for c in "LR":
            for d in (40, 55, 70, 85, 100):
                f.write(f"{c},{d},{flashed},{d - error - (10 if typo and (c, d) == ('L', 70) else 0)}\n")
    p = subprocess.run([sys.executable, "-I", os.path.join(KIT, "tools", "fit_calibration.py"), CSV], capture_output=True, text=True)
    if p.returncode:
        raise SystemExit("step 7 stopped: " + p.stdout + p.stderr)
    return percal.read_values(CAL), p.stdout


def air(on_dryer, new, side="left", shown=100):
    """Real air when the display shows `shown` with the new values, on a dryer that showed 4 C too much."""
    s = (shown + new[side + "_offset"]) / new[side + "_scale"] - 50
    return on_dryer[side + "_scale"] * (s + 50) - on_dryer[side + "_offset"] - 4


def right(on_dryer, new):
    return all(abs(air(on_dryer, new, s, t) - t) < 0.05 for s in ("left", "right") for t in (50, 100))


def main():
    a, own = tp.A, {"left_scale": 1.15, "left_offset": 63.0, "right_scale": 1.12, "right_offset": 60.0}
    fresh()
    one, out = fit(4)
    tp.check("step 7: readings become the right values", right(a, one), out)
    two, out = fit(4)
    tp.check("step 7 again with the same readings: nothing changes", two == one, out)
    fresh()
    fit(4, typo=True)
    fixed, out = fit(4)
    tp.check("a typo, fixed before the flash", right(a, fixed), out)

    fresh()
    bad, _ = fit(4, typo=True)
    rc, out, _ = tp.flash(tp.build(a, None, True), tp.build(bad, None, True), TMP)
    fixed, out2 = fit(4)
    tp.check("a typo, fixed after the flash", rc == 0 and right(a, fixed) and "used for them last time" in out2, out + out2)
    rc, out, _ = tp.flash(tp.build(bad, None, True), tp.build(fixed, None, True), TMP)
    s = percal.read_values(CAL)
    new, out2 = fit(1)
    k = (100 + new["left_offset"]) / new["left_scale"] - 50
    tp.check("new readings after a flash use the values from that flash",
             rc == 0 and abs(s["left_scale"] * (k + 50) - s["left_offset"] - 1 - 100) < 0.05 and "values on the dryer" in out2, out + out2)

    fresh()
    fit(4)
    factory = tp.base_image()
    factory[percal.BL_OFF:percal.BL_OFF + 4], factory[0x0A94:0x0A98] = percal.FACTORY_924, bytes.fromhex("00004842")
    rc, out, _ = tp.flash(tp.build(one, None, True), factory, TMP)
    keep = open(CAL).read()
    tp.check("factory firmware back on: step 7 knows", rc == 0 and "# ON THE DRYER: factory" in keep, out + keep)
    fresh()
    rc, out, _ = tp.flash(tp.build(a, None, True), tp.build(a, None, True), TMP)
    tp.check("the kit's own values on the dryer: the file stays as it was", rc == 0 and open(CAL, "rb").read() == KITS_OWN, out)

    fresh()
    rc, out, _ = tp.flash(tp.build(own, None, True), tp.build(a, None, True), TMP)
    tp.check("a dryer with its owner's values: step 4 warns and shows them", rc == 0
             and "THIS DRYER HAS OTHER STARTING VALUES" in out and "left_scale = 1.15000" in out, out)
    rc, out, _ = tp.flash(tp.build(a, None, True), tp.build(own, None, True), TMP)
    tp.check("putting your own values on: no warning", rc == 0 and "OTHER STARTING VALUES" not in out, out)

    path = os.path.join(TMP, "MY_FACTORY_BACKUP.bin")
    open(path, "wb").write(tp.base_image())
    mem = os.path.join(TMP, "mem.bin")
    before = bytes(tp.build(a, None, True))
    open(mem, "wb").write(before)
    env = dict(os.environ, FAUXPI_MOCK_PYOCD=os.path.join(KIT, "dev", "ci", "mock_pyocd.py"), FAUXPI_MOCK_MEM=mem,
               FAUXPI_MOCK_SCENARIO="ok", TMPDIR=TMP, TEMP=TMP, TMP=TMP)
    p = subprocess.run([sys.executable, "-I", os.path.join(KIT, "tools", "fauxpi.py"), "write", path, "--yes"],
                       env=env, capture_output=True, text=True, errors="replace")
    tp.check("restore: a damaged factory backup isn't written", p.returncode == 1 and "is damaged" in p.stdout
             and open(mem, "rb").read() == before, p.stdout + p.stderr)

    root = os.path.join(TMP, "backups")
    uid = os.path.join(TMP, "uid.bin")
    open(uid, "wb").write(bytes([128, 0, 48, 0, 255, 255, 255, 255]) + bytes(range(1, 13)))
    env = dict(env, FAUXPI_KITLOG="1", FLASHLOG=os.path.join(TMP, "flash_log.txt"))
    seen = ""
    for typed in ("Jane Doe 42\n", ""):
        p = subprocess.run([sys.executable, "-I", os.path.join(KIT, "tools", "board.py"), "select", uid, root,
                            os.path.join(TMP, "board.sh"), "--new"], input=typed, env=env, capture_output=True, text=True)
        seen += p.stdout
    text = open(os.path.join(TMP, "session_log.txt"), encoding="utf-8").read()
    tp.check("a dryer's label is on the screen, not in the log", "(Jane Doe 42)" in seen and "Jane Doe" not in text
             and "<label>" in text, seen + text)
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"  {tp.RUN[0] - len(tp.FAILS)} passed, {len(tp.FAILS)} failed")
    return 1 if tp.FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
