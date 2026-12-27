"""The second link: used only when pyOCD can't connect, same checks, clear words."""
import os, shutil, stat, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
C = dict(confirm33=True); bad = n = 0
def check(what, ok, more=""):
    global bad, n; n += 1; bad += not ok; print("PASS" if ok else "FAIL", what, "" if ok else more)
def setup(mode, scenario="nochip"):
    b = tempfile.mkdtemp(prefix="fplink-", dir=TEMP); mem = os.path.join(b, "mem.bin")
    img = bytearray(b"\xff" * 131072); img[:8] = bytes.fromhex("0010002001010008"); open(mem, "wb").write(img)
    exe = os.path.join(b, "openocd"); here = os.path.dirname(os.path.abspath(__file__))
    if WIN:
        exe += ".bat"; open(exe, "w").write(f'@"{PY}" -I "{here}\\fake_openocd.py" %*\n')
    else: open(exe, "w").write(f'#!/bin/sh\nexec "{PY}" -I "{here}/fake_openocd.py" "$@"\n'); os.chmod(exe, 0o755)
    mock = os.path.join(RELEASE, "dev/ci/mock_pyocd.py")
    return b, mem, env(b, FAUXPI_MOCK_PYOCD=mock, FAUXPI_MOCK_SCENARIO=scenario, FAUXPI_MOCK_MEM=mem, FAUXPI_OPENOCD=exe, FAKE_OCD=mode)
b, mem, e = setup("ok"); r, log, evs = job(e, "test", volts="3.3", **C)
check("chip silent to pyOCD, reached by OpenOCD", r["code"] == "connected", r)
check("  and says so in plain words", any("second one" in x.get("text", "") for x in evs if x["ev"] == "note"))
# a restore, start to finish, over the second link
r, _, _ = job(e, "backup", **C); bdir = os.path.join(b, "s p/Home/Backups", os.listdir(os.path.join(b, "s p/Home/Backups"))[0]) if r["code"] == "different" else ""
check("steady read of unknown firmware is still refused", r["code"] == "different", r)
if not os.path.isdir(bdir): bdir = r.get("path", "")
new = bytearray(open(mem, "rb").read()); new[0x200:0x300] = b"\x5a" * 256; open(os.path.join(bdir, "MY_FACTORY_BACKUP.bin"), "wb").write(new)
r, log, _ = job(e, "restore", confirm_write=True, **C)
check("write over the second link, read back and verified", r["code"] == "restored" and open(mem, "rb").read() == bytes(new), (r, log))
shutil.rmtree(b)
b, mem, e = setup("glitch"); r, _, _ = job(e, "backup", **C)
check("two reads that differ: a connection problem, not 'unsupported dryer'", r["code"] == "unsteady", r); shutil.rmtree(b)
b, mem, e = setup("nochip"); r, _, evs = job(e, "test", volts="3.3", **C)
check("neither link gets through", r["code"] == "no_chip" and not r["ok"], r)
check("  weak board voltage pointed out", any("less than 3 volts" in x.get("text", "") for x in evs)); shutil.rmtree(b)
b, mem, e = setup("noprobe"); r, _, _ = job(e, "test", volts="3.3", **C)
check("second link can't open the stick: still 'no answer from the chip', not 'no ST-Link'", r["code"] == "no_chip", r); shutil.rmtree(b)
b, mem, e = setup("ok", "badwrite"); r, _, evs = job(e, "test", volts="3.3", **C)
check("pyOCD works: second link not used", r["code"] == "connected" and not any("second one" in x.get("text", "") for x in evs), r); shutil.rmtree(b)
sys.path.insert(0, os.path.join(ROOT, "engine")); import openocd_link as L
for c in ("erase --mass", "savemem 0x1ffff800 16 /tmp/x", "write32 0x40022000 1", "status extra"):
    try: L.translate([c]); check("refuses " + c, False)
    except ValueError: check("refuses " + c, True)
# the real, bundled OpenOCD must start, accept our settings, and report a missing stick (2026-12-26: a newer build had renamed one)
import subprocess, platform
base = os.path.join(os.environ.get("APP_RES") or os.path.join(ROOT, "build"), "openocd", "windows" if WIN else os.environ.get("ARCH") or platform.machine())
if os.path.exists(base):
    r = subprocess.run([sys.executable, "-B", L.__file__, "cmd", "-f", "480k", "-c", "status"], capture_output=True, text=True,
                       env=dict(os.environ, FAUXPI_OPENOCD=base + "/bin/openocd" + (".exe" if WIN else ""), FAUXPI_OPENOCD_SCRIPTS=base + "/openocd/scripts"))
    check("bundled OpenOCD runs and gets as far as looking for the stick", r.returncode == 3 and "clock speed 480 kHz" in r.stdout or "STLINK" in r.stdout, r.stdout + r.stderr)
print(n - bad, "of", n, "passed"); sys.exit(bool(bad))
