# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Faux Pi flasher: read and write the Space Pi X4 Lite firmware over SWD.

  fauxpi.py check UID.bin                     step 2: talk to the chip, save its ID block
  fauxpi.py read  OUT.bin [--uid UID.bin]     read the whole 128 KB flash (and the ID
                                                  block) in one connection
  fauxpi.py write IMAGE.bin [--calibrate N]   flash IMAGE (+ optional offset), then
                                                  read it back and compare every byte,
                                                  all in one connection
  fauxpi.py uid   OUT.bin                     read the chip's ID block (20 bytes from
                                                  0x1FFFF7E0: flash size + 96-bit unique ID)
  fauxpi.py selftest                          check this install without a board

Uses pyOCD (Apache-2.0) through its documented command line, with an ST-Link.
Each job is ONE pyOCD connection. It starts at the fastest SWD clock that
worked last time (first time: 1800 kHz) and steps down to 950, 480 and
200 kHz if the wires can't keep up. Every read is checked for size and every
write is read back and compared, so a fast clock can't slip a bad byte past.
Set FAUXPI_SWD_KHZ=480 (for example) to force one speed.

Exit code 0 = done and verified; 4 = no ST-Link found; anything else = not done.
Part of the Faux Pi, MIT license (see LICENSE.txt).
"""
import argparse
import hashlib
import os
import re
import struct
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kitlog  # noqa: E402
from percal import BL_OFF as PERCAL_SITE, FACTORY_924 as PERCAL_SITE_FACTORY  # noqa: E402
from ui import GREEN, YEL, RED, BOLD, RST  # noqa: E402

TARGET = "gd32f303cb"
MCU_FLASH_START = 0x08000000
MCU_FLASH_BYTES = 128 * 1024
SPEEDS_KHZ = (1800, 950, 480, 200)   # ST-Link V2 clock steps, fastest first
NO_PROBE = 4
SENSOR_C_ADDR = 0x0A94            # float32: T = raw * 200 / 2^20 - CAL; factory 50.0
SENSOR_C_FACTORY = 50.0
OFFSET_LIMIT = 30.0          # the kit's step 4 limits this further (-30..+11)
UID_BLOCK = 0x1FFFF7E0       # flash size (KB), SRAM size, reserved, 96-bit unique ID



def say(text, color=""):
    print(f"{color}{text}{RST if color else ''}", flush=True)


def fail(text):
    say(text, RED)
    sys.exit(1)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


RUNNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pyocd_run.py")
SPEED_CACHE = os.path.join(tempfile.gettempdir(), "fauxpi_swd_khz.txt")


# pyOCD lines that are normal on this chip but look alarming, or show the Windows user
# folder: kept out of the window, still written to session_log.txt (kitlog.log_only).
#   "0001565 W Invalid coresight component, cidr=0x0 [rom_table]"  every connection; harmless
#   "Saved 131072 bytes to C:/Users/<name>/.../fauxpi_backup.bin"   the kit says what it saved
QUIET_LINES = re.compile(rb"^(\d+ W Invalid coresight component, cidr=0x0 \[rom_table\]"
                         rb"|Saved \d+ bytes to .*)\r?$")


def _show(data):
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()


def pyocd(*args):
    """Run pyOCD from this Python install, showing its output; return (exit code, output)."""
    # pyocd_run.py = `python -m pyocd` minus a harmless SVD-loader traceback.
    sys.stdout.flush()
    proc = subprocess.Popen([sys.executable, "-I", RUNNER, *args], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT)
    out = bytearray()
    held = b""          # start of a line that may turn out to be a QUIET_LINES line
    while True:
        chunk = proc.stdout.read1(4096)
        if not chunk:
            break
        out += chunk
        data = held + chunk
        held = b""
        *lines, rest = data.split(b"\n")
        show = bytearray()
        for ln in lines:
            if QUIET_LINES.match(ln):
                if show:
                    _show(bytes(show))
                    show = bytearray()
                kitlog.log_only(ln.decode("utf-8", "replace").rstrip("\r"))
            else:
                show += ln + b"\n"
        # pyOCD's log lines start with a time in digits, "Saved" lines with S: wait for the
        # end of those. Anything else (progress bars redrawn with \r) is shown at once.
        if rest[:1].isdigit() or rest[:1] == b"S":
            held = rest
        else:
            show += rest
        if show:
            _show(bytes(show))
    if held and not QUIET_LINES.match(held):
        _show(held)
    elif held:
        kitlog.log_only(held.decode("utf-8", "replace").rstrip("\r"))
    return proc.wait(), out.decode("utf-8", "replace")


def speeds(from_top=False):
    """Speeds to try, fastest first, starting at the one that worked last time
    (from_top: start at the fastest again, as step 2 does)."""
    forced = os.environ.get("FAUXPI_SWD_KHZ", "").strip()
    if forced.isdigit():
        return [int(forced)]
    if from_top:
        return list(SPEEDS_KHZ)
    try:
        last = int(open(SPEED_CACHE).read().strip())
    except (OSError, ValueError):
        last = SPEEDS_KHZ[0]
    return [k for k in SPEEDS_KHZ if k <= last] or [SPEEDS_KHZ[-1]]


def remember_speed(khz):
    try:
        with open(SPEED_CACHE, "w") as f:
            f.write(f"{khz}\n")
    except OSError:
        pass


def no_probe_help():
    say("  [X] No ST-Link found (the computer can't see it).", RED)


def session(commands, done, what, from_top=False, give_up=lambda: False):
    """Run pyOCD commands in ONE connection. done() says whether it worked
    (files there, bytes right). On failure, try again at the next slower clock,
    unless give_up() says more tries won't help. Returns True, False, or NO_PROBE."""
    tried = speeds(from_top)
    for i, khz in enumerate(tried):
        if i and give_up():
            return False
        if i:
            say(f"  Didn't work at {tried[i - 1]} kHz. Trying again slower ({khz} kHz)...", YEL)
        t0 = time.monotonic()
        say(f"  > pyocd cmd ({what}, SWD {khz} kHz)")
        rc, out = pyocd("cmd", "-W", "-t", TARGET, "-f", f"{khz}k",
                        *[a for c in commands for a in ("-c", c)])
        secs = time.monotonic() - t0
        if rc == 3 or "No connected debug probes" in out or "No available debug probes" in out:
            kitlog.connection(what, khz, secs, "noprobe")
            return NO_PROBE                 # pyOCD exits 3 when there's no ST-Link at all
        if rc == 0 and done():
            remember_speed(khz)
            say(f"  ({what}: {secs:.1f} s at {khz} kHz)")
            kitlog.connection(what, khz, secs)
            return True
        kitlog.connection(what, khz, secs, "failed")
    return False


def has_size(path, size):
    return os.path.isfile(path) and os.path.getsize(path) == size


def temp_file(tag):
    fd, path = tempfile.mkstemp(prefix=f"dfk_{tag}_", suffix=".bin")
    os.close(fd)
    return path


def posix(path):
    return path.replace(os.sep, "/")


def fresh(*paths):
    for p in paths:
        if p and os.path.exists(p):
            os.remove(p)


def savemem(addr, size, path):
    return f'savemem {addr:#x} {size} "{posix(path)}"'      # quoted: paths may have spaces


def finish(result, fail_text):
    if result is NO_PROBE:
        no_probe_help()
        sys.exit(NO_PROBE)
    if not result:
        fail(fail_text)


def cmd_check(args):
    out = os.path.abspath(args.out)
    fresh(out)
    say("  Talking to the dryer's chip...", YEL)
    finish(session(["status", savemem(UID_BLOCK, 20, out)], lambda: has_size(out, 20),
                   "connect + read ID", from_top=True),
           "  [X] The chip didn't answer. Check the 4 wires and that the dryer is unplugged.")
    say("  [OK] The chip answered.", GREEN)
    return 0


def cmd_read(args):
    out = os.path.abspath(args.out)
    uid = os.path.abspath(args.uid) if args.uid else None
    fresh(out, uid)
    cmds = ([savemem(UID_BLOCK, 20, uid)] if uid else []) + \
        [savemem(MCU_FLASH_START, MCU_FLASH_BYTES, out), "reset"]
    say("  Reading the dryer's firmware...", YEL)
    finish(session(cmds, lambda: has_size(out, MCU_FLASH_BYTES) and (not uid or has_size(uid, 20)),
                   "read"),
           "  [X] Read failed. Check the 4 wires and that the dryer is unplugged.")
    say(f"  Read all {MCU_FLASH_BYTES} bytes.", GREEN)
    say(f"  sha256 {sha256(open(out, 'rb').read())}")
    return 0


def cmd_uid(args):
    out = os.path.abspath(args.out)
    fresh(out)
    finish(session([savemem(UID_BLOCK, 20, out), "reset"], lambda: has_size(out, 20), "read ID"),
           "  [X] Couldn't read the chip's ID. Check the 4 wires.")
    return 0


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
    if bytes(buf[PERCAL_SITE:PERCAL_SITE + 4]) != PERCAL_SITE_FACTORY:
        fail("  [X] This image has the per-chamber calibration. Use calibration 0 with it.")
    if now != SENSOR_C_FACTORY:
        fail(f"  [X] This image already has a calibration ({SENSOR_C_FACTORY - now:+g}). Use 0 with it.")
    buf[SENSOR_C_ADDR:SENSOR_C_ADDR + 4] = struct.pack("<f", SENSOR_C_FACTORY - offset)
    return buf


def keep_onscreen_points(buf):
    """For an on-screen-calibration image: carry over the points already saved on the
    dryer (flash page 0x0801F000), so re-flashing doesn't lose them - but only while the
    starting values stay the same. Each point is a correction on top of the starting
    values, so with new starting values (for example your own from step 7) the old
    points would stack on the new values: then they're cleared.
    The heater limits the dryer found for itself (heaterlimits.py) are always carried over."""
    import heaterlimits  # noqa: E402
    import oscal  # noqa: E402
    import uartstat  # noqa: E402   (changes one call in the on-screen code: compare without it)
    import j26cmd  # noqa: E402     (changes the same call again: take it out first)
    import safetystops  # noqa: E402   (step 4 puts it on last: take it out before the others)

    def plain(b):
        return uartstat.without(j26cmd.without(safetystops.without(b)))
    import dryercal  # noqa: E402
    onscreen = oscal.is_patched(plain(buf))
    if not onscreen and not safetystops.is_new(buf):
        return buf
    dump = temp_file("current")
    try:
        say("  Reading what the dryer has saved now (calibration points, heater limits)...", YEL)
        fresh(dump)
        finish(session([savemem(MCU_FLASH_START, MCU_FLASH_BYTES, dump)],
                       lambda: has_size(dump, MCU_FLASH_BYTES), "read current firmware"),
               "  [X] Couldn't read the dryer. Check the wires and run this step again.")
        current = open(dump, "rb").read()
    finally:
        fresh(dump)
    if safetystops.is_new(buf) and heaterlimits.keep(buf, current):
        say("  Keeping the heater limits this dryer found: " + heaterlimits.text(heaterlimits.read(heaterlimits.area(current))), GREEN)
    if not onscreen:
        return buf
    for ln in dryercal.warn_if_lost(current, buf):
        say(ln, YEL)
    page = current[oscal.REC_OFF:heaterlimits.OFF]                  # the points' half of the page
    pts = oscal.read_points(page) if oscal.is_patched(plain(current)) else None
    new_base = oscal.base_values(buf)
    if pts:
        n = f"{len(pts[0])} left / {len(pts[1])} right"
        if oscal.same_base(oscal.base_values(current), new_base):
            buf[oscal.REC_OFF:heaterlimits.OFF] = page
            say(f"  Keeping the dryer's {n} on-screen points (same starting values).", GREEN)
        else:
            buf[oscal.REC_OFF:heaterlimits.OFF] = b"\xff" * (heaterlimits.OFF - oscal.REC_OFF)
            say(f"  CLEARING the dryer's {n} on-screen points: the starting values changed,", YEL)
            say("  and those points were corrections to the old ones. Calibrate on the dryer", YEL)
            say("  again afterwards if you want on-screen points on top of the new values.", YEL)
    elif oscal.read_points(buf[oscal.REC_OFF:oscal.REC_OFF + oscal.REC_PAGE]):
        say("  The dryer has no saved points; using the ones from this computer's backup", YEL)
        say("  (made against these same starting values).", YEL)
    else:
        say("  No on-screen points saved yet.")
    return buf


def check_factory(path):
    """Restore writes this file as factory firmware: refuse a copy that was damaged or changed on disk."""
    import check_backup  # noqa: E402
    r = check_backup.build_mod_from(bytes(load_image(path)))
    if r is None or r[0]:
        fail(f"  [X] {os.path.basename(path)} is damaged: it isn't factory firmware any more.\n"
             "      Nothing was written. Rename that file, then run step 3 (back up + check): it makes\n"
             "      a new factory copy from the dryer. Then run this step again.")


def cmd_write(args):
    if os.path.basename(args.image).upper() == "MY_FACTORY_BACKUP.BIN":
        check_factory(args.image)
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
    state = {"mismatch": False, "mismatches": 0}

    def verified():
        ok = has_size(back, MCU_FLASH_BYTES) and open(back, "rb").read() == image
        state["mismatch"] = has_size(back, MCU_FLASH_BYTES) and not ok
        if state["mismatch"]:
            state["mismatches"] += 1
            say("  [!] Read-back didn't match the file.", YEL)
        fresh(back)
        return ok

    try:
        with open(tmp, "wb") as f:
            f.write(image)
        fresh(back)
        say("  Writing, then reading it back to check every byte...", YEL)
        result = session(["reset halt", f'load "{posix(tmp)}" {MCU_FLASH_START:#x}',
                          savemem(MCU_FLASH_START, MCU_FLASH_BYTES, back), "reset"],
                         verified, "write + verify",
                         give_up=lambda: state["mismatches"] >= 2)   # a wrong read-back twice: stop
        if result is NO_PROBE:
            finish(result, "")
        if not result:
            if state["mismatch"]:
                fail("  [X] VERIFY FAILED: what's on the dryer doesn't match the file.\n"
                     "      Re-seat the wires and run this step again.")
            fail("  [X] Writing failed. Re-seat the wires and run this step again.\n"
                 "      (A half-written dryer is fine: it can always be flashed again.)")
        say("  [OK] Verified: all 131072 bytes match.", GREEN)
        import dryercal  # noqa: E402
        dryercal.remember(image)
        return 0
    finally:
        fresh(tmp, back)


def cmd_selftest(_args):
    buf = bytearray(b"\xff" * MCU_FLASH_BYTES)
    buf[SENSOR_C_ADDR:SENSOR_C_ADDR + 4] = struct.pack("<f", SENSOR_C_FACTORY)
    buf[PERCAL_SITE:PERCAL_SITE + 4] = PERCAL_SITE_FACTORY
    with_calibration(buf, 7)
    assert struct.unpack("<f", bytes(buf[SENSOR_C_ADDR:SENSOR_C_ADDR + 4]))[0] == 43.0
    import check_backup  # noqa: F401,E402
    import percal  # noqa: F401,E402
    import pyocd as _p  # noqa: E402
    rc = subprocess.run([sys.executable, "-I", RUNNER, "--version"],
                        stdout=subprocess.DEVNULL).returncode
    assert rc == 0, "tools/pyocd_run.py didn't start pyOCD"
    say(f"  [OK] Self-test passed (pyOCD {_p.__version__}).", GREEN)
    return 0


def main():
    parser = argparse.ArgumentParser(prog="fauxpi", description="Faux Pi flasher")
    sub = parser.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("out")
    r = sub.add_parser("read")
    r.add_argument("out")
    r.add_argument("--uid", default=None, help="also save the chip's ID block here")
    w = sub.add_parser("write")
    w.add_argument("image")
    w.add_argument("--calibrate", type=float, default=None)
    w.add_argument("--yes", action="store_true", help="skip the confirmation")
    u = sub.add_parser("uid")
    u.add_argument("out")
    sub.add_parser("selftest")
    args = parser.parse_args()
    return {"check": cmd_check, "read": cmd_read, "write": cmd_write, "uid": cmd_uid,
            "selftest": cmd_selftest}[args.cmd](args)


if __name__ == "__main__":
    kitlog.start()            # copies this run's output to the board's session_log.txt
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        say("\n  Stopped.", YEL)
        sys.exit(130)
