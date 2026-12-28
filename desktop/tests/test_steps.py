"""The real, unchanged tools against the author's pretend ST-Link and chip."""
import glob, json, os, shutil, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
base = tempfile.mkdtemp(prefix="fpsteps-", dir=TEMP); MEM = os.path.join(base, "chip.bin")
MOCK = os.path.join(RELEASE, "dev", "ci", "mock_pyocd.py")
def E(s): return env(base, FAUXPI_MOCK_PYOCD=MOCK, FAUXPI_MOCK_SCENARIO=s, FAUXPI_MOCK_MEM=MEM)
BK = os.path.join(base, "s p/Home/Backups"); n = bad = 0
def check(what, cond, info=""):
    global n, bad
    n += 1; bad += not cond; print("PASS" if cond else "FAIL", what, "" if cond else info)
C = dict(confirm33="3.3"); W = dict(C, volts="3.3", confirm_write=True)
def expect(what, scen, name, code, ok, **p):
    r, log, evs = job(E(scen), name, **p); check(what, r["code"] == code and r["ok"] is ok, (r, log[-6:])); return r, log, evs
r, _, _ = expect("info", "ok", "info", "info", True)
check("heat levels come from the kit", [x["c"] for x in r["levels"]] == [90, 95, 100], r)
r, log, _ = job(env(base), "selftest"); check("self-test with real pyOCD and the bundled chip pack", r["ok"], (r, log))
expect("4.7 V stops", "ok", "test", "volts_high", False, volts="4.7", **C)
check("4.7 V: pyOCD never ran", not os.path.exists(MEM))
expect("2.1 V stops", "ok", "test", "volts_low", False, volts="2.1", **C)
expect("no confirmation stops", "ok", "test", "not_confirmed", False, volts="3.3")
expect("no ST-Link", "noprobe", "test", "no_probe", False, volts="3.3", **C)
expect("chip silent", "nochip", "test", "no_chip", False, volts="3.3", **C)
expect("connected", "ok", "test", "connected", True, volts="3.29", **C)
r, log, _ = expect("loose wires: steps down in speed", "slowonly", "test", "connected", True, volts="3,3", **C)
check("  and says so", any("slower" in x for x in log), log)
expect("flash before any backup refused", "ok", "flash", "no_backup", False, max=90, **W)
expect("restore before any backup refused", "ok", "restore", "no_backup", False, **W)
r, _, _ = expect("unknown firmware refused", "ok", "backup", "different", False, label="Shop dryer #2", volts="3.3", **C)
check("label saved", r["label"] == "Shop dryer #2", r)
before = open(MEM, "rb").read()
expect("flash after a refused backup is refused", "ok", "flash", "no_backup", False, max=100, **W)
check("  chip untouched", open(MEM, "rb").read() == before)
board = glob.glob(BK + "/B-*")[0]
check("nothing saved as factory backup", not os.path.exists(board + "/MY_FACTORY_BACKUP.bin"))
open(board + "/MY_FACTORY_BACKUP.bin", "wb").write(os.urandom(131072))
expect("restore needs the write confirmation", "ok", "restore", "not_confirmed", False, volts="3.3", **C)
check("  chip untouched", open(MEM, "rb").read() == before)
expect("restore refuses a backup that isn't factory firmware", "ok", "restore", "backup_damaged", False, **W)
check("  chip untouched", open(MEM, "rb").read() == before)
expect("no write past 100 C", "ok", "flash", "no_backup", False, max=120, **W)
if WIN:
    r, _, _ = job(E("noprobe"), "test", volts="3.3", **C); check("messages say PC on Windows", "PC" in r["say"]["title"] and "USB driver" in " ".join(r["say"]["steps"]) and "Mac" not in json.dumps(r["say"]), r)
r, _, _ = expect("report", "ok", "report", "report", True); t = open(r["path"]).read(); check("  no personal path", base not in t and "/Users/" not in t and "\\Users\\" not in t)
expect("ports", "ok", "ports", "ports", True)
kitfile = os.path.join(base, "s p/Support/kit/tools/fauxpi.py"); open(kitfile, "a").write("\nraise SystemExit(9)\n")
open(os.path.join(base, "s p/Support/kit/tools/struct.py"), "w").write("raise SystemExit(9)\n")
expect("a changed or planted tool file is put right", "ok", "test", "connected", True, volts="3.3", **C)
logs = glob.glob(os.path.join(base, "s p/Home/Logs/*.txt")); check("a full log is saved for every step", len(logs) > 5, logs)
check("  with no user folder in it", not any(u in open(x, encoding="utf-8").read() for x in logs for u in ("/Users/", "\\Users\\", base)), [open(x, encoding="utf-8").read()[-700:] for x in logs][:1])
hang = os.path.join(base, "hang.py"); open(hang, "w").write("import sys,time\nif 'list' in sys.argv: print('0 STLink'); sys.exit(0)\ntime.sleep(60)\n")
r, _, _ = job(env(base, FAUXPI_MOCK_PYOCD=hang, FAUXPI_SILENCE="2"), "test", volts="3.3", **C); check("hardware that hangs is given up on", r["code"] == "timeout", r)
log = open(board + "/flash_log.txt").read(); check("voltage readings in the kit's log", "3.29 V ok" in log, log)
shutil.rmtree(base); print(n - bad, "of", n, "passed"); sys.exit(bool(bad))
