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


def run(name, what, scenario=None, stdin="", rc=None, must=(), mustnot=(), count=None, kit=KIT, timeout=300):
    """what = step name ("test", "menu", ...). Records PASS/FAIL with the reason."""
    env = dict(os.environ, FAUXPI_UNATTENDED="1")
    env.pop("FAUXPI_MOCK_PYOCD", None)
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


def core_tests(setup):
    noisy = ("ParseError", "load-svd", "Traceback")
    if setup:
        run("Setup (real: Python env, pyOCD, chip pack, self-test)", "setup",
            rc=0, must=["SETUP COMPLETE"], timeout=1800)
        # A setup that stopped partway leaves an environment without pip
        # (seen on Ubuntu without python3.X-venv). The next setup must rebuild it.
        venv = os.path.join(KIT, ".venv" if WIN else ".venv-linux")
        shutil.rmtree(venv, ignore_errors=True)
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", venv], check=True)
        run("Setup again after a half-made environment (no pip) rebuilds it", "setup",
            rc=0, must=["incomplete - rebuilding", "SETUP COMPLETE"], timeout=1800)
    reset_board_state()
    run("Test connection: no ST-Link", "test", "noprobe", rc=1, must=["can't see the ST-Link"])
    run("Test connection: chip doesn't answer", "test", "nochip", rc=1,
        must=["can't reach the dryer's chip", "GND"], mustnot=noisy)
    run("Test connection: chip answers", "test", "ok", rc=0, must=["[OK] CONNECTED"], mustnot=noisy)
    run("Back up: unknown (fake) firmware is refused", "backup", "ok", stdin="\n\n\n", rc=1,
        mustnot=["BACKUP DONE AND CHECKED"] + list(noisy[:2]))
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


def main():
    args = sys.argv[1:]
    print(f"Faux Pi kit tests on {sys.platform}, kit folder {KIT}")
    if not WIN:
        print(subprocess.run([BASH, "--version"], capture_output=True, text=True).stdout.splitlines()[0])
    core_tests(setup="--no-setup" not in args)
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
