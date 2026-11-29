# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Faux Pi flasher: read and write the Space Pi X4 Lite firmware over SWD.

  fauxpi.py read  OUT.bin                     read the whole 128 KB flash to a file
  fauxpi.py write IMAGE.bin [--calibrate N]   flash IMAGE (+ optional offset), then
                                                  read it back and compare every byte
  fauxpi.py uid   OUT.bin                     read the chip's ID block (20 bytes from
                                                  0x1FFFF7E0: flash size + 96-bit unique ID)
  fauxpi.py selftest                          check this install without a board

Uses pyOCD (Apache-2.0) through its documented command line, with an ST-Link.
Exit code 0 = done and verified; anything else = not done.
Part of the Faux Pi, MIT license (see LICENSE.txt).
"""
import argparse
import hashlib
import os
import struct
import subprocess
import sys
import tempfile

TARGET = "gd32f303cb"
MCU_FLASH_START = 0x08000000
MCU_FLASH_BYTES = 128 * 1024
SWD_KHZ = 500
SENSOR_C_ADDR = 0x0A94            # float32: T = raw * 200 / 2^20 - CAL; factory 50.0
SENSOR_C_FACTORY = 50.0
OFFSET_LIMIT = 30.0
UID_BLOCK = 0x1FFFF7E0       # flash size (KB), SRAM size, reserved, 96-bit unique ID             # the kit's step 4 limits this further (-30..+11)

if os.name == "nt":
    os.system("")            # turn on color codes in the Windows console
GREEN, YEL, RED, BOLD, RST = "\033[92m", "\033[93m", "\033[91m", "\033[1m", "\033[0m"


def say(text, color=""):
    print(f"{color}{text}{RST if color else ''}", flush=True)


def fail(text):
    say(text, RED)
    sys.exit(1)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def pyocd(*args):
    """Run pyOCD from this Python install; return its exit code."""
    # pyocd_run.py = `python -m pyocd` minus a harmless SVD-loader traceback.
    runner = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pyocd_run.py")
    cmd = [sys.executable, "-I", runner, *args]
    say("  > pyocd " + " ".join(args))
    proc = subprocess.run(cmd)
    return proc.returncode


def has_size(path, size):
    return os.path.isfile(path) and os.path.getsize(path) == size


def temp_file(tag):
    fd, path = tempfile.mkstemp(prefix=f"dfk_{tag}_", suffix=".bin")
    os.close(fd)
    return path


def read_board(dest):
    if os.path.exists(dest):
        os.remove(dest)
    rc = pyocd("cmd", "-t", TARGET, "-f", f"{SWD_KHZ}k",
               "-c", f"savemem {MCU_FLASH_START:#x} {MCU_FLASH_BYTES} {dest.replace(os.sep, '/')}",
               "-c", "reset")
    if rc or not has_size(dest, MCU_FLASH_BYTES):
        return None
    return open(dest, "rb").read()


def load_image(path):
    if not os.path.isfile(path):
        fail(f"  [X] File not found: {path}")
    data = open(path, "rb").read()
    if len(data) != MCU_FLASH_BYTES:
        fail(f"  [X] {os.path.basename(path)} is {len(data)} bytes; expected {MCU_FLASH_BYTES}.")
    if data in (b"\xff" * MCU_FLASH_BYTES, b"\x00" * MCU_FLASH_BYTES):
        fail(f"  [X] {os.path.basename(path)} is blank.")
    return bytearray(data)


def with_calibration(buf, offset):
    """Display reads (factory value + offset): store CAL = 50.0 - offset."""
    if offset is None or offset == 0:
        return buf
    if abs(offset) > OFFSET_LIMIT:
        fail(f"  [X] Calibration {offset:+g} is outside -{OFFSET_LIMIT:g}..+{OFFSET_LIMIT:g}.")
    (now,) = struct.unpack("<f", bytes(buf[SENSOR_C_ADDR:SENSOR_C_ADDR + 4]))
    if bytes(buf[0x0924:0x0928]) != bytes.fromhex("9fed5b0a"):
        fail("  [X] This image has the per-chamber calibration. Use calibration 0 with it.")
    if now != SENSOR_C_FACTORY:
        fail(f"  [X] This image already has a calibration ({SENSOR_C_FACTORY - now:+g}). Use 0 with it.")
    buf[SENSOR_C_ADDR:SENSOR_C_ADDR + 4] = struct.pack("<f", SENSOR_C_FACTORY - offset)
    return buf


def cmd_read(args):
    say("  Reading the dryer's firmware (about 15 seconds)...", YEL)
    data = read_board(os.path.abspath(args.out))
    if data is None:
        fail("  [X] Read failed. Check the 4 wires and that the dryer is unplugged.")
    say(f"  Saved {args.out}", GREEN)
    say(f"  sha256 {sha256(data)}")
    return 0


def cmd_uid(args):
    out = os.path.abspath(args.out)
    if os.path.exists(out):
        os.remove(out)
    rc = pyocd("cmd", "-t", TARGET, "-f", f"{SWD_KHZ}k",
               "-c", f"savemem {UID_BLOCK:#x} 20 {out.replace(os.sep, '/')}", "-c", "reset")
    if rc or not has_size(out, 20):
        fail("  [X] Couldn't read the chip's ID. Check the 4 wires.")
    return 0


def keep_onscreen_points(buf):
    """For an on-screen-calibration image: copy the points already saved on the dryer
    (flash page 0x0801F000) into the image, so re-flashing doesn't lose them."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import oscal  # noqa: E402
    if not oscal.is_patched(buf):
        return buf
    page_file = temp_file("points")
    try:
        say("  Reading the on-screen calibration points already on the dryer...", YEL)
        rc = pyocd("cmd", "-t", TARGET, "-f", f"{SWD_KHZ}k", "-c",
                   f"savemem {MCU_FLASH_START + oscal.REC_OFF:#x} {oscal.REC_PAGE} {page_file.replace(os.sep, '/')}")
        page = open(page_file, "rb").read() if not rc and has_size(page_file, oscal.REC_PAGE) else None
    finally:
        if os.path.exists(page_file):
            os.remove(page_file)
    if page is None:
        fail("  [X] Couldn't read the dryer's saved points. Check the wires and run this step again.")
    pts = oscal.read_points(page)
    if pts:
        buf[oscal.REC_OFF:oscal.REC_OFF + oscal.REC_PAGE] = page
        say(f"  Keeping {len(pts[0])} left / {len(pts[1])} right on-screen points.", GREEN)
    elif oscal.read_points(buf[oscal.REC_OFF:oscal.REC_OFF + oscal.REC_PAGE]):
        say("  The dryer has no saved points; using the ones from this computer's backup.", YEL)
    else:
        say("  No on-screen points saved yet.")
    return buf


def cmd_write(args):
    image = bytes(keep_onscreen_points(with_calibration(load_image(args.image), args.calibrate)))
    say("")
    say("  =====================================================================", RED)
    say("   ABOUT TO OVERWRITE THE DRYER'S FIRMWARE", RED + BOLD)
    say(f"   File       : {os.path.basename(args.image)}", RED)
    if args.calibrate:
        say(f"   Calibration: {args.calibrate:+g} C", RED)
    say(f"   sha256     : {sha256(image)}", RED)
    say("   The dryer must be UNPLUGGED from the wall. Don't touch the wires")
    say("   until this finishes (10-30 seconds).")
    say("  =====================================================================", RED)
    if not args.yes:
        if input("  Type 1 and press Enter to flash (anything else cancels): ").strip() != "1":
            say("  Canceled. Nothing was written.", YEL)
            return 3

    tmp = temp_file("write")
    back = temp_file("verify")
    try:
        with open(tmp, "wb") as f:
            f.write(image)
        say("  Writing...", YEL)
        if pyocd("flash", "-t", TARGET, "-f", f"{SWD_KHZ}k",
                 "--base-address", f"{MCU_FLASH_START:#x}", tmp) != 0:
            fail("  [X] Writing failed. Re-seat the wires and run this step again.\n"
                 "      (A half-written dryer is fine: it can always be flashed again.)")
        say("  Reading it back to check every byte...", YEL)
        got = read_board(back)
        if got != image:
            fail("  [X] VERIFY FAILED: what's on the dryer doesn't match the file.\n"
                 "      Re-seat the wires and run this step again.")
        say("  [OK] Verified: all 131072 bytes match.", GREEN)
        return 0
    finally:
        for p in (tmp, back):
            if os.path.exists(p):
                os.remove(p)


def cmd_selftest(_args):
    buf = bytearray(b"\xff" * MCU_FLASH_BYTES)
    buf[SENSOR_C_ADDR:SENSOR_C_ADDR + 4] = struct.pack("<f", SENSOR_C_FACTORY)
    buf[0x0924:0x0928] = bytes.fromhex("9fed5b0a")
    with_calibration(buf, 7)
    assert struct.unpack("<f", bytes(buf[SENSOR_C_ADDR:SENSOR_C_ADDR + 4]))[0] == 43.0
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import check_backup  # noqa: F401,E402
    import percal  # noqa: F401,E402
    import pyocd as _p  # noqa: E402
    runner = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pyocd_run.py")
    rc = subprocess.run([sys.executable, "-I", runner, "--version"],
                        stdout=subprocess.DEVNULL).returncode
    assert rc == 0, "tools/pyocd_run.py didn't start pyOCD"
    say(f"  [OK] Self-test passed (pyOCD {_p.__version__}).", GREEN)
    return 0


def main():
    parser = argparse.ArgumentParser(prog="fauxpi", description="Faux Pi flasher")
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("read")
    r.add_argument("out")
    w = sub.add_parser("write")
    w.add_argument("image")
    w.add_argument("--calibrate", type=float, default=None)
    w.add_argument("--yes", action="store_true", help="skip the confirmation")
    u = sub.add_parser("uid")
    u.add_argument("out")
    sub.add_parser("selftest")
    args = parser.parse_args()
    return {"read": cmd_read, "write": cmd_write, "uid": cmd_uid,
            "selftest": cmd_selftest}[args.cmd](args)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        say("\n  Stopped.", YEL)
        sys.exit(130)
