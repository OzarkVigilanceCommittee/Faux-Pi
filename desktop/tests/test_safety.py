"""What must stay safe when something goes wrong, on a made-up factory image (pretend.py) and the author's pretend chip."""
import glob, json, os, re, shutil, signal, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
import pretend
n = bad = 0
def check(what, ok, more=""):
    global n, bad; n += 1; bad += not ok; print("PASS" if ok else "FAIL", what, "" if ok else str(more)[-1500:], flush=True)
base = tempfile.mkdtemp(prefix="fpsafe-", dir=TEMP); RESX, FACTORY = pretend.resources(base)
MOCK = os.path.join(RELEASE, "dev", "ci", "mock_pyocd.py"); W = dict(confirm33="3.3", volts="3.3", confirm_write=True)
class Dryer:
    """One computer (its folders) with one dryer connected. Another dryer = another uid."""
    def __init__(s, name): s.base = os.path.join(base, name); os.makedirs(s.base); s.uid = 0x30; s.mem = os.path.join(s.base, "chip.bin"); s.put(FACTORY)
    def put(s, b): open(s.mem, "wb").write(b)
    def get(s): return open(s.mem, "rb").read()
    def env(s, scenario="ok", mock=None, **k):
        m = os.path.join(s.base, f"mock{s.uid:x}.py"); open(m, "w", encoding="utf-8").write(open(MOCK, encoding="utf-8").read().replace("range(0x30, 0x3C)", f"range({s.uid}, {s.uid} + 12)"))
        return env(s.base, FAUXPI_RESOURCES=RESX, FAUXPI_MOCK_PYOCD=mock or m, FAUXPI_MOCK_SCENARIO=scenario, FAUXPI_MOCK_MEM=s.mem, **k)
    def do(s, name, scenario="ok", **p): s.r, s.log, s.evs = job(s.env(scenario), name, **{**W, **p}); return s.r
    def folder(s): return next(b["path"] for b in s.do("info")["boards"] if b["current"])
    def info(s): return next(b for b in s.do("info")["boards"] if b["current"])
    def on(s):
        """The starting values in the pretend chip, read with the kit's own code."""
        r = subprocess.run([PY, "-I", "-B", "-c", "import sys,json;sys.path.insert(0,sys.argv[1]);import dryercal;print(json.dumps(dryercal.of(open(sys.argv[2],'rb').read())))", os.path.join(RESX, "kit", "tools"), s.mem], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr; return json.loads(r.stdout)
def readings(error, typo=False): return [dict(chamber=c, display=d, measured=d - error - (10 if typo and (c, d) == ("L", 70) else 0)) for c in "LR" for d in (40, 55, 70, 85, 100)]
def air(before, after, error, shown=100):
    """Real air when the display shows `shown`, on a dryer that read `error` too high with the values `before`."""
    out = []
    for side in ("left", "right"):
        s = (shown + after[side + "_offset"]) / after[side + "_scale"]; out.append(round(before[side + "_scale"] * s - before[side + "_offset"] - error, 1))
    return out

print("--- the whole way"); d = Dryer("a")
check("back up a factory dryer", d.do("backup", label="Jane Doe")["code"] == "backup_ok" and d.r["status"] == "STOCK_MATCH", d.r)
check("a different chip image is written", d.do("flash", max=100)["code"] == "flashed" and d.get() != FACTORY, d.r); kits = d.on()
check("a write that doesn't verify is caught", d.do("restore", "badwrite")["code"] == "write_failed", (d.r, d.log[-5:]))
check("restore", d.do("restore")["code"] == "restored", d.r); check("  every factory byte is back", d.get() == FACTORY)

print("--- 1: calibration"); d.do("backup"); d.do("flash", max=90)
for i in (1, 2, 3): check(f"save {i} of the same readings", d.do("calibrate", points=readings(4))["ok"], d.r)
check("still one correction after three saves", d.do("flash", max=90)["ok"] and air(kits, d.on(), 4) == [100, 100], (d.r, air(kits, d.on(), 4)))
one = d.on(); check("a typo", d.do("calibrate", points=readings(2, True))["ok"]); check("  fixed and saved again", d.do("calibrate", points=readings(2))["ok"])
check("  only the right one counts", d.do("flash", max=95)["ok"] and air(one, d.on(), 2) == [100, 100], air(one, d.on(), 2)); mine = d.on()
check("too few readings are refused", not d.do("calibrate", points=readings(4)[:2])["ok"])
check("back to the kit's values, asked for by the person: no question", d.do("calibration_reset")["ok"] and d.do("flash", max=90)["code"] == "flashed" and d.on() == kits, (d.r, d.on()))
d.do("restore"); check("readings taken on factory firmware", d.do("calibrate", points=readings(3))["ok"] and d.do("flash", max=90)["ok"], d.r); f = d.on()
check("  are read with the factory's formula", all(abs(f[s + "_scale"] * (50 + 73) - f[s + "_offset"] - 70) < .1 for s in ("left", "right")), f)

print("--- 1: two dryers on one computer"); first = d.info(); a = d.on(); amem = d.get()
d.uid = 0x50; d.put(FACTORY); d.do("backup", label="Second"); check("the second dryer starts with the kit's values", d.do("flash", max=90)["ok"] and d.on() == kits, d.on())
check("  and has none of its own", not d.info()["own"]); check("calibrating the first one from the list", d.do("calibrate", points=readings(1), board=first["id"])["ok"], d.r)
check("  leaves the second alone", d.do("flash", max=90)["ok"] and d.on() == kits, d.on()); d.uid = 0x30; d.put(amem)
check("  and reaches the first", d.do("flash", max=90)["ok"] and air(a, d.on(), 1) == [100, 100], d.on())
check("a made-up dryer name is refused", d.do("calibrate", points=readings(1), board="../x")["code"] == "cal_no_dryer", d.r)

print("--- 7: a dryer calibrated somewhere else"); e = Dryer("b"); e.put(d.get()); own = e.on(); before = e.get(); e.do("backup")
check("flash asks first", e.do("flash", max=90)["code"] == "other_values" and not e.r["ok"], e.r); check("  nothing was written", e.get() == before)
check("  and says what it means", "at 70 °C the left display would read" in e.r["say"]["what"] and e.r["say"]["dryer"].startswith("Nothing was changed"), e.r)
check("asking again changes nothing", e.do("flash", max=90)["code"] == "other_values")
check("keep the dryer's", e.do("flash", max=95, calibration="dryer")["code"] == "flashed" and e.on() == own, (e.r, own, e.on())); check("  no question the next time", e.do("flash", max=90)["code"] == "flashed" and e.on() == own, e.r)
e = Dryer("c"); e.put(before); e.do("backup"); check("or use the kit's", e.do("flash", max=90, calibration="computer")["code"] == "flashed" and e.on() == kits, (e.r, e.on()))
e.put(before); check("flashed elsewhere since the last backup: the kit's tool notices, the app asks", e.do("flash", max=90)["code"] == "other_values" and e.get() == before, e.r)
check("  keep the dryer's", e.do("flash", max=90, calibration="dryer")["ok"] and e.on() == own, (e.r, e.on()))
check("no dryer yet: calibrating says so", Dryer("d").do("calibrate", points=readings(1))["code"] == "cal_no_dryer")
e = Dryer("old"); e.put(before); e.do("backup"); e.do("flash", max=95, calibration="dryer"); g = e.folder(); [os.remove(x) for x in glob.glob(g + "/calibration*")]
check("a dryer last flashed with an older app: its values are found in that build", e.do("calibrate", points=readings(4))["ok"] and e.do("flash", max=90)["ok"] and air(own, e.on(), 4) == [100, 100], (e.r, e.on()))
os.remove(g + "/calibration.json"); open(g + "/flash_log.txt", "a").write("x | step 4 flash mod | RESULT FAILED\n"); check("what's on the dryer isn't known: no guess", e.do("calibrate", points=readings(4))["code"] == "cal_unknown", e.r)

print("--- 2: the window goes away during a write"); e = Dryer("w"); e.do("backup"); e.do("flash", max=90); log = e.folder() + "/flash_log.txt"
slow = pretend.slow_mock(os.path.join(e.base, "slow.py"))
p = subprocess.Popen([PY, "-I", "-B", "-u", *(["-X", "utf8"] if WIN else []), ENGINE, "restore"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=e.env(mock=slow), text=True, encoding="utf-8")
p.stdin.write(json.dumps(W)); p.stdin.close()
for line in p.stdout:
    if json.loads(line).get("ev") == "progress": break
p.stdout.close(); p.stderr.close(); time.sleep(.5); check("still writing", p.poll() is None and e.get() != FACTORY)
check("a second step can't start meanwhile", e.do("flash", max=90)["code"] == "still_running", e.r); p.wait(60)
check("the write finished", e.get() == FACTORY); check("  and its result is in the log", "step 5 restore factory | choice 1 | RESULT OK, verified" in open(log).read().splitlines()[-1], open(log).read()[-300:])
check("the next step runs again", e.do("backup")["ok"], e.r)

print("--- 3: the 5V check"); before = e.get()
check("an edited number counts for every step", all(e.do(j, volts="5.0", max=90)["code"] == "volts_high" for j in ("test", "backup", "flash", "restore")), e.r)
check("no number, no connection", all(e.do(j, volts="", max=90)["code"] == "not_confirmed" for j in ("backup", "flash", "restore")), e.r)
check("only 3.3 will do", all(e.do(j, confirm33=x, max=90)["code"] == "not_confirmed" for j in ("test", "backup", "flash", "restore") for x in (True, "", "5", "yes", None)), e.r); check("  chip untouched", e.get() == before)

print("--- 8: a damaged backup"); e.do("flash", max=90); before = e.get(); f = e.folder() + "/MY_FACTORY_BACKUP.bin"; x = bytearray(open(f, "rb").read()); x[0x9000:0x9010] = bytes(16); open(f, "wb").write(x)
check("restore refuses it", e.do("restore")["code"] == "backup_damaged" and e.r["say"]["title"] == "Your factory backup is damaged", e.r); check("  chip untouched", e.get() == before)
os.rename(f, f.replace("MY_FACTORY_BACKUP", "OLD")); check("the advice works: back up again, then restore", e.do("backup")["ok"] and e.do("restore")["ok"] and e.get() == FACTORY, e.r)

print("--- 6: a step that hangs"); mark = os.path.join(base, "mark"); hang = os.path.join(base, "hang.py")
open(hang, "w").write(f"import os,sys,time\nif 'list' in sys.argv: print('  0   STLink'); sys.exit(0)\nopen({mark!r}, 'w').write(str(os.getpid()))\ntime.sleep(8)\nopen({mark!r}, 'a').write(' finished')\n")
r, _, _ = job(e.env(mock=hang, FAUXPI_SILENCE="2"), "test", **W); check("given up on", r["code"] == "timeout", r); time.sleep(9); check("  and really ended", "finished" not in open(mark).read(), open(mark).read())

print("--- 13: two ST-Links"); two = os.path.join(base, "two.py"); open(two, "w").write("print('  #   Probe/Board   Unique ID   Target\\n---\\n  0   STM32 STLink  A1  n/a\\n  1   STM32 STLink  B2  n/a')\nimport sys\nif 'list' not in sys.argv: input('Enter the number of the debug probe or \\'q\\' to quit> ')\n")
r, _, _ = job(e.env(mock=two), "test", **W); check("said in plain words", r["code"] == "two_probes" and "Unplug the one" in r["say"]["steps"][0], r)
r, _, _ = job(e.env(mock=two), "backup", **W); check("  also when a backup finds out", "two or more ST-Links" in r["say"]["what"], r)

print("--- 14: names stay out of the logs"); logs = [open(x, encoding="utf-8").read() for x in glob.glob(os.path.join(base, "a", "s p", "Home", "Logs", "*.txt"))]
check("no label in any saved log", len(logs) > 10 and not any("Jane Doe" in t or "Second" in t for t in logs) and any("<label>" in t for t in logs), [t for t in logs if "Jane Doe" in t][:1])

print("--- 5: typed J26 commands"); CL = os.path.join(os.path.dirname(ENGINE), "cable_log.py")
fake = os.path.join(base, "bridge.py"); open(fake, "w").write("import sys, time\ntry:\n    for l in sys.stdin: print('SENT', l.strip(), flush=True)\n    time.sleep(5)\nexcept KeyboardInterrupt: print('closed', flush=True)\n")
def typed(*lines): return subprocess.run([PY, "-I", "-B", "-u", CL, fake], input="\n".join(lines) + "\n", capture_output=True, text=True).stdout
no = ["/elemlimit left 134", "/ElemLimit left 134", "/ elemlimit left 134", "/\telemlimit left 134", " /ELEMLIMIT left normal", "/update 100 confirm", "/UPDATE 100 confirm", "/ undoupdate confirm", "/allow all", "/Allow heat always", "/somethingnew 1"]
out = typed(*no); check("none of these reach the dryer", "SENT" not in out and out.count("\n") == len(no) + 1, out)
yes = ["a note", "/help", "/stop left", "/Start left 60 30", "/status", "/panel", "a note about /update"]; out = typed(*yes); check("these do", all("SENT " + y in out for y in yes), out)
out = typed("note\n/elemlimit left 134"); check("a second line gets the same check", "SENT note" in out and "SENT /elem" not in out, out)
sys.path.insert(0, os.path.dirname(CL)); import cable_log; src = open(os.path.join(RES, "kit", "J26 USB logger", "laptop", "fauxpi_bridge.py"), encoding="utf-8").read()
ops = set(re.findall(r"'(\w+)': '\w'", re.search(r"USB_OPS = \{(.*?)\}", src, re.S).group(1))); check("the kit has no command this list doesn't know", ops - set(cable_log.ALLOWED) == {"elemlimit"}, ops)
if not WIN:                                 # the Mac app stops the log the way Ctrl+C does
    p = subprocess.Popen([PY, "-I", "-B", "-u", CL, fake], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True); p.stdin.write("hello\n"); p.stdin.flush(); p.stdout.readline(); p.send_signal(signal.SIGINT); check("Stop closes the log properly", "closed" in p.communicate(timeout=10)[0])

if WIN and "--keep" not in sys.argv: time.sleep(1)
shutil.rmtree(base, ignore_errors=True); print(n - bad, "of", n, "passed"); sys.exit(bool(bad))
