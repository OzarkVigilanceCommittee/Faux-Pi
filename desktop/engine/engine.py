"""Runs the Faux Pi kit's own tools for the Mac and Windows apps.

The kit's Python tools are used UNCHANGED. This file replaces only fauxpi.sh (the menu):
it runs the same tools, in the same order, with the same arguments and the same stops.
tests/test_order.py compares the two, call by call.

  python3 -I -u engine.py <job>      parameters: one JSON object on stdin
Output: one JSON object per line.
  {"ev":"stage","id":..,"text":..}   what is happening now
  {"ev":"log","text":..}             a line from the kit's tools, colors removed
  {"ev":"note","text":..}            the same thing in plain English, when it's worth saying
  {"ev":"progress","value":0..100}
  {"ev":"result","ok":bool,"code":str,...}   always the last line
A prompt of a tool is answered only when that exact prompt shows up, and only with what the
person entered in the app. An unexpected prompt gets no answer: the step stops.
"""
import json
import hashlib
import os
import queue
import re
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import explain  # noqa: E402

WIN = os.name == "nt"
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
RES = os.environ["FAUXPI_RESOURCES"]            # <app>/Contents/Resources
SUPPORT = os.environ["FAUXPI_SUPPORT"]          # ~/Library/Application Support/Faux Pi
HOME = os.environ["FAUXPI_HOME"]                # ~/Faux Pi  (backups, logs, reports)
KIT = os.path.join(SUPPORT, "kit")
TOOLS = os.path.join(KIT, "tools")
LAPTOP = os.path.join(KIT, "J26 USB logger", "laptop")
BACKUPS = os.path.join(HOME, "Backups")
LOGS = os.path.join(HOME, "J26 Logs")
CAL = "tools/per_chamber_calibration.txt"                # "/" like the manifest, on Windows too
KEEP = {CAL, CAL.replace(".txt", ".previous.txt")}     # the person's own values: never overwritten
TMP = os.path.join(os.environ.get("TMPDIR") or tempfile.gettempdir(), "FauxPi")
GOOD = ("STOCK_MATCH", "SETTINGS_ONLY", "ALREADY_MOD")


def emit(ev, **kw):
    try:
        sys.stdout.write(json.dumps(dict(ev=ev, **kw)) + "\n")
        sys.stdout.flush()
    except OSError:                                 # the window is gone: a write that has begun still has to finish
        sys.stdout = open(os.devnull, "w", encoding="utf-8")


class Done(Exception):
    def __init__(self, ok, code, **kw):
        super().__init__(code)
        self.data = dict(ok=ok, code=code, **kw)


def stage(id_, text):
    emit("stage", id=id_, text=text)


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 16), b""):
            h.update(b)
    return h.hexdigest()


def alone():
    """One step at a time, also when the app was closed or crashed and its last step is still finishing."""
    os.makedirs(SUPPORT, exist_ok=True)
    f = open(os.path.join(SUPPORT, "busy.lock"), "a+")
    try:
        if WIN:
            import msvcrt
            import ctypes
            ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\FauxPiStep")      # the installer waits for this too
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise Done(False, "still_running") from None
    return f


# ------------------------------------------------------------------ the kit's tools
def prepare():
    """The tools write next to themselves (calibration values), so they run from a copy
    outside the signed app. Every job checks that copy against the app first."""
    src = os.path.join(RES, "kit")
    want = json.load(open(os.path.join(RES, "kit-manifest.json"), encoding="utf-8"))
    for rel, digest in want.items():
        dst = os.path.join(KIT, rel)
        if rel in KEEP and os.path.isfile(dst):
            continue
        if not os.path.isfile(dst) or sha(dst) != digest:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(os.path.join(src, rel), dst)
            if sha(dst) != digest:
                raise Done(False, "kit_damaged", detail=rel)
    for folder, dirs, files in os.walk(KIT):            # nothing else may be importable there
        for f in files:
            rel = os.path.relpath(os.path.join(folder, f), KIT).replace(os.sep, "/")
            if rel not in want and rel not in KEEP:
                os.remove(os.path.join(folder, f))
    for d in (BACKUPS, LOGS, TMP):
        os.makedirs(d, exist_ok=True)
    with open(os.path.join(SUPPORT, "pyocd.yaml"), "w", encoding="utf-8") as f:
        f.write("pack: " + json.dumps(os.path.join(RES, "pack", "GigaDevice.GD32F30x_DFP.pack")) + "\n")


def kitver():
    text = open(os.path.join(RES, "kit-version.txt"), encoding="utf-8").read()
    return text.strip()


ENV = dict(os.environ, TMPDIR=TMP, FAUXPI_KITLOG="1")
ENV.pop("FAUXPI_PLAIN_PERCHAMBER", None)
ENV.pop("FAUXPI_UNATTENDED", None)
if WIN:
    ENV.update(TEMP=TMP, TMP=TMP)                 # Windows' names for the temporary folder
# -X utf8: Windows would otherwise read and print in the PC's own code page
PYTHON = [sys.executable, "-I", "-B", "-u"] + (["-X", "utf8"] if WIN else [])
PERCENT = re.compile(r"(\d{1,3})\s?%")
# How every prompt of the kit's tools ends. One that isn't the expected next one ends the step.
PROMPT = re.compile(r"(Q to stop\)?: |\(Enter to skip\): |Board name: |Type Y or N: |anything else cancels\): |press Enter here: |press Enter: )$")
SILENCE = float(os.environ.get("FAUXPI_SILENCE", "300"))     # s without a word: the hardware hangs
TRANSCRIPT = []                                 # everything every tool printed in this job


class Output:
    """What a tool prints, as it prints it. read() -> bytes, b"" at the end, None after SILENCE."""
    def __init__(self, pipe):
        self.fd = pipe.fileno()
        if WIN:                                   # select() can't watch a pipe there: a thread reads instead
            self.q, self.cr = queue.Queue(), b""
            threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self):
        while True:
            try:
                b = os.read(self.fd, 4096)
            except OSError:
                b = b""
            self.q.put(b)
            if not b:
                return

    def read(self):
        if not WIN:
            return os.read(self.fd, 4096) if select.select([self.fd], [], [], SILENCE)[0] else None
        while True:
            try:
                b = self.q.get(timeout=SILENCE)
            except queue.Empty:
                return None
            if not b:
                b, self.cr = self.cr, b""
                if b:
                    self.q.put(b"")
                return b
            b = self.cr + b                       # Windows line ends -> "\n", also when split over two reads
            self.cr = b"\r" if b.endswith(b"\r") else b""
            b = (b[:-1] if self.cr else b).replace(b"\r\n", b"\n")
            if b:
                return b


def run(tool, *args, answers=(), quiet=False, folder=None):
    """Run one tool. answers: [(text the prompt must contain, reply)]. A reply can be a function of
    what the tool printed so far. Returns (exit code, output)."""
    path = os.path.join(folder or TOOLS, tool)
    p = subprocess.Popen([sys.executable, *PYTHON[1:], path, *args], cwd=SUPPORT, env=ENV,
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         start_new_session=not WIN)
    left = list(answers)
    out, shown, asked = "", 0, 0
    source = Output(p.stdout)
    TRANSCRIPT.append(f"\n$ {tool} {' '.join(os.path.basename(a) if '/' in a or os.sep in a else a for a in args)}\n")

    def show(upto):
        nonlocal shown
        for ln in out[shown:upto].split("\n"):
            ln = ANSI.sub("", ln.split("\r")[-1] if "\r" in ln.rstrip("\r") else ln).rstrip()
            if ln.strip() and not quiet:
                emit("log", text=ln)
                n = explain.note(ln)
                if n:
                    emit("note", text=n)
        shown = upto

    while True:
        chunk = source.read()
        if chunk is None:
            # pyOCD runs below the tool and would keep hold of the ST-Link: end both
            if WIN:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
            else:
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            p.kill()
            p.wait()
            TRANSCRIPT.append(f"[app] no output for {SILENCE:g} s: stopped\n")
            raise Done(False, "timeout")
        if not chunk:
            break
        text = chunk.decode("utf-8", "replace")
        TRANSCRIPT.append(ANSI.sub("", text))
        out += text
        m = PERCENT.findall(out[-200:])
        if m and not quiet and int(m[-1]) <= 100:
            emit("progress", value=int(m[-1]))
        nl = out.rfind("\n") + 1
        if nl > shown:
            show(nl)
        # answer a prompt only if it is the one expected next
        if left and left[0][0] in out[asked:]:
            asked = len(out)
            reply = left.pop(0)[1]
            if callable(reply):
                reply = reply(ANSI.sub("", out))
            try:
                p.stdin.write((reply + "\n").encode())
                p.stdin.flush()
                if not left:
                    p.stdin.close()             # any further prompt gets end-of-file, never an answer
            except OSError:
                pass
        elif not p.stdin.closed and (not left or PROMPT.search(out[asked:])):
            p.stdin.close()
    show(len(out))
    if not p.stdin.closed:
        try:
            p.stdin.close()
        except OSError:
            pass
    return p.wait(), ANSI.sub("", out)


def reason(out):
    """The tool's own words for why it stopped."""
    lines = [t.rstrip() for t in out.split("\n")]
    for i, t in enumerate(lines):
        if "[X]" in t or "[STOP]" in t:
            text = [re.sub(r"\[(X|STOP)\]\s*", "", t).strip()]
            for more in lines[i + 1:i + 6]:
                if not more.startswith("      ") or "[" in more[:12]:
                    break
                text.append(more.strip())
            return " ".join(text)
    return ""


def stamp():
    return time.strftime("%a %m/%d/%Y %H:%M:%S")


def flashlog(board, text):
    with open(board["FLASHLOG"], "a", encoding="utf-8") as f:
        f.write(f"{stamp()} | kit {ENV['KITVER']} | {text}\n")


# ------------------------------------------------------------------ steps shared by several jobs
def warn5v(p, measure=False):
    """The kit's own 5V gate, answered with what the person typed. The reading of the 3.3V pin
    comes with every step, so an old OK can't be used for a new number."""
    typed = p.get("confirm33")
    if not isinstance(typed, str) or not typed.strip():
        raise Done(False, "not_confirmed")
    if not measure:
        sys.path.insert(0, TOOLS)
        import warn5v as w
        v = w.volts(str(p.get("volts", "")))
        if v is None:
            raise Done(False, "not_confirmed")
        if not w.VMIN <= v <= w.VMAX:
            raise Done(False, "volts_high" if v > w.VMAX else "volts_low")
    answers = []
    if measure:
        answers.append(("or Q to stop: ", str(p.get("volts", ""))))
    answers.append(("NOTHING is on 5V (or Q to stop): ", " ".join(typed.split())))
    rc, out = run("warn5v.py", *(["--measure"] if measure else []), answers=answers, quiet=True)
    if rc != 0:
        raise Done(False, "volts_high" if "TOO HIGH" in out else "volts_low" if "too low" in out else "not_confirmed")


def probe():
    stage("probe", "Looking for the ST-Link")
    rc, out = run("pyocd_run.py", "list", quiet=True)
    if "no available debug probes" in out.lower():
        raise Done(False, "no_probe")
    if len(re.findall(r"(?m)^\s*\d+\s+\S", out)) > 1:
        raise Done(False, "two_probes")
    emit("log", text="ST-Link found.")


def read_board(path):
    out = {}
    for ln in open(path, encoding="utf-8"):
        k, _, v = ln.rstrip("\n").partition("=")
        out[k] = v[1:-1]
    ENV["FLASHLOG"] = out["FLASHLOG"]
    return out


def uid_ok(path):
    try:
        raw = open(path, "rb").read()
    except OSError:
        return False
    return len(raw) == 20 and raw[:2] == b"\x80\x00" and raw[8:] not in (b"\xff" * 12, b"\x00" * 12)


def identify(p, new=False, have_id=False):
    idf = os.path.join(TMP, "board_id.bin")
    if not have_id:
        stage("identify", "Reading this board's ID")
        if os.path.exists(idf):
            os.remove(idf)
        rc, out = run("fauxpi.py", "uid", idf)
        if rc == 4:
            raise Done(False, "no_probe")
        if rc != 0:
            raise Done(False, "no_chip", detail=reason(out))
    if not uid_ok(idf):
        # The menu would ask for a made-up name here. The app doesn't: without the chip's own
        # ID there is no proof that a backup belongs to this board.
        raise Done(False, "no_id")
    sh = os.path.join(TMP, "board.sh")
    rc, out = run("board.py", "select", idf, BACKUPS, sh, *(["--new"] if new else []),
                  answers=[("(Enter to skip): ", str(p.get("label", "")))] if new else [])
    if rc != 0:
        raise Done(False, "no_backup")
    board = read_board(sh)
    cal_load(board["BACKUPS"])
    return board


def last_board():
    sh = os.path.join(TMP, "board.sh")
    rc, _ = run("board.py", "last", BACKUPS, sh, quiet=True)
    return read_board(sh) if rc == 0 else None


# ------------------------------------------------------------------ calibration, one per dryer
# The kit keeps one set of starting values per computer. The app handles several dryers, so each
# dryer's folder has its own copy. A step puts that dryer's copy where the kit's tools expect it, and
# takes it back afterwards. The kit's dryercal.py notes in it which values are on the dryer itself.
CAL_FILES = ((CAL, "calibration.txt"), (CAL.replace(".txt", ".previous.txt"), "calibration.previous.txt"))
CAL_FOLDER = [None]
OTHER = "HAS OTHER STARTING VALUES"


def cal_tools():
    sys.path.insert(0, TOOLS)
    import dryercal
    import oscal
    import percal
    return dryercal, oscal, percal


def cal_load(folder):
    for kit, mine in CAL_FILES:
        src, dst = os.path.join(folder, mine), os.path.join(KIT, kit)
        if os.path.isfile(src):
            shutil.copyfile(src, dst)
        elif kit == CAL:
            shutil.copyfile(os.path.join(RES, "kit", kit), dst)
        elif os.path.isfile(dst):
            os.remove(dst)
    CAL_FOLDER[0] = folder


def cal_save():
    try:
        for kit, mine in CAL_FILES if CAL_FOLDER[0] else ():
            src, dst = os.path.join(KIT, kit), os.path.join(CAL_FOLDER[0], mine)
            if os.path.isfile(src):
                shutil.copyfile(src, dst + ".tmp")
                os.replace(dst + ".tmp", dst)
    except OSError as e:                            # the step's own result still has to reach the person
        t = f"[!] Couldn't save this dryer's calibration file: {e}"
        emit("log", text=t)
        TRANSCRIPT.append(t + "\n")


def cal_state(folder, **new):
    """known: this app knows what's on the dryer. chosen: values the person asked for, not flashed yet."""
    path = os.path.join(folder, "calibration.json")
    try:
        with open(path, encoding="utf-8") as f:
            s = json.load(f)
    except (OSError, ValueError):
        s = {}
    if new:
        s = {k: v for k, v in {**s, **new}.items() if v is not None}
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(s, f)
        os.replace(path + ".tmp", path)
    return s


def cal_values(folder):
    """The starting values for this dryer's next flash."""
    _, _, percal = cal_tools()
    path = os.path.join(folder, "calibration.txt")
    try:
        return percal.read_values(path)
    except ValueError:
        return dict(percal.DEFAULTS)


def cal_learn(folder):
    """A dryer last used with an app or kit that didn't note its values: find them in the image it was
    flashed with, or in its newest backup. False = not known."""
    if cal_state(folder).get("known"):
        return True
    dryercal, _, _ = cal_tools()
    try:
        with open(os.path.join(folder, "flash_log.txt"), encoding="utf-8", errors="replace") as f:
            last = [x for x in f if re.search(r"\| (step [345] |J26 (update|undo))", x)][-1]
    except (OSError, IndexError):
        return False
    name = None
    m = re.search(r"\| (?:step 4 flash mod|J26 update) \|.*? (\d+) C \|", last)
    if "step 3 " in last:
        name = max((n for n in os.listdir(folder) if re.fullmatch(r"backup_\d+-\d+\.bin", n)), default=None)
    elif "RESULT OK, verified" in last and "step 5 " in last:
        name = "MY_FACTORY_BACKUP.bin"
    elif "RESULT OK, verified" in last and m:
        name = "MY_MOD_90C_ONSCREEN.bin" if m.group(1) == "90" else f"MY_MOD_{m.group(1)}C.bin"
    try:
        with open(os.path.join(folder, name or ""), "rb") as f:
            image = f.read()
    except OSError:
        return False
    if len(image) != 128 * 1024 or dryercal.of(image) is None:
        return False
    dryercal.remember(image)
    cal_state(folder, known=True)
    return True


def cal_ask(on, mine, only_dryer=False):
    """Stop, and let the person choose. What the difference means, at a shown 70 C."""
    _, oscal, percal = cal_tools()
    shift = {}
    for side in ("left", "right"):
        s = (70 + on[side + "_offset"]) / on[side + "_scale"]
        shift[side] = round(mine[side + "_scale"] * s - mine[side + "_offset"] - 70, 1)
    raise Done(False, "other_values", shift=shift, kits=oscal.same_base(mine, percal.DEFAULTS), only_dryer=only_dryer)


def cal_choose(p, board):
    """Before a build: never swap the calibration on the dryer for another one without asking.
    Returns True if the kit's own values may replace the dryer's."""
    dryercal, oscal, percal = cal_tools()
    folder = board["BACKUPS"]
    cal_learn(folder)
    state, on = cal_state(folder), dryercal.on_dryer()
    try:
        mine = percal.read_values()
    except ValueError:
        return False                                # make_oscal.py stops with the reason
    if p.get("calibration") == "dryer" and isinstance(on, dict):
        with open(os.path.join(KIT, CAL), "w", encoding="utf-8", newline="\r\n") as f:
            f.write("# Per-chamber temperature calibration, read from the dryer itself\n\n")
            f.write(oscal.base_text(on))
            f.write("\n".join(dryercal.footer(on)) + "\n")
        cal_state(folder, chosen=dryercal.text(on))
        return False
    if p.get("calibration") == "computer":
        state = cal_state(folder, chosen=dryercal.text(mine))
    if state.get("chosen") == dryercal.text(mine):
        return True
    if isinstance(on, dict) and not oscal.same_base(on, mine):
        cal_ask(on, mine)
    return False


def cal_found(out, board, only_dryer=False):
    """The kit's tool found other values on the dryer than we knew of, and nothing was written: ask."""
    dryercal, _, percal = cal_tools()
    found = dict(re.findall(r"(left_scale|left_offset|right_scale|right_offset) = ([\d.]+)", out[out.index(OTHER):]))
    on = {k: float(found[k]) for k in dryercal.KEYS}
    base, readings = dryercal.used()
    with open(os.path.join(KIT, CAL), encoding="utf-8", errors="replace") as f:
        keep = [x for x in f.read().split("\n") if not x.startswith((dryercal.ON, dryercal.USED, "# Kept by the kit"))]
    with open(os.path.join(KIT, CAL), "w", encoding="utf-8", newline="\r\n") as f:
        f.write("\n".join(keep).rstrip("\n") + "\n" + "\n".join(dryercal.footer(on, base, readings)) + "\n")
    cal_state(board["BACKUPS"], known=True, chosen=None)
    cal_ask(on, percal.read_values(), only_dryer)


def cal_board(p):
    """The folder of the dryer to calibrate: the one picked in the app, else the last one used."""
    bid = p.get("board")
    if not bid:
        board = last_board()
        bid = board["BOARD"] if board else ""
    folder = os.path.join(BACKUPS, bid)
    if not re.fullmatch(r"[BN]-[A-Za-z0-9_-]+", bid) or not os.path.isdir(folder):
        raise Done(False, "cal_no_dryer")
    cal_load(folder)
    return folder


def status_of(board):
    try:
        return open(board["STATUSFILE"], encoding="utf-8").readline().strip()
    except OSError:
        return ""


def must(code, what, tool, *args):
    rc, out = run(tool, *args)
    if rc != 0:
        raise Done(False, code, detail=reason(out) or what)
    return out


def levels():
    sys.path.insert(0, TOOLS)
    import setmax
    return setmax.LEVELS


def build(p, board):
    """Step 4 up to the write: the same builders in the same order as fauxpi.sh cmd_flash."""
    st = status_of(board)
    if not os.path.isfile(board["MYMOD"]) or st not in GOOD:
        raise Done(False, "no_backup")
    lv = {c: n for c, n, _ in levels()}
    maxc = p.get("max")
    if maxc not in lv:
        raise Done(False, "bad_level")
    stage("build", "Building the firmware from your own backup")
    mod, fw, bk = board["MYMOD"], board["MYMODOS"], board["BACKUPS"]
    fail = "build_failed"
    must(fail, "update_mymod", "update_mymod.py", mod)
    must(fail, "make_oscal", "make_oscal.py", mod, fw, os.path.join(bk, "ONSCREEN_POINTS.bin"))
    for t in ("uartstat.py", "j26cmd.py", "steadyheat.py", "safetystops.py"):
        must(fail, t, t, fw)
    if maxc != 90:                                  # 90 C is the base build; the others are a copy of it
        hot = os.path.join(bk, f"MY_MOD_{maxc}C.bin")
        shutil.copyfile(fw, hot)
        must(fail, "setmax", "setmax.py", hot, str(maxc))
        fw = hot
    must(fail, "j26updater", "j26updater.py", fw, f"{ENV['KITVER']} {maxc} C")
    return fw, lv[maxc], maxc, st


# ------------------------------------------------------------------ jobs
def job_info(p):
    boards = []
    last = ""
    try:
        last = open(os.path.join(BACKUPS, "LAST_BOARD.txt"), encoding="utf-8").read().strip()
    except OSError:
        pass
    for bid in sorted(os.listdir(BACKUPS)):
        d = os.path.join(BACKUPS, bid)
        if not os.path.isdir(d) or not bid.startswith(("B-", "N-")):
            continue

        def read(name):
            try:
                return open(os.path.join(d, name), encoding="utf-8", errors="replace").read()
            except OSError:
                return ""
        flashes = [x for x in read("flash_log.txt").split("\n")
                   if "RESULT" in x and ("step 4" in x or "step 5" in x or "J26" in x)]
        boards.append(dict(id=bid, label=read("label.txt").strip(), status=read("backup_status.txt").strip(),
                           backup=os.path.isfile(os.path.join(d, "MY_FACTORY_BACKUP.bin")),
                           last=flashes[-1] if flashes else "", current=bid == last, path=d,
                           own=cal_values(d) != cal_tools()[2].DEFAULTS))
    sys.path.insert(0, TOOLS)
    import warn5v as w
    raise Done(True, "info", version=ENV["KITVER"], boards=boards,
               levels=[dict(c=c, name=n, tested=t) for c, n, t in levels()],
               own_calibration=any(b["own"] for b in boards if b["current"]), vmin=w.VMIN, vmax=w.VMAX)


def job_selftest(p):
    rc, out = run("fauxpi.py", "selftest")
    rc2, out2 = run("pyocd_run.py", "list", "--targets", quiet=True)
    raise Done(rc == 0 and "gd32f303cb" in out2.lower(), "selftest", detail=reason(out))


def job_measure(p):
    """Records a reading that's out of range in the kit's log. Nothing is connected."""
    run("warn5v.py", "--measure", answers=[("or Q to stop: ", str(p.get("volts", "")))], quiet=True)
    raise Done(True, "measured")


def job_test(p):
    warn5v(p, measure=True)
    probe()
    stage("connect", "Talking to the dryer's chip")
    idf = os.path.join(TMP, "board_id.bin")
    rc, out = run("fauxpi.py", "check", idf)
    if rc == 4:
        raise Done(False, "no_probe")
    if rc != 0:
        raise Done(False, "no_chip", detail=reason(out))
    rc, out = run("board.py", "show", idf, BACKUPS)
    raise Done(True, "connected", known="backed up on this computer" in out)


def job_backup(p):
    warn5v(p)
    raw, idf = os.path.join(TMP, "fauxpi_backup.bin"), os.path.join(TMP, "board_id.bin")
    if os.path.exists(raw):
        os.remove(raw)
    stage("read", "Reading the dryer's firmware")
    rc, out = run("fauxpi.py", "read", raw, "--uid", idf)
    if rc == 4:
        raise Done(False, "no_probe")
    if rc != 0 or not os.path.isfile(raw):
        raise Done(False, "read_failed", detail=reason(out))
    board = identify(p, new=True, have_id=True)
    dst = os.path.join(board["BACKUPS"], time.strftime("backup_%Y%m%d-%H%M%S.bin"))
    shutil.move(raw, dst)
    stage("check", "Checking the backup")
    rc, out = run("check_backup.py", dst, board["BACKUPS"])
    st = status_of(board)
    if st == "DIFFERENT":
        # Before telling anyone their dryer isn't supported, read it once more: a poor connection
        # can drop a few bytes, and that looks the same as different firmware.
        first = open(dst, "rb").read()
        stage("read", "Reading it a second time, to be sure")
        rc2, _ = run("fauxpi.py", "read", raw, "--uid", idf)
        again = open(raw, "rb").read() if rc2 == 0 and os.path.isfile(raw) else b""
        # the saved-settings and points pages may change between reads; the program can't
        if again[:0x1F000] != first[:0x1F000]:
            flashlog(board, "step 3 backup and check | two reads differ: not trusted")
            raise Done(False, "unsteady")
    flashlog(board, f"step 3 backup and check | status {st}")
    if rc == 0:                                     # check_backup.py has noted the dryer's values
        cal_state(board["BACKUPS"], known=True)
    newer = "NEWER factory build" in out
    raise Done(rc == 0, "backup_ok" if rc == 0 else "different" if st == "DIFFERENT" else "unreadable",
               status=st, newer=newer, board=board["BOARD"], label=board["BOARDLABEL"], path=board["BACKUPS"])


def job_flash(p):
    if p.get("confirm_write") is not True:
        raise Done(False, "not_confirmed")
    warn5v(p)
    board = identify(p)
    may = cal_choose(p, board)
    fw, level, maxc, st = build(p, board)
    stage("write", "Writing and checking every byte. Don't touch the wires.")
    rc, out = run("fauxpi.py", "write", fw,
                  answers=[("Type 1 and press Enter to flash", lambda so_far: "1" if may or OTHER not in so_far else "no")])
    if rc == 3 and OTHER in out:
        flashlog(board, "step 4 flash mod | NOT DONE, the dryer has other starting values")
        cal_found(out, board)
    head = f"step 4 flash mod | {level} {maxc} C | calibration on-screen calibration"
    if rc == 0:
        cal_state(board["BACKUPS"], known=True, chosen=None)
        flashlog(board, f"{head} | board {board['BOARD']} | backup check {st} | RESULT OK, verified")
        raise Done(True, "flashed", level=level, max=maxc, board=board["BOARD"],
                   cleared="CLEARING" in out, kept="Keeping the dryer's" in out)
    flashlog(board, f"{head} | RESULT FAILED")
    raise Done(False, "no_probe" if rc == 4 else "write_failed", detail=reason(out))


def job_restore(p):
    if p.get("confirm_write") is not True:
        raise Done(False, "not_confirmed")
    warn5v(p)
    board = identify(p)
    if not os.path.isfile(board["MYBACKUP"]):
        raise Done(False, "no_backup")
    stage("write", "Putting the factory firmware back. Don't touch the wires.")
    rc, out = run("fauxpi.py", "write", board["MYBACKUP"], answers=[("Type 1 and press Enter to flash", "1")])
    flashlog(board, "step 5 restore factory | choice 1 | RESULT " + ("OK, verified" if rc == 0 else "FAILED"))
    if "it isn't factory firmware any more" in out:
        raise Done(False, "backup_damaged", path=board["BACKUPS"])
    if rc == 0:
        cal_state(board["BACKUPS"], known=True)
        raise Done(True, "restored", board=board["BOARD"])
    raise Done(False, "no_probe" if rc == 4 else "write_failed", detail=reason(out))


def job_report(p):
    board = last_board()
    args = [HOME, ENV["KITVER"]] + ([board["BACKUPS"], board["BOARD"]] if board else [])
    rc, out = run("make_report.py", *args)
    raise Done(rc == 0, "report", path=os.path.join(HOME, "TEST REPORT.txt"), detail=reason(out))


def job_calibrate(p):
    """points: [{"chamber":"L","display":40,"measured":41.2}]"""
    folder = cal_board(p)
    if not cal_learn(folder):
        raise Done(False, "cal_unknown")
    csv = os.path.join(TMP, "calibration_points.csv")
    with open(csv, "w", encoding="utf-8") as f:
        f.write("chamber,display,flashed,measured\n")
        for q in p["points"]:
            f.write(f"{'L' if q['chamber'] == 'L' else 'R'},{float(q['display']):g},PC,{float(q['measured']):g}\n")
    rc, out = run("fit_calibration.py", csv)
    if rc == 0:
        shutil.copyfile(csv, os.path.join(folder, "calibration_points.csv"))
        dryercal, _, percal = cal_tools()
        cal_state(folder, chosen=dryercal.text(percal.read_values()))
    fits = re.findall(r"(left|right)\s*: real = ([\d.]+) x factory reading ([+-][\d.]+)\s+\((\d+) points, worst fit error ([\d.]+) C\)", out)
    raise Done(rc == 0, "calibrated", detail=reason(out),
               fits=[dict(side=a, scale=float(b), offset=float(c), points=int(n), worst=float(w)) for a, b, c, n, w in fits])


def job_calibration_reset(p):
    folder = cal_board(p)
    dst = os.path.join(KIT, CAL)
    if os.path.isfile(dst):
        shutil.copyfile(dst, dst.replace(".txt", ".previous.txt"))
    shutil.copyfile(os.path.join(RES, "kit", CAL), dst)
    dryercal, _, percal = cal_tools()
    cal_state(folder, chosen=dryercal.text(percal.DEFAULTS))
    raise Done(True, "calibration_reset")


def job_ports(p):
    code = ("import sys,json;sys.path.insert(0,sys.argv[1]);import fauxpi_bridge as b;"
            "print('PORTS'+json.dumps([[d,s,v in b.TTL_VIDS] for d,s,v in b.usb_ports()]))")
    r = subprocess.run([*PYTHON, "-c", code, LAPTOP], cwd=SUPPORT, env=ENV,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.search(r"^PORTS(.*)$", r.stdout, re.M)
    if not m:
        raise Done(False, "ports", detail=r.stderr.strip()[-300:])
    raise Done(True, "ports", ports=[dict(device=a, name=b, ttl=c) for a, b, c in json.loads(m.group(1))])


def j26(what, out_rc, board, label):
    rc, out = out_rc
    line = {0: "RESULT OK, verified", 4: "nothing to do, already on the dryer"}.get(rc)
    flashlog(board, f"{label} | board {board['BOARD']} | {line}" if line else f"{label} | NOT DONE")
    if OTHER in out:
        cal_found(out, board, only_dryer=True)      # over the cable the kit never puts its own values on
    if rc in (0, 4):
        cal_state(board["BACKUPS"], known=True, chosen=None)
    raise Done(rc in (0, 4), what if rc == 0 else "already" if rc == 4 else "j26_failed", detail=reason(out))


def job_j26update(p):
    if p.get("confirm_write") is not True or not p.get("port"):
        raise Done(False, "not_confirmed")
    board = last_board()
    if not board:
        raise Done(False, "no_backup")
    cal_load(board["BACKUPS"])
    cal_choose(p, board)
    fw, level, maxc, _ = build(p, board)
    stage("j26", "Updating over the cable. Leave the dryer plugged in and the cable connected.")
    j26("j26_updated", run("j26flash.py", "write", fw, "--board", board["BOARD"], "--backups", board["BACKUPS"],
                           "--port", p["port"], answers=[("Type UPDATE and press Enter", "UPDATE")]),
        board, f"J26 update | {level} {maxc} C")


def job_j26undo(p):
    if p.get("confirm_write") is not True or not p.get("port"):
        raise Done(False, "not_confirmed")
    board = last_board()
    if not board:
        raise Done(False, "no_backup")
    cal_load(board["BACKUPS"])
    stage("j26", "Going back to the build from before the last update")
    j26("j26_undone", run("j26flash.py", "undo", "--board", board["BOARD"], "--backups", board["BACKUPS"],
                          "--port", p["port"], answers=[("Type UPDATE and press Enter", "UPDATE")]),
        board, "J26 undo")


def job_graphs(p):
    days = [d for d in p.get("days", []) if re.fullmatch(r"\d{4}-\d\d-\d\d", d)]
    rc, out = run("fauxpi_bridge.py", "graphs", *days, "--out", LOGS, folder=LAPTOP)
    raise Done(rc == 0, "graphs", detail=(reason(out) or out.strip()[-300:]))


JOBS = {n[4:]: f for n, f in globals().items() if n.startswith("job_")}


FREE_JOBS = ("info", "ports", "graphs")            # these may run while another step is finishing
QUIET_JOBS = ("info", "ports", "measure", "selftest", "graphs", "report", "calibration_reset")


def no_names(text):
    """The person's user folder never lands in a log they may post."""
    home = os.path.expanduser("~")
    for h in {home, home.replace("\\", "\\\\"), home.replace("\\", "/")}:
        text = text.replace(h, "~")
    text = re.sub(r"(?i)\b[A-Z]:(\\{1,2}|/)Users(\\{1,2}|/)[^\\/\r\n\"'<>|:*?]+", "~", text)
    return re.sub(r"/Users/[^/\s\"']+", "~", text)


def no_labels(text):
    """A dryer's label can be somebody's name. It stays on the screen and out of the log."""
    text = re.sub(r"((?:Board|board|label for|Report for board): [BN]-[\w-]+)  \(.*\)", r"\1  (<label>)", text)
    words = set()
    for bid in os.listdir(BACKUPS) if os.path.isdir(BACKUPS) else ():
        try:
            with open(os.path.join(BACKUPS, bid, "label.txt"), encoding="utf-8", errors="replace") as f:
                words.add(f.read().strip())
        except OSError:
            pass
    for w in sorted((w for w in words if len(w) > 2), key=len, reverse=True):
        text = text.replace(w, "<label>")
    return text


def finish(job, data):
    """Adds the plain-English version, saves this step's full log, and reports."""
    out = "".join(TRANSCRIPT)
    if job not in QUIET_JOBS or not data["ok"]:
        x = explain.explain(job, out=out, **data)
        if WIN:
            x = explain.windows(x)
        data["say"] = x
        try:
            folder = os.path.join(HOME, "Logs")
            os.makedirs(folder, exist_ok=True)
            name = time.strftime("%Y-%m-%d %H.%M.%S ") + job
            path, n = os.path.join(folder, name + ".txt"), 1
            while os.path.exists(path):             # a second step within the same second
                n += 1
                path = os.path.join(folder, f"{name} {n}.txt")
            text = (f"Faux Pi for {'Windows' if WIN else 'Mac'}, kit {ENV.get('KITVER', '?')}\nStep: {job}   Result: {data['code']}\n"
                    f"{x['title']}\n{x['what']}\nDryer: {x['dryer']}\n\n--- everything the tools printed ---\n{out}")
            with open(path, "w", encoding="utf-8") as f:
                f.write(no_labels(no_names(text)))
            data["log"] = path
        except OSError as e:
            emit("log", text=f"(Couldn't save the log file: {e})")
    emit("result", **data)


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in JOBS:
        emit("result", ok=False, code="usage")
        return 2
    try:
        raw = sys.stdin.read()
        p = json.loads(raw) if raw.strip() else {}
        lock = None if sys.argv[1] in FREE_JOBS else alone()  # noqa: F841   held until this program ends
        prepare()
        ENV["KITVER"] = kitver()
        JOBS[sys.argv[1]](p)
        raise Done(False, "internal", detail="no result")
    except Done as d:
        cal_save()
        finish(sys.argv[1], d.data)
        return 0 if d.data["ok"] else 1
    except Exception as e:  # noqa: BLE001   reported to the app, never swallowed
        import traceback
        for t in traceback.format_exc().strip().split("\n"):
            emit("log", text=t)
            TRANSCRIPT.append(t + "\n")
        cal_save()
        finish(sys.argv[1], dict(ok=False, code="internal", detail=f"{type(e).__name__}: {e}"))
        return 1


if __name__ == "__main__":
    sys.exit(main())
