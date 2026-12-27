import json, os, subprocess, sys, tempfile
WIN = os.name == "nt"; TEMP = None if WIN else "/private/tmp"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.join(ROOT, "build")
RELEASE = os.path.join(B, "release", "FauxPi-Beta")
PY = os.path.join(B, "runtime", os.environ.get("ARCH", "" if WIN else os.uname().machine), "bin", "python3.12")
RES = os.environ.get("APP_RES") or B
if os.environ.get("APP_RES"):
    PY = os.path.join(RES, "runtime", os.environ.get("ARCH", "" if WIN else os.uname().machine), "bin", "python3.12")
if WIN:
    PY = os.path.join(RES, "runtime", "python.exe")
ENGINE = os.path.join(RES, "engine", "engine.py") if os.environ.get("APP_RES") else os.path.join(ROOT, "engine", "engine.py")

def env(base, **kw):
    e = {k: v for k, v in os.environ.items() if not k.startswith("FAUXPI")}
    for d in ("s p/Support", "s p/Home", "tmp"):
        os.makedirs(os.path.join(base, d), exist_ok=True)
    e.update(FAUXPI_RESOURCES=RES, FAUXPI_SUPPORT=os.path.join(base, "s p/Support"),
             FAUXPI_HOME=os.path.join(base, "s p/Home"), TMPDIR=os.path.join(base, "tmp"), HOME=base, **(dict(USERPROFILE=base, TEMP=os.path.join(base, "tmp"), TMP=os.path.join(base, "tmp")) if WIN else {}),
             **{"FAUXPI_OPENOCD": "/nonexistent", **kw})   # the simulator must never start the real OpenOCD
    return e

def job(e, name, **params):
    r = subprocess.run([PY, "-I", "-B", "-u", *(["-X", "utf8"] if WIN else []), ENGINE, name], input=json.dumps(params), env=e, capture_output=True, text=True, encoding="utf-8")
    evs = [json.loads(x) for x in r.stdout.splitlines()]
    assert evs and evs[-1]["ev"] == "result", (r.stdout, r.stderr)
    return evs[-1], [x.get("text", "") for x in evs if x["ev"] == "log"], evs
