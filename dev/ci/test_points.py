# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Step 4's on-screen points rule, with the fake ST-Link (no firmware needed).

The fake chip holds a SYNTHETIC image: blank flash with only the factory bytes
the on-screen patch hooks into, so oscal.apply() works on it. Checks:
  1. dryer has points, same starting values  -> points kept
  2. dryer has points, new starting values   -> points cleared, message shown
  3. dryer has no points, backup copy made against the same values -> reused
  4. backup copy made against other values   -> not carried over
  5. heater limits the dryer found for itself -> always kept, never brought back from an old image
Run: python dev/ci/test_points.py   (exit 0 = all passed)
"""
import os
import struct
import subprocess
import sys
import tempfile

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KIT, "tools"))
import oscal  # noqa: E402
import uartstat  # noqa: E402
import j26cmd  # noqa: E402
import safetystops  # noqa: E402
import heaterlimits  # noqa: E402

A = {"left_scale": 1.11219, "left_offset": 59.36770, "right_scale": 1.09486, "right_offset": 57.69876}
B = {"left_scale": 1.10000, "left_offset": 58.00000, "right_scale": 1.12000, "right_offset": 61.00000}
FAILS = []


def base_image():
    img = bytearray(b"\xff" * 0x20000)
    img[0:8] = (0x20001000).to_bytes(4, "little") + (0x08000101).to_bytes(4, "little")
    for o, (old, new) in oscal.HOOKS.items():
        img[o:o + 4] = old
    for o, (old, new) in j26cmd.EXT_SITES.items():     # the remote panel's hooks
        if img[o:o + len(old)] == b"\xff" * len(old):
            img[o:o + len(old)] = old
    for o, (old, new) in safetystops.SITES.items():
        img[o:o + len(old)] = old
    return img


def points_page(left, right):
    page = bytearray(b"\xff" * oscal.REC_PAGE)
    page[0:4] = struct.pack("<I", oscal.REC_MAGIC)
    page[4], page[5], page[6], page[7] = len(left), len(right), 0, 0
    for c, pts in ((0, left), (1, right)):
        for i, (s, d) in enumerate(pts):
            o = 8 + c * oscal.MAXPTS * 8 + 8 * i
            page[o:o + 8] = struct.pack("<2f", s, d)
    for c in (0, 1):            # unused slots: zero, as the firmware leaves them
        for i in range(len(left if c == 0 else right), oscal.MAXPTS):
            o = 8 + c * oscal.MAXPTS * 8 + 8 * i
            page[o:o + 8] = b"\0" * 8
    page[oscal.REC_LEN - 4:oscal.REC_LEN] = struct.pack("<I", oscal._crc(bytes(page[:oscal.REC_LEN - 4])))
    assert oscal.read_points(page), "test record didn't decode"
    return bytes(page)


def build(vals, page=None, uart=False):
    img = base_image()
    oscal.apply(img, vals, keep_record=page)
    if uart:
        uartstat.apply(img)       # the J26 status line changes one call in the on-screen code
        j26cmd.apply(img)         # and J26 commands change it again
        safetystops.apply(img)    # the safety stops go on last
    return img


def flash(dryer, image, tmp):
    mem, imgf = os.path.join(tmp, "mem.bin"), os.path.join(tmp, "image.bin")
    open(mem, "wb").write(dryer)
    open(imgf, "wb").write(image)
    env = dict(os.environ, FAUXPI_MOCK_PYOCD=os.path.join(KIT, "dev", "ci", "mock_pyocd.py"),
               FAUXPI_MOCK_MEM=mem, FAUXPI_MOCK_SCENARIO="ok", TMPDIR=tmp, TEMP=tmp, TMP=tmp)
    p = subprocess.run([sys.executable, "-I", os.path.join(KIT, "tools", "fauxpi.py"), "write", imgf, "--yes"],
                       env=env, capture_output=True, text=True, errors="replace")
    return p.returncode, p.stdout + p.stderr, open(mem, "rb").read()


RUN = [0]


def check(name, ok, out=""):
    RUN[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name)
    if not ok:
        FAILS.append(name)
        print(out[-1500:])


def main():
    pts = points_page([(45.0, 1.0), (75.0, 2.0)], [(50.0, -1.0)])
    with tempfile.TemporaryDirectory() as tmp:
        rc, out, mem = flash(build(A, pts), build(A), tmp)
        got = oscal.read_points(mem[oscal.REC_OFF:oscal.REC_OFF + oscal.REC_PAGE])
        check("same starting values: dryer's points kept", rc == 0 and got and len(got[0]) == 2
              and "Keeping the dryer's 2 left / 1 right" in out, out)

        rc, out, mem = flash(build(A, pts), build(B), tmp)
        got = oscal.read_points(mem[oscal.REC_OFF:oscal.REC_OFF + oscal.REC_PAGE])
        check("new starting values: dryer's points cleared", rc == 0 and got is None
              and "CLEARING the dryer's 2 left / 1 right" in out, out)

        rc, out, mem = flash(build(A), build(A, pts), tmp)      # image carries the backup copy
        got = oscal.read_points(mem[oscal.REC_OFF:oscal.REC_OFF + oscal.REC_PAGE])
        check("dryer has none: backup copy (same values) reused", rc == 0 and got and len(got[1]) == 1
              and "using the ones from this computer's backup" in out, out)

        rc, out, mem = flash(build(A, pts, True), build(A, None, True), tmp)
        got = oscal.read_points(mem[oscal.REC_OFF:oscal.REC_OFF + oscal.REC_PAGE])
        check("with the J26 status line on both: dryer's points kept", rc == 0 and got and len(got[0]) == 2
              and "Keeping the dryer's 2 left / 1 right" in out, out)

        rc, out, mem = flash(build(A, pts, False), build(A, None, True), tmp)
        got = oscal.read_points(mem[oscal.REC_OFF:oscal.REC_OFF + oscal.REC_PAGE])
        check("adding the J26 status line: dryer's points kept", rc == 0 and got and len(got[0]) == 2
              and "Keeping the dryer's 2 left / 1 right" in out, out)

        # heater limits found by the dryer (the points' page, second half)
        def limits(img, *recs):
            for k, r in enumerate(recs):
                r = b"HTL1" + bytes(r)
                img[heaterlimits.OFF + 16 * k:heaterlimits.OFF + 16 * k + 16] = r + struct.pack("<I", oscal._crc(r))
            return img
        first, last = (118, 121, 130, 130, 0, 0, 0, 0), (116, 119, 110, 125, 1, 0, 98, 0)
        want = {"left": (116, 119, 1, 98), "right": (110, 125, 0, 0)}
        for name, dryer, image, points in (
                ("same starting values", limits(build(A, pts, True), first, last), build(A, None, True), 2),
                ("new starting values", limits(build(A, pts, True), first, last), build(B, None, True), 0),
                ("no points on the dryer", limits(build(A, None, True), first, last), build(A, None, True), 0),
                ("backup points, old limits in the image", limits(build(A, None, True), first, last),
                 limits(build(A, pts, True), (100, 100, 100, 100, 0, 0, 0, 0)), 2)):
            rc, out, mem = flash(dryer, image, tmp)
            got = oscal.read_points(mem[oscal.REC_OFF:oscal.REC_OFF + oscal.REC_PAGE])
            check(f"heater limits kept: {name}", rc == 0 and heaterlimits.read(heaterlimits.area(mem)) == want
                  and (len(got[0]) if got else 0) == points and "Keeping the heater limits" in out, out)
        rc, out, mem = flash(build(A, pts, True), limits(build(A, None, True), last), tmp)
        check("no heater limits on the dryer: none from the image", rc == 0
              and heaterlimits.area(mem) == b"\xff" * 0x400 and "Keeping the heater limits" not in out, out)
        bad = limits(build(A, None, True), first, last)
        bad[heaterlimits.OFF + 20] ^= 1
        rc, out, mem = flash(bad, build(A, None, True), tmp)
        check("damaged record: the one before it counts", rc == 0
              and heaterlimits.read(heaterlimits.area(mem)) == {"left": (118, 121, 0, 0), "right": (130, 130, 0, 0)}, out)

        # make_oscal: backup copy made against other values is not carried over
        bk = os.path.join(tmp, "bk")
        os.makedirs(bk)
        open(os.path.join(bk, "ONSCREEN_POINTS.bin"), "wb").write(pts)
        open(os.path.join(bk, "ONSCREEN_BASE.txt"), "w").write(oscal.base_text(B))
        src, dst = os.path.join(tmp, "mod.bin"), os.path.join(tmp, "os.bin")
        open(src, "wb").write(base_image())
        cal = os.path.join(KIT, "tools", "per_chamber_calibration.txt")
        p = subprocess.run([sys.executable, "-I", os.path.join(KIT, "tools", "make_oscal.py"), src, dst,
                            os.path.join(bk, "ONSCREEN_POINTS.bin")], capture_output=True, text=True)
        img = open(dst, "rb").read() if os.path.exists(dst) else b""
        check("make_oscal: backup points made against other values not carried over",
              p.returncode == 0 and img and oscal.read_points(img[oscal.REC_OFF:oscal.REC_OFF + oscal.REC_PAGE]) is None
              and "aren't carried over" in p.stdout, p.stdout + p.stderr)
        open(os.path.join(bk, "ONSCREEN_BASE.txt"), "w").write(
            oscal.base_text(__import__("percal").read_values(cal)))
        p = subprocess.run([sys.executable, "-I", os.path.join(KIT, "tools", "make_oscal.py"), src, dst,
                            os.path.join(bk, "ONSCREEN_POINTS.bin")], capture_output=True, text=True)
        img = open(dst, "rb").read()
        check("make_oscal: backup points made against the same values carried over",
              p.returncode == 0 and oscal.read_points(img[oscal.REC_OFF:oscal.REC_OFF + oscal.REC_PAGE]) is not None,
              p.stdout + p.stderr)
    print(f"  {RUN[0] - len(FAILS)} passed, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
