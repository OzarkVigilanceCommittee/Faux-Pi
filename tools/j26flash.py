# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Put a new build on the dryer over the J26 cable. Needs a dryer that already has the
J26 updater (tools/j26updater.py), which one step 4 over the ST-Link puts on.

  j26flash.py write IMAGE.bin --board B-... --backups DIR   back up, update, read back, compare
  j26flash.py undo  --board B-... --backups DIR             put back the build from before the last update
  j26flash.py read  OUT.bin                                 back up only
      --port COM4     --yes (skip the question)      (macOS and Linux: bash fauxpi.sh update | undo)
      --unattended    like --yes, never asks for anything, and puts the old build back by itself if the
                      new one doesn't run steadily (used by /update in the J26 log window)

What it does: checks the file, checks that both chambers are off, asks once, restarts the dryer into its
updater (heaters held off, both fans on), saves a full backup, sends the build into spare flash, and only
when the dryer has checked all of it is the program replaced. Then every byte is read back and compared.
Calibration points and settings stay on the dryer: they are not written at all.
If anything stops part way, the dryer goes back to its old program by itself after about a minute, or
finishes the update if the new build was already complete. SWD (step 4) always works too.

Exit code 0 = done and verified; 3 = canceled; 4 = that build was already on the dryer;
5 = the new build didn't run steadily and the old one is back; anything else = not done.
"""
import argparse
import glob
import os
import struct
import sys
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(HERE, "..", "J26 USB logger", "laptop", "third_party"))
import dryercal  # noqa: E402
import j26cmd  # noqa: E402
import j26updater as upd  # noqa: E402
import kitlog  # noqa: E402
import oscal  # noqa: E402
import uartstat  # noqa: E402
from ui import GREEN, YEL, RED, BOLD, RST  # noqa: E402

WIN = os.name == "nt"
if not WIN:
    sys.path.append(os.path.join(HERE, "..", "J26 USB logger", "laptop"))
    import j26host  # noqa: E402

SIZE = 128 * 1024
KNOCK = b"UPDATE-FAUXPI-J26"
CONFIRM = 4321                      # the restart command's confirm number
HOT = 60                            # C: a heater above this gets COOL seconds of fan before the new build starts
COOL = 120
SLOW = float(os.environ.get("FAUXPI_J26_SLOW", "1"))        # tests: the emulator is slower than the dryer
ERR = {1: "it refused the request", 2: "erasing a flash page failed", 3: "a flash page didn't hold what was written",
       4: "this build was made for a different factory firmware", 5: "the build didn't arrive complete",
       6: "the build is blank", 7: "saving the update record failed", 8: "copying the build failed",
       9: "there's no valid program on the dryer"}


class Stop(Exception):
    """Something the person needs to read. .safe says what state the dryer is in."""


def say(text="", color=""):
    print(f"{color}{text}{RST if color else ''}", flush=True)


# ------------------------------------------------------------------ the cable
class Link:
    def __init__(self, port):
        import serial
        self.lost = (serial.SerialException, OSError)
        self.s = serial.serial_for_url(port, 115200, timeout=0.02, write_timeout=5,
                                       **({} if WIN else {"exclusive": True}))      # Windows always is
        self.buf = bytearray()
        self.seq = 0
        self.text = []
        self.hot = None             # warmest heater just before the restart, C; None = not known
        self.fans_on = 0.0          # when the updater took over
        self.unattended = False

    def close(self):
        try:
            self.s.close()
        except Exception:
            pass

    def raw(self, data):
        self.s.write(data)

    def send(self, kind, payload=b""):
        self.seq = (self.seq + 1) & 0xFF
        body = kind.encode() + struct.pack("<BH", self.seq, len(payload)) + payload
        self.raw(b"FPU\x01" + body + struct.pack("<I", zlib.crc32(body)))

    def _pull(self):
        self.buf += self.s.read(self.s.in_waiting or 1)

    def frame(self, timeout):
        """Next good frame from the updater: (type, sequence, payload), or None. Text lines go to self.text."""
        end = time.monotonic() + timeout * SLOW
        while True:
            i = self.buf.find(b"FPU\x02")
            if i >= 0 and len(self.buf) >= i + 8:
                n = struct.unpack_from("<H", self.buf, i + 6)[0]
                if n > 2100:
                    del self.buf[:i + 4]
                    continue
                if len(self.buf) >= i + 12 + n:
                    body = bytes(self.buf[i + 4:i + 8 + n])
                    crc = struct.unpack_from("<I", self.buf, i + 8 + n)[0]
                    if zlib.crc32(body) == crc:
                        self._text(self.buf[:i])
                        del self.buf[:i + 12 + n]
                        return chr(body[0]), body[1], body[4:]
                    del self.buf[:i + 4]
                    continue
            elif i < 0 and len(self.buf) > 4096:
                self._text(self.buf[:-4])
                del self.buf[:-4]
            if time.monotonic() > end:
                return None
            self._pull()

    def _text(self, b):
        self.text += [t for t in b.decode("latin-1").replace("\r", "").split("\n") if t]

    def lines(self, seconds, until=None):
        """Text lines from the running program for up to `seconds`, or until until(line) is true."""
        end = time.monotonic() + seconds * SLOW
        while time.monotonic() < end:
            self._pull()
            while b"\n" in self.buf:
                raw, _, rest = bytes(self.buf).partition(b"\n")
                self.buf = bytearray(rest)
                t = raw.decode("latin-1").strip("\r")
                if until and until(t):
                    return t
        return None

    def ask(self, kind, payload, want, timeout, tries=5):
        """Send a request and return the payload of its answer; resend if it got lost or damaged."""
        for _ in range(tries):
            self.send(kind, payload)
            seq = self.seq
            end = time.monotonic() + timeout * SLOW
            while time.monotonic() < end:
                f = self.frame(max(0.05, (end - time.monotonic()) / SLOW))
                if not f:
                    break
                if f[0] == "n":
                    break
                if f[0] == want and f[1] == seq:
                    return f[2]
                if f[0] == "a" and f[1] == seq:
                    raise Stop("  [X] The dryer said no: " + ERR.get(f[2][0], f"code {f[2][0]}") + ".")
        raise Stop("  [X] The dryer stopped answering.")


def upd_pages():
    return (upd.APP_END - upd.APP) // upd.PAGE


def progress(what, n, total):
    if sys.stdout.isatty():
        print(f"\r{what}: {100 * n // total:3d} %", end="" if n < total else "\n", flush=True)
    elif n == total:
        print(f"{what}: done", flush=True)


# ------------------------------------------------------------------ checks before anything is sent
def plain(b):
    """An image without the parts added over the on-screen build (what the kit's checks compare)."""
    b = upd.without(b)
    try:
        import safetystops
        b = safetystops.without(b)
    except ImportError:
        pass
    return uartstat.without(j26cmd.without(b))


def saved_settings(buf):
    """The two saved chamber temperatures (C), or None if there's no valid record."""
    import check_backup as cb
    rec = bytes(buf[cb.SETTINGS_REC:cb.SETTINGS_REC + 16])
    if struct.unpack("<I", rec[12:])[0] != cb.settings_crc(rec[:12]) or rec[0]:
        return None
    return rec[3], rec[8]


def check_file(path):
    import check_backup as cb
    if not os.path.isfile(path):
        raise Stop(f"  [X] File not found: {path}")
    img = open(path, "rb").read()
    if len(img) != SIZE:
        raise Stop(f"  [X] That file is {len(img)} bytes; a build is {SIZE}.")
    if not upd.is_patched(img):
        raise Stop("  [X] That build has no J26 updater in it, so it can't go in over the cable.\n"
                   "      Use step 4 with the ST-Link for it.")
    if not upd.record_ok(img):
        raise Stop("  [X] That file is damaged: its checksum doesn't match. Make it again with step 4's build.")
    if cb.build_mod_from(plain(img)) is None:
        raise Stop("  [X] That file isn't a complete build of this kit. Nothing was sent.")
    if not j26cmd.is_patched(_no_stops(img)):
        raise Stop("  [X] That build doesn't listen on J26, so the next update would need the ST-Link again.\n"
                   "      Use step 4 with the ST-Link if you really want it.")
    return img


def _no_stops(img):
    b = upd.without(img)
    try:
        import safetystops
        return safetystops.without(b)
    except ImportError:
        return b


def check_against(img, now):
    """What's on the dryer (now) decides whether img may go on over the cable."""
    if upd.page0_crc(img) != upd.page0_crc(now):
        raise Stop("  [X] This build was made for a different factory firmware or updater than this dryer has.\n"
                   "      It needs step 4 with the ST-Link.")
    a, b = plain(now), plain(img)
    pts = oscal.read_points(now[oscal.REC_OFF:oscal.REC_OFF + oscal.REC_PAGE])
    if pts and (pts[0] or pts[1]) and oscal.is_patched(a) and oscal.is_patched(b) \
            and not oscal.same_base(oscal.base_values(a), oscal.base_values(b)):
        raise Stop("  [X] The starting calibration values in this build are new, and the points saved on the\n"
                   "      dryer are corrections to the old ones. Clear them first (/clearcal in the J26 log\n"
                   "      window, both chambers), then run this again and calibrate afterwards.")
    level, sets = img[0x10AC], saved_settings(now)
    has_stops = _no_stops(img) != upd.without(img)          # those builds bring a saved setting down themselves
    if sets and max(sets) > level and not has_stops:
        raise Stop(f"  [X] The dryer has a setting of {max(sets)} C saved, above this build's {level} C heat level.\n"
                   f"      Set both chambers to {level} C or lower on the panel, then run this again.")
    return len(pts[0]) + len(pts[1]) if pts else 0


# ------------------------------------------------------------------ getting into the updater
def fp1(line):
    try:
        v = [int(x) for x in line.split(",")[1:]]
    except ValueError:
        return None
    return v if line.startswith("$FP1,") and len(v) >= 16 else None


def knock(link, seconds):
    """Knock until the updater answers with its info frame."""
    end = time.monotonic() + seconds * SLOW
    while time.monotonic() < end:
        link.send("K", KNOCK)
        f = link.frame(0.06)
        if f and f[0] == "i":
            while link.frame(0.15):                         # the answers to the other knocks
                pass
            return info(f[2])
    return None


def info(p):
    v = struct.unpack("<4I32s", p[24:72])
    return {"version": p[0], "ok": bool(p[1] & 1), "pages": p[2], "uid": p[4:24], "page0": v[0], "code": v[1],
            "seq": v[2], "app": v[3], "name": v[4].split(b"\0")[0].decode("ascii", "replace")}


def running_state(link):
    """The dryer's own status line, or None if its program isn't talking."""
    link.s.reset_input_buffer()
    link.buf.clear()
    got = link.lines(4, lambda t: fp1(t) is not None)
    if got and hottest(fp1(got)) is None:                   # just started: the sensors read 0 at first
        got = link.lines(6, lambda t: fp1(t) is not None and hottest(fp1(t)) is not None) or got
    return fp1(got) if got else None


def need_idle(v):
    busy = [n for n, i in (("left", 4), ("right", 11)) if v[i] or v[i + 1]]          # target, heater power
    if busy:
        raise Stop(f"  [X] The {' and '.join(busy)} chamber is running. Let it finish or stop it, then run this again.\n"
                   "      Nothing was changed.")


def hottest(v):
    """The warmer of the two heaters, C, or None if one of them has no reading yet."""
    return max(v[3], v[10]) / 10 if min(v[3], v[10]) > 0 else None


def enter(link, v):
    """Restart the dryer into its updater. Returns the updater's info."""
    if v:
        cur = running_state(link)                           # the person may have taken a while to answer
        if cur:
            need_idle(cur)
            link.hot = hottest(cur)
        link.raw(j26cmd.line(int(time.time()) % 60000, "B", 0, 0, CONFIRM))
        got = knock(link, 6)
        if got:
            link.fans_on = time.monotonic()
            return got
        say("  The dryer didn't restart by itself.", YEL)
    else:
        # still in its updater after an update that was cut off, or a hung program: its own watchdog
        # restarts that one every 3 to 4 seconds, and every restart listens for this
        got = knock(link, 12)
        if got:
            link.fans_on = time.monotonic()
            return got
    if link.unattended:
        raise Stop("  [X] The dryer doesn't answer in any way. It needs a person: unplug it from the wall, count to 10,\n"
                   "      plug it back in, and look at its screen.")
    say("  Unplug the dryer from the wall, count to 10, and plug it back in.", BOLD)
    say("  Leave the J26 cable connected. Waiting up to 3 minutes...")
    got = knock(link, 180)
    link.fans_on = time.monotonic()
    if not got:
        raise Stop("  [X] The updater never answered. Check that the adapter's TXD goes to J26 RX. If this dryer\n"
                   "      doesn't have the J26 updater yet, it needs step 4 with the ST-Link once.")
    return got


# ------------------------------------------------------------------ jobs
def read_flash(link, what):
    out = bytearray()
    while len(out) < SIZE:
        out += link.ask("R", struct.pack("<II", len(out), 1024), "r", 1.0)
        if len(out) % 1024:
            raise Stop("  [X] The dryer sent a short block.")
        progress(what, len(out), SIZE)
    return bytes(out)


def board_of(uid):
    return "B-" + uid[8:20].hex().upper()


def save_new(folder, data):
    stamp = time.strftime("%Y%m%d-%H%M%S")
    path = os.path.join(folder, f"backup_{stamp}.bin")
    with open(path + ".tmp", "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    if open(path + ".tmp", "rb").read() != data:
        raise Stop("  [X] The backup didn't save correctly. Nothing was changed on the dryer.")
    os.replace(path + ".tmp", path)
    return path


def go(link):
    """Tell the updater to start the program. Its answer is an 'a' frame with code 0."""
    cool_down(link)
    sent = []
    for _ in range(4):                                      # late answers to knocks can come first, or G gets lost
        link.send("G")
        sent.append(link.seq)
        end = time.monotonic() + 1.5 * SLOW
        while time.monotonic() < end:
            f = link.frame(max(0.05, (end - time.monotonic()) / SLOW))
            if f and f[0] == "a" and f[1] in sent:
                return f[2][:1] == b"\0"
    return False


def cool_down(link):
    """The restart ended any fan run-on, so after a hot run the updater's own fan time replaces it."""
    left = COOL * SLOW - (time.monotonic() - link.fans_on)
    if left <= 0 or link.hot is not None and link.hot <= HOT:
        return
    say(("  The heaters may still be hot" if link.hot is None else f"  A heater was at {link.hot:.0f} C") +
        f", so the fans keep running for another {left / SLOW:.0f} seconds...", YEL)
    while time.monotonic() - link.fans_on < COOL * SLOW:
        link.send("K", KNOCK)                               # keeps the updater from leaving after a minute
        end = time.monotonic() + 5
        while time.monotonic() < end:
            link.frame(0.5)


# Builds that didn't start or didn't stay up on this dryer, so that Undo never goes back to one. One line each time
# it changes: program checksum, FAILED or OK, date, name, what was wrong. The last line for a checksum counts.
def verdicts(args):
    try:
        with open(os.path.join(args.backups, "builds_that_failed.txt"), encoding="utf-8") as f:
            rows = [t.rstrip("\n").split(" | ") for t in f]
    except OSError:
        return {}
    return {t[0]: t for t in rows if len(t) == 5}


def verdict(args, img, trouble):
    crc = f"{upd.app_crc(img):08X}"
    if bool(trouble) == (verdicts(args).get(crc, ["", "OK"])[1] == "FAILED"):
        return
    with open(os.path.join(args.backups, "builds_that_failed.txt"), "a", encoding="utf-8") as f:
        f.write(" | ".join((crc, "FAILED" if trouble else "OK", time.strftime("%Y-%m-%d %H:%M"), upd.record(img)[3].replace("|", " "),
                            trouble or "ran")) + "\n")
        f.flush()
        os.fsync(f.fileno())


def back_up(link, inf, args):
    say(f"  Updater answered: version {inf['version']}, program on the dryer: {inf['name'] or '(no name)'}")
    if args.board and board_of(inf["uid"]) != args.board:
        raise Stop("  [X] This is a different dryer from the one these backups belong to:\n"
                   f"      connected {board_of(inf['uid'])}, expected {args.board}. Nothing was changed.")
    say("  Saving a backup of everything on the dryer first (about 15 seconds)...", YEL)
    now = read_flash(link, "  Backup")
    if zlib.crc32(now[:upd.PAGE]) != inf["page0"] or zlib.crc32(now[upd.CODE_OFF:upd.CODE_END]) != inf["code"]:
        raise Stop("  [X] The backup doesn't match what the dryer reports. Nothing was changed.")
    return now


def do_write(link, args, builds):
    """builds: [(file, image)]. More than one (undo) = the first whose program isn't already on the dryer."""
    v = running_state(link)
    if v:
        need_idle(v)
        say("  Both chambers are off" + (f" (left {v[2] / 10:.0f} C, right {v[9] / 10:.0f} C)." if v[2] and v[9] else "."))
    else:
        say("  The dryer's program isn't talking on J26 right now.", YEL)
    img = builds[0][1]
    say()
    say("  =====================================================================", RED)
    say("   ABOUT TO UPDATE THE DRYER OVER THE J26 CABLE", RED + BOLD)
    if args.job == "undo":
        say("   Build      : the one from before the last update", RED)
    else:
        say(f"   Build      : {upd.record(img)[3]}", RED)
        say(f"   Heat level : {img[0x10AC]} C", RED)
    say("   The dryer stays plugged in. Its heaters are held off and both fans run")
    say("   until it's done (about a minute). Leave the cable connected.")
    say("  =====================================================================", RED)
    if not args.yes and input("  Type UPDATE and press Enter to start (anything else cancels): ").strip().upper() != "UPDATE":
        say("  Canceled. Nothing was changed.", YEL)
        return 3
    inf = enter(link, v)
    try:
        return update(link, args, builds, inf)
    except Stop as e:
        # don't leave the dryer waiting: it starts whatever complete program it has
        e.args = (str(e) + ("\n      The dryer has gone back to its own program." if go(link) else
                            "\n      The dryer is waiting in its updater with the heaters off. Run this again; if that\n"
                            "      doesn't help, use step 4 with the ST-Link."),)
        raise


def update(link, args, builds, inf):
    now = back_up(link, inf, args)
    path = save_new(args.backups, now)
    say(f"  Saved {os.path.basename(path)}")
    source, img = next((b for b in builds if b[1][upd.APP:upd.APP_END] != now[upd.APP:upd.APP_END]), builds[0])
    name = upd.record(img)[3]
    if args.job == "undo":
        say(f"  Going back to {name}, from {os.path.basename(source)}.")
    points = check_against(img, now)
    if args.job == "write" and dryercal.warn_if_lost(now, img):
        raise Stop("\n".join(dryercal.warn_if_lost(now, img)).replace("Flashing now replaces them", "This update would replace them")
                   .replace("cancel and put", "put") + "\n      If you do want the kit's own values, use step 4 with the ST-Link.")
    if now[upd.APP:upd.APP_END] == img[upd.APP:upd.APP_END] and inf["ok"]:
        say("  [OK] This build is already on the dryer. Nothing to do.", GREEN)
        go(link)
        return 4
    n = upd_pages()
    for i in range(n):
        ok(link, "W", struct.pack("<I", i) + img[upd.APP + i * upd.PAGE:upd.APP + (i + 1) * upd.PAGE], 2.0)
        progress("  Sending the build", i + 1, n)
    say("  The dryer is checking it, then replaces the program...", YEL)
    ok(link, "C", struct.pack("<II32s", upd.app_crc(img), upd.page0_crc(img), name.encode("ascii", "replace")[:31]), 8.0)
    back = read_flash(link, "  Reading it back")
    wrong = [what for what, a, e, want in (
        ("start page", 0, upd.PAGE, now), ("program", upd.APP, upd.APP_END, img), ("updater", upd.CODE_OFF, upd.CODE_END, now),
        ("calibration points and settings", upd.CODE_END, SIZE, now)) if back[a:e] != want[a:e]]
    if wrong or not upd.record_ok(back):
        raise Stop(f"  [X] VERIFY FAILED: {', '.join(wrong) or 'record'} not as expected. Run this again;\n"
                   f"      your backup is {os.path.basename(path)}.")
    say("  [OK] Verified: every byte of the program matches. Points and settings unchanged.", GREEN)
    dryercal.remember(back)
    say("  Starting the new build...")
    go(link)
    trouble = unsteady(link)
    verdict(args, img, trouble)
    if trouble:
        say(f"  [!] The new build is on the dryer and verified, but {trouble}.", YEL)
        if not link.unattended or args.job == "undo":
            say("      Look at the dryer's screen. To go back to the old build, run Undo.", YEL)
            return 1
        return put_back(link, args, path)
    say(f"  [OK] The dryer is running {name}" + (f", with its {points} calibration points." if points else "."), GREEN)
    return 0


def unsteady(link):
    """Watches the new build start. Returns what's wrong, or None: status lines come, and it doesn't restart."""
    if not link.lines(25, lambda t: fp1(t) is not None):
        return "it isn't sending its status"
    n, last = 1, 0

    def look(t):
        nonlocal n, last
        v = fp1(t)
        if v:
            n, last, back = n + 1, v[0], v[0] < last
            return back
        return t.startswith("$FPU,")
    if link.lines(10, look):
        return "it restarted by itself"
    return None if n >= 3 else "its status lines stopped"


def put_back(link, args, path):
    """Unattended: the build from before this update goes back on, from the backup made a minute ago."""
    say("  Putting the old build back...", YEL)
    old = check_file(path)
    inf = knock(link, 12)                                   # hung or restarting: it listens every few seconds
    if not inf:
        link.raw(j26cmd.line(int(time.time()) % 60000, "B", 0, 0, CONFIRM))
        inf = knock(link, 6)
    if not inf:
        raise Stop("  [X] The new build doesn't let the updater in. It needs a person: unplug the dryer from the wall,\n"
                   "      count to 10, plug it back in, then run Undo.")
    link.hot, link.fans_on = None, time.monotonic()
    args = argparse.Namespace(**dict(vars(args), job="undo"))
    if update(link, args, [(path, old)], inf) not in (0, 4):
        return 1
    say("  [!] The old build is back on the dryer. The new one was taken off.", YEL)
    return 5


def ok(link, kind, payload, timeout):
    """A request whose answer is just a code; 0 = done."""
    for _ in range(5):
        link.send(kind, payload)
        seq = link.seq
        end = time.monotonic() + timeout * SLOW
        while time.monotonic() < end:
            f = link.frame(max(0.05, (end - time.monotonic()) / SLOW))
            if not f or f[0] == "n":
                break
            if f[1] != seq:
                continue
            if f[0] == "p":
                end = time.monotonic() + timeout * SLOW
                progress("  Replacing the program", f[2][0], upd_pages())
            elif f[0] == "a":
                if f[2][0]:
                    raise Stop("  [X] The dryer said no: " + ERR.get(f[2][0], f"code {f[2][0]}") + ".")
                return
    raise Stop("  [X] The dryer stopped answering.")


def undo_images(args):
    """Every different build in this board's folder that can go on over the cable, newest first."""
    found, seen, bad = [], set(), verdicts(args)
    for p in sorted(glob.glob(os.path.join(args.backups, "backup_*.bin")), reverse=True):
        try:
            img = check_file(p)
        except Stop:
            continue
        if upd.app_crc(img) not in seen:
            seen.add(upd.app_crc(img))
            v = bad.get(f"{upd.app_crc(img):08X}")
            if v and v[1] == "FAILED":
                say(f"  Skipping {v[3]} ({os.path.basename(p)}): on {v[2]} {v[4]}.", YEL)
                continue
            found.append((p, img))
    if not found:
        raise Stop("  [X] No backup of a build to go back to (with the J26 updater, and one that ran) in this dryer's folder.")
    return found


# ------------------------------------------------------------------ the laptop
class LogPause:
    """Keeps the log window's auto-open helper from taking the adapter during the update."""
    def __init__(self):
        root = os.path.dirname(os.path.dirname(HERE))
        self.path = os.path.join(root, "FauxPi build tools", "j26-auto-open", "state.txt")
        self.mark = self.path + ".j26flash"
        self.was = None

    def __enter__(self):
        try:
            now = open(self.path).read().strip()
            if os.path.isfile(self.mark) and now == "pause":      # an update that was closed part way
                now = open(self.mark).read().strip()
            if now == "on":
                self.was = now
                open(self.mark, "w").write(now)
                open(self.path, "w").write("pause\n")
        except OSError:
            pass
        return self

    def __exit__(self, *_):
        if self.was:
            try:
                open(self.path, "w").write(self.was + "\n")
                os.remove(self.mark)
            except OSError:
                pass


def stay_awake(on):
    if not WIN:
        j26host.keep_awake(on)
        return
    import ctypes
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (1 if on else 0))


def find_port(args):
    if args.port or os.environ.get("FAUXPI_J26_PORT"):      # the second is for tests: a simulated dryer
        return args.port or os.environ["FAUXPI_J26_PORT"]
    sys.path.insert(0, os.path.join(HERE, "..", "J26 USB logger", "laptop"))
    import fauxpi_bridge as fb
    port = fb.pick_port(fb.settings())
    if not port:
        raise Stop("  [X] No USB-TTL adapter found. Plug it into the laptop and run this again." if WIN else
                   "  [X] " + "\n      ".join(j26host.no_port()))
    return port


def open_link(port, ask=input):
    import serial
    for _ in range(20):
        try:
            return Link(port)
        except serial.SerialException as e:
            if not WIN and j26host.why(e) == "not allowed":
                raise Stop("  [X] " + j26host.not_allowed(port))
            if ("denied" not in str(e).lower() and "busy" not in str(e).lower()) if WIN else j26host.why(e) != "in use":
                raise Stop(f"  [X] Can't open {port}. Is the USB-TTL adapter plugged into the laptop?")
        if ask is None:
            time.sleep(1)
        else:
            ask("  The J26 log window is using the cable. Close that window, then press Enter here: ")
    raise Stop(f"  [X] {port} is still in use by another program.")


def main(argv=None):
    p = argparse.ArgumentParser(prog="j26flash")
    p.add_argument("job", choices=("write", "undo", "read"))
    p.add_argument("file", nargs="?")
    p.add_argument("--board")
    p.add_argument("--backups")
    p.add_argument("--port")
    p.add_argument("--yes", action="store_true")
    p.add_argument("--unattended", action="store_true", default=os.environ.get("FAUXPI_J26_UNATTENDED") == "1")
    args = p.parse_args(argv)
    args.yes = args.yes or args.unattended
    link = None
    try:
        with LogPause():
            if args.job != "read" and not (args.backups and os.path.isdir(args.backups)):
                raise Stop("  [X] No backup folder given.")
            if args.job == "write":
                builds = [(args.file, check_file(args.file or ""))]
            elif args.job == "undo":
                builds = undo_images(args)
            link = open_link(find_port(args), None if args.unattended else input)
            link.unattended = args.unattended
            stay_awake(True)
            if args.job != "read":
                return do_write(link, args, builds)
            v = running_state(link)
            if v:
                need_idle(v)
            now = back_up(link, enter(link, v), args)
            with open(args.file, "wb") as f:
                f.write(now)
            go(link)
            say(f"  [OK] Saved {args.file}", GREEN)
            return 0
    except Stop as e:
        say(str(e), YEL if "[!]" in str(e) else RED)
        return 1
    except Exception as e:
        if link and isinstance(e, link.lost):
            say("  [X] The cable or its USB adapter dropped out. The dryer is safe: within about a minute it starts\n"
                "      its old program again, or the new one if that was already complete. Plug the cable back in\n"
                "      and run this again.", RED)
            return 1
        raise
    finally:
        stay_awake(False)
        if link:
            link.close()


if __name__ == "__main__":
    kitlog.start()            # copies this run's output to the board's session_log.txt
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        say("\n  Stopped. The dryer goes back to its own program by itself in about a minute.", YEL)
        sys.exit(130)
