"""The engine must call the kit's tools exactly as the author's fauxpi.sh does."""
import importlib.util, io, json, os, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
base = tempfile.mkdtemp(prefix="fporder-", dir="/private/tmp")
KITSH = os.path.join(base, "kit"); shutil.copytree(RELEASE, KITSH)
LOG = os.path.join(base, "calls.txt")
UID = (128).to_bytes(2, "little") + b"\x40\0" + b"\0" * 4 + bytes(range(0x30, 0x3C))
BID = "B-" + UID[8:].hex().upper()
SHIM = os.path.join(base, "shim.py")
open(SHIM + ".body", "w").write(f'''
import os, re, subprocess, sys
a = [x for x in sys.argv[1:] if x not in ("-I", "-u", "-B")]
if a[0] == "-c": sys.exit(0)
tool = os.path.basename(a[0]); args = a[1:]
def norm(x):
    x = re.sub(r"backup_\\d+-\\d+\\.bin", "backup_T.bin", x)
    return os.path.basename(x) if "/" in x else x
if not (tool == "setmax.py" and args[0].startswith("--")):
    open({LOG!r}, "a").write(tool + " " + " ".join(map(norm, args)) + "\\n")
real = lambda: sys.exit(subprocess.run([{PY!r}, "-I"] + a).returncode)
if tool == "board.py" or (tool == "setmax.py" and args[0].startswith("--")): real()
if tool == "pyocd_run.py": print("0 STM32 STLink")
if tool == "fauxpi.py" and args[0] in ("uid", "check"): open(args[1], "wb").write({UID!r})
if tool == "fauxpi.py" and args[0] == "read":
    open(args[1], "wb").write(b"x"); open(args[3], "wb").write({UID!r})
if tool == "check_backup.py":
    open(os.path.join(args[1], "backup_status.txt"), "w").write("STOCK_MATCH\\n")
    for n in ("MY_FACTORY_BACKUP.bin", "MY_MOD_90C.bin"): open(os.path.join(args[1], n), "wb").write(b"m")
if tool == "make_oscal.py": open(args[1], "wb").write(b"o")
''')
open(SHIM, "w").write(f'#!/bin/bash\nexec "{PY}" -I -B "{SHIM}.body" "$@"\n')
os.chmod(SHIM, 0o755)
os.makedirs(os.path.join(KITSH, ".venv-linux/bin")); shutil.copy(SHIM, os.path.join(KITSH, ".venv-linux/bin/python"))
def calls():
    t = open(LOG).read().split("\n")[:-1] if os.path.exists(LOG) else []
    if os.path.exists(LOG): os.remove(LOG)
    return t
def sh(step, stdin=""):
    r = subprocess.run(["/bin/bash", os.path.join(KITSH, "fauxpi.sh"), step], input=stdin, text=True, capture_output=True,
                       env=dict(os.environ, FAUXPI_J26_PORT="/dev/x"))
    return calls(), r
e = env(base); os.environ.update(e)
spec = importlib.util.spec_from_file_location("engine", ENGINE); eng = importlib.util.module_from_spec(spec); spec.loader.exec_module(eng)
def en(name, **p):
    eng.sys.executable = SHIM; eng.sys.argv = ["engine", name]
    eng.sys.stdin = io.StringIO(json.dumps(p)); out, eng.sys.stdout = eng.sys.stdout, io.StringIO()
    try: eng.main(); txt = eng.sys.stdout.getvalue()
    finally: eng.sys.stdout = out
    return calls(), json.loads(txt.splitlines()[-1])
ok = {"confirm33": "3.3", "volts": "3.3", "confirm_write": True}
CASES = [("test", "", dict(ok, volts="3.29"), "test"), ("backup", "\n", ok, "backup"),
         ("flash", "1\n1\n3\n", dict(ok, max=90), "flash"), ("flash", "2\n1\n3\n", dict(ok, max=95), "flash"),
         ("flash", "3\n1\n3\n", dict(ok, max=100), "flash"), ("restore", "1\n1\n", ok, "restore"),
         ("update", "3\n", dict(ok, max=100, port="/dev/x"), "j26update"), ("update", "1\n", dict(ok, max=90, port="/dev/x"), "j26update"),
         ("undo", "", dict(ok, port="/dev/x"), "j26undo"), ("report", "", {}, "report")]
bad = 0
for step, stdin, p, name in CASES:
    a, r = sh(step, stdin); b, res = en(name, **p)
    # the app passes the port the person picked; the script lets the tool pick it
    b = [x.replace(" --port x", "") for x in b]
    fix = lambda L: [x.replace("make_report.py kit ", "make_report.py ROOT ").replace("make_report.py Home ", "make_report.py ROOT ").replace("board.py last backups", "board.py last Backups").replace(" backups board.sh", " Backups board.sh").replace(" board_id.bin backups", " board_id.bin Backups") for x in L]
    a, b = fix(a), fix(b); same = a == b and len(a) > 0
    print(("PASS" if same else "FAIL"), step, p.get("max", ""), len(a), "calls;", res["code"])
    if not same:
        bad += 1; print("  sh :", *a, sep="\n    "); print("  app:", *b, sep="\n    "); print(r.stdout[-600:], r.stderr[-300:])
shutil.rmtree(base); sys.exit(bad)
