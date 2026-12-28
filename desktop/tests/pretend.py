"""A copy of the app's Resources whose kit accepts a made-up factory image, so the whole flash can be tested.

The image is blank flash with only the factory bytes that the kit's builders look for. It is NOT firmware and can't run.
Only the three checksums in check_backup.py (and the app's list of kit files) differ from the real copy. All the tools' other
checks stay on. The real copy refuses this image: test_steps.py checks that."""
import hashlib, json, os, re, shutil, subprocess
from common import *

MAKE = r'''
import struct, sys
sys.path.insert(0, sys.argv[1])
import check_backup as cb, percal, oscal, j26cmd, safetystops, steadyheat, j26updater
img = bytearray(b"\xff" * cb.SIZE)
def put(o, b):
    if img[o:o + len(b)] == b"\xff" * len(b): img[o:o + len(b)] = b
put(0, (0x20001000).to_bytes(4, "little")); put(j26updater.VECTOR, j26updater.FACTORY_START.to_bytes(4, "little"))
for o, v in cb.PATCHES.items(): img[o] = v[0]
put(percal.BL_OFF, percal.FACTORY_924); put(0x0A94, struct.pack("<f", 50.0))
for sites in (oscal.HOOKS, j26cmd.EXT_SITES, safetystops.SITES, steadyheat.SITES):
    for o, (old, new) in sites.items(): put(o, bytes(old))
rec = bytes([0, 1, 0, 60, 0, 0, 0, 0, 60, 0, 0, 0]); put(cb.SETTINGS_REC, rec + struct.pack("<I", cb.settings_crc(rec)))
kit = bytearray(img)
for o, v in cb.PATCHES.items(): kit[o] = v[1]
open(sys.argv[2], "wb").write(img); print(cb.sha(bytes(img)), cb.code_sha(bytes(img)), cb.code_sha(bytes(kit)))
'''

def resources(base):
    """-> (folder to use as FAUXPI_RESOURCES, the factory image)"""
    res = os.path.join(base, "res"); os.makedirs(res)
    for n in ("kit", "pack", "runtime", "docs", "photos", "web", "engine", "zadig"):
        src = os.path.join(RES, n)
        if n == "kit": shutil.copytree(src, os.path.join(res, n))
        elif n == "pack": shutil.copytree(src, os.path.join(res, n))
    shutil.copy(os.path.join(RES, "kit-version.txt"), res)
    img = os.path.join(base, "factory.img"); tools = os.path.join(res, "kit", "tools")
    r = subprocess.run([PY, "-I", "-B", "-c", MAKE, tools, img], capture_output=True, text=True); assert r.returncode == 0, r.stderr
    f = os.path.join(tools, "check_backup.py"); t = open(f, encoding="utf-8", newline="").read()
    for name, h in zip(("STOCK_SHA", "FACTORY_CODE_SHA", "KIT_CODE_SHA"), r.stdout.split()):
        t, n = re.subn(rf'(?m)^{name} = "\w+"', f'{name} = "{h}"', t); assert n == 1, name
    open(f, "w", encoding="utf-8", newline="").write(t)
    m = json.load(open(os.path.join(RES, "kit-manifest.json"), encoding="utf-8"))
    m["tools/check_backup.py"] = hashlib.sha256(open(f, "rb").read()).hexdigest()
    json.dump(m, open(os.path.join(res, "kit-manifest.json"), "w"))
    return res, open(img, "rb").read()

def slow_mock(path, uid=0x30):
    """The author's pretend chip, but a write takes three seconds, so something can go wrong in the middle of it."""
    t = open(os.path.join(RELEASE, "dev", "ci", "mock_pyocd.py"), encoding="utf-8").read().replace("range(0x30, 0x3C)", f"range({uid}, {uid} + 12)")
    a = '                data = open(parts[1], "rb").read()\n'; assert a in t
    open(path, "w", encoding="utf-8").write(t.replace(a, a + '                import time\n                for i in range(12): print(f"{i * 8}%", flush=True); time.sleep(.25)\n'))
    return path
