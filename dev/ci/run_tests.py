# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Automated kit tests, run by GitHub CI on Windows, Linux and macOS.

Runs the real steps (Faux Pi.bat / tools\\steps on Windows, fauxpi.sh
elsewhere) unattended, with a fake ST-Link (dev/ci/mock_pyocd.py) standing in
for the hardware, and checks each step's exit code and messages.

  python dev/ci/run_tests.py              all tests, including real setup
  python dev/ci/run_tests.py --no-setup   skip setup (environment already made)
  python dev/ci/run_tests.py --network    Windows only: network-drive tests
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WIN = os.name == "nt"
MOCK = os.path.join(KIT, "dev", "ci", "mock_pyocd.py")
TMP = tempfile.mkdtemp(prefix="fauxpi-ci-")
RESULTS = []
# macOS: test the Mac's own bash 3.2 (what users get), not a newer Homebrew bash.
BASH = "/bin/bash" if sys.platform == "darwin" else "bash"


def run(name, what, scenario=None, stdin="", rc=None, must=(), mustnot=(), count=None, kit=KIT, timeout=300,
        extra_env=None):
    """what = step name ("test", "menu", ...). Records PASS/FAIL with the reason."""
    env = dict(os.environ, FAUXPI_UNATTENDED="1", FAUXPI_PYTHON=sys.executable)
    env.pop("FAUXPI_MOCK_PYOCD", None)
    env.update(extra_env or {})
    if scenario:
        env.update(FAUXPI_MOCK_PYOCD=MOCK, FAUXPI_MOCK_SCENARIO=scenario,
                   FAUXPI_MOCK_MEM=os.path.join(TMP, "mock_flash.bin"))
    if WIN:
        script = os.path.join(kit, "Faux Pi.bat") if what == "menu" else os.path.join(kit, "tools", "steps", what + ".bat")
        cmd = ["cmd", "/d", "/c", script]
    else:
        cmd = [BASH, os.path.join(kit, "fauxpi.sh")] + ([] if what == "menu" else [what])
    # Own process group, so a hung step (and anything it started) can be killed as a whole.
    extra = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WIN else {"start_new_session": True}
    if WIN:
        # cmd's "set /p" reads a pipe in one gulp (every queued answer at once), but a
        # file one line at a time: give Windows its answers as a CRLF file.
        ans = os.path.join(TMP, "answers.txt")
        with open(ans, "wb") as f:
            f.write(stdin.replace("\r\n", "\n").replace("\n", "\r\n").encode())
        feed, data = open(ans, "rb"), None
    else:
        feed, data = subprocess.PIPE, stdin.encode()
    p = subprocess.Popen(cmd, stdin=feed, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         cwd=kit, env=env, **extra)
    try:
        raw, _ = p.communicate(data, timeout=timeout)
        code = p.returncode
    except subprocess.TimeoutExpired:
        if WIN:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        else:
            import signal
            os.killpg(p.pid, signal.SIGKILL)
        try:
            raw, _ = p.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            raw = b""
        code = "TIMEOUT"
    out = (raw or b"").decode("utf-8", "replace")
    if WIN:
        feed.close()
    problems = []
    if rc is not None and code != rc:
        problems.append(f"exit code {code}, expected {rc}")
    for m in must:
        if m.lower() not in out.lower():
            problems.append(f"missing {m!r}")
    for m in mustnot:
        if m.lower() in out.lower():
            problems.append(f"should not show {m!r}")
    if count:
        text, n = count
        got = out.lower().count(text.lower())
        if got != n:
            problems.append(f"{text!r} shown {got} times, expected {n}")
    RESULTS.append((name, not problems, problems))
    mark = "PASS" if not problems else "FAIL"
    print(f"\n===== {mark}: {name}  (exit {code})", flush=True)
    if problems:
        print("  " + "\n  ".join(problems))
        print("----- output -----\n" + out[-6000:] + "\n------------------")
    return out


def menu_keys(*keys):
    """Both menus read one answer per line when FAUXPI_UNATTENDED is set."""
    return "".join(k + "\n" for k in keys)


def reset_board_state():
    shutil.rmtree(os.path.join(KIT, "backups"), ignore_errors=True)
    for f in ("mock_flash.bin",):
        p = os.path.join(TMP, f)
        if os.path.exists(p):
            os.remove(p)


def mismatch_test():
    """Step 3 on unknown firmware: the mismatch package exists, holds the report and the
    dump, and the report (the part people may post) carries no computer path."""
    import glob
    import zipfile
    problems = []
    rpts = glob.glob(os.path.join(KIT, "backups", "*", "FIRMWARE MISMATCH", "FIRMWARE MISMATCH REPORT.txt"))
    zips = glob.glob(os.path.join(KIT, "backups", "*", "FIRMWARE MISMATCH", "FauxPi-firmware-mismatch-*.zip"))
    if len(rpts) != 1 or len(zips) != 1:
        problems.append(f"expected 1 report + 1 zip, found {len(rpts)} + {len(zips)}")
    else:
        text = open(rpts[0], encoding="utf-8").read()
        names = zipfile.ZipFile(zips[0]).namelist()
        if not any(n.endswith(".bin") for n in names) or "FIRMWARE MISMATCH REPORT.txt" not in names:
            problems.append(f"zip holds {names}")
        bins = [n for n in names if n.endswith(".bin")]
        if bins and len(zipfile.ZipFile(zips[0]).read(bins[0])) != 128 * 1024:
            problems.append("firmware in the zip isn't 128 KB")
        home = os.path.expanduser("~")
        for bad in (home, KIT, "Users", "/home/"):
            if bad and bad in text:
                problems.append(f"report shows {bad!r}")
        if "sha256" not in text:
            problems.append("report has no checksum")
    RESULTS.append(("Back up: unknown firmware makes a private mismatch package + a postable report",
                    not problems, problems))
    print(f"\n===== {'PASS' if not problems else 'FAIL'}: mismatch package")
    if problems:
        print("  " + "\n  ".join(problems))


# Takes the dryer's chip and the rest of its pack out of pyOCD's saved list, like a
# failed download does.
DROP_CHIP = """
import json, cmsis_pack_manager
path = cmsis_pack_manager.Cache(True, False).index_path
index = json.load(open(path, encoding="utf-8"))
pack = lambda device: (device["from_pack"]["vendor"], device["from_pack"]["pack"])
chip = next(v for k, v in index.items() if k.upper().startswith("GD32F303CB"))
left = {k: v for k, v in index.items() if pack(v) != pack(chip)}
with open(path, "w", encoding="utf-8") as f:
    json.dump(left, f)
"""

PACK_FOLDER = """
import os, cmsis_pack_manager
print(os.path.join(cmsis_pack_manager.Cache(True, False).data_path, "GigaDevice", "GD32F30x_DFP"))
"""
# Every website through a proxy that isn't there (port 9), so no download gets an answer.
OFFLINE = {k: "http://127.0.0.1:9" for k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY")}
OFFLINE.update(NO_PROXY="", no_proxy="", PIP_RETRIES="0")


def chip_pack_tests(vpy):
    """The chip's pack without pyOCD's big list, with a simulated website and pack."""
    p = subprocess.run([vpy, "-u", os.path.join(KIT, "dev", "ci", "test_chip_pack.py")],
                       capture_output=True, text=True, errors="replace", timeout=300)
    print(p.stdout + p.stderr, flush=True)
    for line in p.stdout.splitlines():
        if line.startswith(("PASS  ", "FAIL  ")):
            RESULTS.append(("Chip pack: " + line[6:], line.startswith("PASS"), []))
    if " passed, 0 failed" not in p.stdout and not any(n.startswith("Chip pack") and not ok for n, ok, _ in RESULTS):
        RESULTS.append(("Chip pack tests ran to the end", False, [(p.stdout + p.stderr)[-800:]]))


def core_tests(setup):
    noisy = ("ParseError", "load-svd", "Traceback")
    pyver = "Python %d.%d." % sys.version_info[:2]    # setup must use the Python this test runs on
    if setup:
        run("Setup (real: Python env, pyOCD, chip pack, self-test)", "setup",
            rc=0, must=["SETUP COMPLETE", pyver], timeout=1800)
        # A setup that stopped partway leaves an environment without pip
        # (seen on Ubuntu without python3.X-venv). The next setup must rebuild it.
        venv = os.path.join(KIT, ".venv" if WIN else ".venv-linux")
        shutil.rmtree(venv, ignore_errors=True)
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", venv], check=True)
        run("Setup again after a half-made environment (no pip) rebuilds it", "setup",
            rc=0, must=["incomplete - rebuilding", "SETUP COMPLETE", pyver], timeout=1800)
        # One failed download leaves the chip out of pyOCD's saved list (seen on GitHub).
        # Simulated: no website answers, so these two don't depend on any website.
        vpy = os.path.join(venv, "Scripts", "python.exe") if WIN else os.path.join(venv, "bin", "python")
        chip_pack_tests(vpy)
        subprocess.run([vpy, "-c", DROP_CHIP], check=True)
        run("Setup again, chip missing from pyOCD's list, no website answers: uses the pack on this computer",
            "setup", rc=0, must=["chip list is incomplete", "already on this computer", "SETUP COMPLETE"],
            timeout=1800, extra_env=OFFLINE)
        subprocess.run([vpy, "-c", DROP_CHIP], check=True)
        packs = subprocess.run([vpy, "-c", PACK_FOLDER], check=True, capture_output=True, text=True).stdout.strip()
        os.rename(packs, packs + "-aside")
        try:
            run("Setup, no pack on this computer, no website answers: stops and says why", "setup",
                rc=1, must=["aren't answering", "Nothing is wrong with the kit"], mustnot=["SETUP COMPLETE"],
                timeout=1800, extra_env=OFFLINE)
        finally:
            shutil.rmtree(packs, ignore_errors=True)
            os.rename(packs + "-aside", packs)
        run("Setup again after that works", "setup", rc=0, must=["SETUP COMPLETE"], timeout=1800,
            extra_env=OFFLINE)
    reset_board_state()
    run("Test connection: no ST-Link", "test", "noprobe", rc=1, must=["can't see the ST-Link"])
    run("Test connection: chip doesn't answer", "test", "nochip", rc=1,
        must=["can't reach the dryer's chip", "GND"], mustnot=noisy)
    run("Test connection: chip answers", "test", "ok", rc=0, must=["[OK] CONNECTED"], mustnot=noisy)
    run("Test connection: steps down to a slower clock when the wires can't keep up", "test",
        "slowonly", rc=0, must=["Trying again slower", "[OK] CONNECTED"], mustnot=noisy)
    run("Back up: ID + firmware in ONE connection; unknown (fake) firmware is refused", "backup",
        "ok", stdin="\n\n\n", rc=1, count=("> pyocd cmd (", 1),
        mustnot=["BACKUP DONE AND CHECKED"] + list(noisy[:2]),
        must=["different version", "FIRMWARE MISMATCH REPORT.txt", "send PRIVATELY"])
    mismatch_test()
    log_test()
    run("Back up: no ST-Link", "backup", "noprobe", stdin="\n\n\n", rc=1, must=["can't see the ST-Link"])
    run("Flash: refuses without a good backup", "flash", "ok", stdin="\n\n\n", rc=1,
        must=["No good backup"], mustnot=["Writing", "SUCCESS"])
    report = run("Test report", "report", rc=0, must=["TEST REPORT.txt"])
    rpt = os.path.join(KIT, "TEST REPORT.txt")
    ok = os.path.exists(rpt)
    leaks = []
    if ok:
        text = open(rpt, encoding="utf-8", errors="replace").read()
        home = os.path.expanduser("~")
        user = os.environ.get("USERNAME") or os.environ.get("USER") or ""
        if home and home in text:
            leaks.append("home folder path")
        if len(user) > 2 and re.search(r"\b" + re.escape(user) + r"\b", text):
            leaks.append("user name")
        os.remove(rpt)
    RESULTS.append(("Test report has no personal paths or names", ok and not leaks,
                    ["report missing"] if not ok else [f"contains {l}" for l in leaks]))
    print(f"\n===== {'PASS' if ok and not leaks else 'FAIL'}: Test report has no personal paths or names {leaks}")
    run("Menu opens and shows status", "menu", stdin=menu_keys("q"), rc=0,
        must=["Setup:  done", "Guided"])
    run("Menu: failed step offers retry; R retries, M returns", "menu", "noprobe",
        stdin=menu_keys("2", "r", "m", "q"), rc=0,
        must=["didn't finish"], count=("can't see the ST-Link", 2))
    run("Menu: Guided stops at the first [X]", "menu", "noprobe",
        stdin=menu_keys("g", "m", "q"), rc=0,
        must=["Guided stopped"], count=("can't see the ST-Link", 1))
    reset_board_state()


def j26_test():
    """The J26 log tool starts with the kit's own Python and lists the serial ports; the port is never guessed."""
    tool = os.path.join(KIT, "J26 USB logger", "laptop", "fauxpi_bridge.py")
    p = subprocess.run([sys.executable, "-I", tool, "ports"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
    out = p.stdout.decode("utf-8", "replace")
    sys.path.insert(0, os.path.dirname(tool))
    import fauxpi_bridge as fb
    fb.save_settings = lambda cfg: None
    fb.usb_ports = lambda: [("COM4", "Some printer", None), ("COM9", "USB Serial Port", next(iter(fb.TTL_VIDS)))]
    port = fb.pick_port({})
    why = [] if p.returncode == 0 and "Traceback" not in out else [out[-300:]]
    if port != "COM9":
        why.append(f"picked {port}, not the USB-TTL adapter")
    RESULTS.append(("J26 log: starts, lists ports, picks the USB-TTL adapter", not why, why))
    print(f"\n===== {'FAIL' if why else 'PASS'}: J26 log tool {why}")


def log_test():
    """After step 2 runs and a step 3 that identified the board: the board's flash_log.txt
    has one line per connection (step 2's, held until the board was known, included), and
    session_log.txt has the tools' output with no home folder or user name in it."""
    import glob
    problems = []
    logs = glob.glob(os.path.join(KIT, "backups", "*", "flash_log.txt"))
    if len(logs) != 1:
        problems.append(f"expected one board flash_log.txt, found {len(logs)}")
    else:
        fl = open(logs[0], encoding="utf-8", errors="replace").read()
        for want in ("connection connect + read ID |", "kHz", "connection read |", "FAILED at 1800 kHz"):
            if want not in fl:
                problems.append(f"flash_log.txt has no '{want}'")
        sl_path = os.path.join(os.path.dirname(logs[0]), "session_log.txt")
        if not os.path.isfile(sl_path):
            problems.append("no session_log.txt")
        else:
            sl = open(sl_path, encoding="utf-8", errors="replace").read()
            for want in ("===== ", "fauxpi.py check", "fauxpi.py read", "check_backup.py", "> pyocd cmd ("):
                if want not in sl:
                    problems.append(f"session_log.txt has no '{want}'")
            if "\x1b[" in sl:
                problems.append("session_log.txt has color codes")
            home = os.path.expanduser("~")
            user = os.environ.get("USERNAME") or os.environ.get("USER") or ""
            if home and home in sl:
                problems.append("session_log.txt has the home folder path")
            if len(user) > 2 and re.search(r"\b" + re.escape(user) + r"\b", sl):
                problems.append("session_log.txt has the user name")
    for f in ("fauxpi_pending_session.txt", "fauxpi_pending_flashlog.txt"):
        if os.path.exists(os.path.join(KIT, "tmp", f)):
            problems.append(f"held lines not filed: tmp/{f} still there")
    name = "Logs: connection times in flash_log.txt, full output in session_log.txt"
    RESULTS.append((name, not problems, problems))
    print(f"\n===== {'PASS' if not problems else 'FAIL'}: {name}")
    if problems:
        print("  " + "\n  ".join(problems))


def static_tests():
    """Checks that need no dryer and no setup."""
    r = subprocess.run([sys.executable, "-I", os.path.join(KIT, "dev", "ci", "bat_lint.py"), KIT],
                       capture_output=True, text=True)
    name = ".bat files: no %KITVER% (or other value with brackets) inside ( ) blocks"
    RESULTS.append((name, r.returncode == 0, r.stdout.strip().splitlines()))
    print(f"\n===== {'PASS' if r.returncode == 0 else 'FAIL'}: {name}\n{r.stdout}")
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); import kitlog as k\n"
        "cases = {'Saved 20 bytes to C:/Users/SOMEON~1/Desktop/x.bin': 'Saved 20 bytes to %USERPROFILE%/Desktop/x.bin',\n"
        "  'C:\\\\Users\\\\Some One\\\\Desktop\\\\kit': '%USERPROFILE%\\\\Desktop\\\\kit',\n"
        "  '/home/alice/kit/tmp': '%USERPROFILE%/kit/tmp',\n"
        "  'as kitlogtestuser now': 'as <user> now',\n"
        "  '\\x1b[92m[OK]\\x1b[0m': '[OK]'}\n"
        "bad = [(i, k._clean(i)) for i, o in cases.items() if k._clean(i) != o]\n"
        "print(bad); sys.exit(1 if bad else 0)\n")
    env = dict(os.environ, USERNAME="kitlogtestuser", USER="kitlogtestuser")
    r = subprocess.run([sys.executable, "-I", "-c", code, os.path.join(KIT, "tools")],
                       capture_output=True, text=True, env=env)
    name = "Logs: user folder paths (any spelling) and the account name are removed"
    RESULTS.append((name, r.returncode == 0, [(r.stdout + r.stderr).strip()]))
    print(f"\n===== {'PASS' if r.returncode == 0 else 'FAIL'}: {name}\n{r.stdout}{r.stderr}")
    # The 5V warning / 3.3V pin check (tools/warn5v.py): answers as a person types them.
    w5 = os.path.join(KIT, "tools", "warn5v.py")
    env = {k: v for k, v in os.environ.items() if k not in ("FAUXPI_UNATTENDED", "FAUXPI_KITLOG")}
    cases = [(["--measure"], "4.7\n", 1, "TOO HIGH"), (["--measure"], "5.02 V\n", 1, "TOO HIGH"),
             (["--measure"], "3.29\n3.3\n", 0, "good"), (["--measure"], "2.1\n3,31\n3v3\n", 0, "too low"),
             (["--measure"], "q\n", 1, "Stopped"), ([], "3.3\n", 0, "OK."), ([], "yes\nq\n", 1, "Not yet"),
             ([], "", 1, "Stopped")]
    bad = []
    for args, stdin, want_rc, want in cases:
        r = subprocess.run([sys.executable, "-I", w5, *args], input=stdin, capture_output=True,
                           text=True, env=env)
        if r.returncode != want_rc or want not in r.stdout:
            bad.append(f"{args} {stdin!r}: exit {r.returncode}, wanted {want_rc} and '{want}'")
    name = "5V warning: 3.3V pin reading above 3.6 V stops the step; Q stops; 3.3 goes on"
    RESULTS.append((name, not bad, bad))
    print(f"\n===== {'PASS' if not bad else 'FAIL'}: {name}" + ("\n  " + "\n  ".join(bad) if bad else ""))


def network_tests():
    """Windows: the kit must stop clearly when run from a network share."""
    share = "FauxPiCI"
    subprocess.run(["net", "share", f"{share}={KIT}", "/grant:everyone,full"], capture_output=True)
    subprocess.run(["net", "use", "Z:", "/delete", "/y"], capture_output=True)
    m = subprocess.run(["net", "use", "Z:", rf"\\localhost\{share}"], capture_output=True, text=True)
    if m.returncode:
        RESULTS.append(("Network drive: map Z: (test setup)", False, [m.stdout + m.stderr]))
        return
    try:
        run("Network drive (mapped Z:) is refused", "menu", stdin="q\n", rc=1, must=["NETWORK drive"], kit="Z:\\")
        run("Network path (\\\\server\\share) is refused", "menu", stdin="q\n", rc=1, must=["NETWORK drive"],
            kit=rf"\\localhost\{share}")
    finally:
        subprocess.run(["net", "use", "Z:", "/delete", "/y"], capture_output=True)
        subprocess.run(["net", "share", share, "/delete", "/y"], capture_output=True)


def spaces_test():
    """Windows: a kit folder with spaces in its path still works (8.3 names) or says why."""
    dst = os.path.join(os.environ.get("SystemDrive", "C:") + "\\", "Faux Pi CI Folder", "kit")
    shutil.rmtree(os.path.dirname(dst), ignore_errors=True)
    shutil.copytree(KIT, dst, ignore=shutil.ignore_patterns(".git", ".venv*", "backups", "tmp"))
    try:
        out = run("Folder with spaces: menu opens (or explains)", "menu", stdin="q\n", kit=dst)
        last = RESULTS[-1]
        if not last[1]:
            return
        if "SPACE" in out and "Setup:" not in out:
            RESULTS[-1] = (last[0], False, ["stopped with the spaces message (8.3 names off on this drive)"])
    finally:
        shutil.rmtree(os.path.dirname(dst), ignore_errors=True)


def points_tests():
    """Step 4 keeps on-screen points only while the starting values are unchanged."""
    p = subprocess.run([sys.executable, "-u", os.path.join(KIT, "dev", "ci", "test_points.py")],
                       capture_output=True, text=True, errors="replace")
    print(p.stdout + p.stderr, flush=True)
    for line in p.stdout.splitlines():
        if line.startswith(("PASS  ", "FAIL  ")):
            RESULTS.append(("On-screen points: " + line[6:], line.startswith("PASS"), [] if line.startswith("PASS") else [p.stdout[-800:]]))
    if p.returncode != 0 and not any(r[0].startswith("On-screen points") and not r[1] for r in RESULTS):
        RESULTS.append(("On-screen points tests ran", False, [p.stdout[-800:] + p.stderr[-800:]]))


def calibration_tests():
    """Step 7 converts readings with the values on the dryer; restore checks its file; labels stay out of logs."""
    r = subprocess.run([sys.executable, "-u", os.path.join(KIT, "dev", "ci", "test_calibration.py")],
                       capture_output=True, text=True, errors="replace")
    print(r.stdout + r.stderr, flush=True)
    for line in r.stdout.splitlines():
        if line.startswith(("PASS  ", "FAIL  ")):
            RESULTS.append(("Calibration: " + line[6:], line.startswith("PASS"), [] if line.startswith("PASS") else ["see above"]))
    if r.returncode != 0 and not any(n.startswith("Calibration") and not ok for n, ok, _ in RESULTS):
        RESULTS.append(("Calibration tests ran", False, [(r.stdout + r.stderr)[-1500:]]))


def j26_posix_tests():
    """macOS and Linux: the J26 log window, map, graphs and ports, against a simulated adapter."""
    r = subprocess.run([sys.executable, "-u", os.path.join(KIT, "dev", "ci", "test_j26_posix.py")],
                       capture_output=True, text=True, errors="replace", timeout=600)
    print(r.stdout + r.stderr, flush=True)
    for line in r.stdout.splitlines():
        if line.startswith(("PASS  ", "FAIL  ")):
            RESULTS.append(("J26 log window: " + line[6:], line.startswith("PASS"), [] if line.startswith("PASS") else ["see above"]))
    if "ALL PASS" not in r.stdout and not any(n.startswith("J26 log window") and not ok for n, ok, _ in RESULTS):
        RESULTS.append(("J26 log window tests ran to the end", False, [(r.stdout + r.stderr)[-1500:]]))


def main():
    args = sys.argv[1:]
    print(f"Faux Pi kit tests on {sys.platform}, kit folder {KIT}")
    if not WIN:
        print(subprocess.run([BASH, "--version"], capture_output=True, text=True).stdout.splitlines()[0])
    static_tests()
    core_tests(setup="--no-setup" not in args)
    points_tests()
    calibration_tests()
    j26_test()
    if not WIN:
        j26_posix_tests()
    if WIN and "--network" in args:
        network_tests()
        spaces_test()
    failed = [r for r in RESULTS if not r[1]]
    print("\n================ SUMMARY ================")
    for name, ok, why in RESULTS:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else "  -> " + "; ".join(why)))
    print(f"  {len(RESULTS) - len(failed)} passed, {len(failed)} failed")
    shutil.rmtree(TMP, ignore_errors=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
