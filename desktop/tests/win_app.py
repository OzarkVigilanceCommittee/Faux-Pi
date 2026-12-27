"""Starts the real Windows app and uses it the way a person does, through Windows' own accessibility interface.
  python tests/win_app.py <Faux Pi.exe> <pictures folder> <ok|nochip|noprobe> [--released]"""
import atexit, ctypes, glob, os, re, subprocess, sys, tempfile, time
import uiautomation as ua
from PIL import ImageGrab
exe, out, scenario = sys.argv[1:4]; released = "--released" in sys.argv; root = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.makedirs(out, exist_ok=True)
base = tempfile.mkdtemp(prefix="fp app "); os.makedirs(os.path.join(base, "Support")); bad = 0; ua.SetGlobalSearchTimeout(3)

def screen_size(w, h):                      # the build machines start at 1024 x 768
    class M(ctypes.Structure): _fields_ = [("a", ctypes.c_wchar * 32), ("v", ctypes.c_ushort * 2), ("size", ctypes.c_ushort), ("extra", ctypes.c_ushort), ("fields", ctypes.c_ulong), ("b", ctypes.c_byte * 26), ("form", ctypes.c_wchar * 32), ("log", ctypes.c_ushort), ("bpp", ctypes.c_ulong), ("w", ctypes.c_ulong), ("h", ctypes.c_ulong), ("c", ctypes.c_ulong * 10)]
    m = M(); m.size = ctypes.sizeof(M); m.fields = 0x180000; m.w, m.h = w, h; return ctypes.windll.user32.ChangeDisplaySettingsW(ctypes.byref(m), 0)
def check(t, ok, more=""):
    global bad; bad += not ok; print("PASS" if ok else "FAIL", t, "" if ok else str(more)[:1500], flush=True)
def until(f, t=60):
    end = time.time() + t
    while time.time() < end:
        try:
            r = f()
            if r: return r
        except Exception as e: last = e      # a control can vanish while it is being read; the next look decides
        time.sleep(.3)
    return None
def by(i): c = win.Control(AutomationId=i, searchDepth=40); return c if c.Exists(0, 0) else None
def need(i, t=20):
    c = until(lambda: by(i), t)
    if not c: shot("missing"); check(f"control '{i}' is there", False, words()); finish()
    return c
def words(c=None):
    t = []
    def go(x, d):
        if d > 45: return
        t.append(x.Name or "")
        for k in x.GetChildren(): go(k, d + 1)
    go(c or win, 0); return "\n".join(dict.fromkeys(t))
def tree():                                 # what Windows' accessibility really offers, for when the guide can't be read
    for c, d in ua.WalkControl(win, True, 14): print("  " * d, c.ControlTypeName, repr((c.Name or "")[:50]), c.ClassName, c.AutomationId, c.IsOffscreen)
def shot(n):
    if n == "1 start": ImageGrab.grab().save(os.path.join(out, f"{scenario} whole screen.png"))
    try: win.SetActive(waitTime=.2)
    except Exception as e: print("not in front:", e)
    r = win.BoundingRectangle; ImageGrab.grab((r.left, r.top, r.right, r.bottom), all_screens=True).save(os.path.join(out, f"{scenario} {n}.png"))
def press(i): need(i).GetPattern(ua.PatternId.InvokePattern).Invoke()
def answer(name): b = until(lambda: (lambda x: x if x.Exists(0, 0) else None)(win.ButtonControl(Name=name)), 15); check(f"question offers '{name}'", bool(b), words()); b and b.GetPattern(ua.PatternId.InvokePattern).Invoke(); time.sleep(.6)
def expand(i, on=True):
    p = need(i).GetPattern(ua.PatternId.ExpandCollapsePattern); (p.Expand if on else p.Collapse)(); time.sleep(.5)
def is_open(i): return need(i).GetPattern(ua.PatternId.ExpandCollapsePattern).ExpandCollapseState == ua.ExpandCollapseState.Expanded
def page(n): need("nav " + n).GetPattern(ua.PatternId.SelectionItemPattern).Select(); time.sleep(1.2)
def fill(i, t): need(i).GetPattern(ua.PatternId.ValuePattern).SetValue(t); time.sleep(.3)
def finish():
    for f in glob.glob(os.path.join(base, "Support", "app-errors.txt")): check("no errors inside the app", False, open(f, encoding="utf-8").read())
    if app.poll() is None: app.kill()
    print(f"{bad} problems" if bad else "all good"); sys.exit(bool(bad))

print("screen", screen_size(1920, 1080))
# the build machines have no graphics card, and WebView2 no longer draws 3D in software unless asked
app = subprocess.Popen([os.path.abspath(exe)], env=dict(os.environ, **({} if "--no3d" in sys.argv else {"WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": "--enable-unsafe-swiftshader"}), FAUXPI_SUPPORT=os.path.join(base, "Support"), FAUXPI_HOME=os.path.join(base, "Home"), FAUXPI_OPENOCD="C:\\nonexistent", FAUXPI_MOCK_PYOCD=os.path.join(root, "build", "release", "FauxPi-Beta", "dev", "ci", "mock_pyocd.py"), FAUXPI_MOCK_SCENARIO=scenario, FAUXPI_MOCK_MEM=os.path.join(base, "chip.bin")))
atexit.register(lambda: app.poll() is None and app.kill())      # one copy at a time: a leftover would block the next run
win = ua.WindowControl(searchDepth=1, Compare=lambda c, d: c.ProcessId == app.pid)
if not until(lambda: win.Exists(0, 0), 60):
    print("exit code", app.poll()); ImageGrab.grab().save(os.path.join(out, f"{scenario} failed.png")); check("the window opens", False); finish()
check("the kit answers", bool(until(lambda: "Kit V8.15" in words(), 60)), words()); shot("1 start")
if scenario == "ok" and not released:
    fill("volts", "4.7"); press("check volts"); check("4.7 V is refused", bool(until(lambda: "Don't connect this ST-Link" in words(), 20)), words()); shot("2 too high")
fill("volts", "3.29"); press("check volts"); check("3.29 V is accepted", bool(until(lambda: "Step 1: Measure the ST-Link, done" in words(), 20)), words())
expand("step test"); press("do test"); time.sleep(.8); shot("3 question"); answer("Not yet"); check("Not yet starts nothing", by("result") is None)
press("do test"); answer("It's all correct. Connect")
if scenario == "ok" and not released:
    check("connected, and the next step opens", bool(until(lambda: is_open("step backup"), 60)), words()); fill("label", "Shop dryer"); press("do backup"); answer("It's all correct. Connect")
    r = until(lambda: by("result"), 90); check("made-up firmware is refused", bool(r) and "isn't supported yet" in words(r), words()); check("the backup is on disk", bool(glob.glob(os.path.join(base, "Home", "Backups", "B-*")))); time.sleep(.5); shot("4 refused")
    press("show log"); time.sleep(.5); check("the log opens", len(need("log").GetPattern(ua.PatternId.ValuePattern).Value) > 200); shot("5 log")
    expand("step flash"); check("no flashing without a good backup", not need("do flash").IsEnabled); shot("6 flash")
    page("3D guide"); t0 = time.time(); there = until(lambda: "Step 1 of 16" in words(), 90); t = words(); print(f"guide readable after {time.time() - t0:.0f} s"); time.sleep(2); shot("8 guide")
    if not there: tree()
    check("the guide is there", bool(there) and "Next" in t, t); check("3D is drawn", bool(there) and "show the 3D picture" not in t); check("the guide says PC, not Mac", not re.search(r"\bMac\b", t))
    for i in range(2, 17):
        if not there: break
        b = until(lambda: (lambda x: x if x.Exists(0, 0) else None)(win.ButtonControl(Name="Next")), 20); b and b.GetPattern(ua.PatternId.InvokePattern).Invoke()
        if not until(lambda: f"Step {i} of 16" in words(), 30): check(f"the guide shows step {i}", False, words()); break
    t = words(); check("the guide reaches its last step, 3.3V only", "Plug the ST-Link into the PC last" in t and "Separate 5V" not in t, t); shot("9 guide last step"); b = win.ButtonControl(Name="Done"); ok = b.Exists(0, 0)
    if ok: b.GetPattern(ua.PatternId.InvokePattern).Invoke()
    check("Done goes back to Flash", ok and bool(until(lambda: by("step test"), 20)))
    for n in ("My dryers", "Calibrate", "J26 cable", "Filament", "Help"): page(n); t = words(); check(n + ": no Mac wording", not re.search(r"\bMac\b|macOS", t), re.findall(r".*\bMac.*", t)); shot(n)
    fill("find", "zadig") if by("find").GetPattern(ua.PatternId.ValuePattern) else by("find").EditControl().GetPattern(ua.PatternId.ValuePattern).SetValue("zadig"); time.sleep(.8); shot("search"); page("My dryers"); check("the dryer is listed", "Shop dryer" in words())
    page("Calibrate"); [fill(f"probe {i}", v) for i, v in enumerate(("41", "56.5", "72", "87"))]; press("Save calibration"); check("one chamber alone is refused", bool(until(lambda: "right chamber: need at least 3 points" in words(), 40)), words())
    [fill(f"probe {i + 4}", v) for i, v in enumerate(("40.5", "56", "71", "86.5"))]; press("Save calibration"); check("calibration saves", bool(until(lambda: "Your own values are in use" in words() and "Right: 4 readings" in words(), 40)), words()); shot("calibrated")
else:
    r = until(lambda: by("result"), 90); t = words(r) if r else words(); want = "PC can't see the ST-Link" if released or scenario == "noprobe" else "isn't answering"
    check("released app ignores the simulator" if released else "plain words", bool(r) and want in t, t); check("says PC, not Mac", not re.search(r"\bMac\b", t), t); time.sleep(.5); shot("result")
    if scenario == "noprobe": press("Set up the USB driver"); time.sleep(.8); shot("driver"); check("driver steps", "STM32 STLink" in words()); answer("Not now")
win.GetPattern(ua.PatternId.WindowPattern).Close(); check("closes when asked", until(lambda: app.poll() is not None, 20) is not None); finish()
