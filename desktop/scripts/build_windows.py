"""Builds "build/win/Faux Pi" on Windows with Python 3.12. Needs build/ from scripts/build-kit.sh first.
  python scripts/build_windows.py [--simulator]     --simulator: a TEST copy in build/win-sim that obeys FAUXPI_* settings. Never ship it."""
import hashlib, os, shutil, subprocess, sys, tarfile, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT)
SIM = "--simulator" in sys.argv; OUT = os.path.join("build", "win-sim" if SIM else "win", "Faux Pi"); RES = os.path.join(OUT, "Resources")
PY = ("cpython-3.12.16+20261215-x86_64-pc-windows-msvc-install_only_stripped.tar.gz", "51ce1061f62891598a63d3adefd55d4e6381ac82f2d2dbc7fe352511789831da",
      "https://github.com/astral-sh/python-build-standalone/releases/download/20261215/")

def get(name, digest, base):
    path = os.path.join("vendor", "dl", name); os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path): urllib.request.urlretrieve(base + name.replace("+", "%2B"), path)
    if hashlib.sha256(open(path, "rb").read()).hexdigest() != digest: sys.exit(f"{name}: wrong checksum")
    print("ok", name); return path
def rm(*parts):
    p = os.path.join(*parts); shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.path.exists(p) and os.remove(p)
def run(*a, **k): print(">", *a, flush=True); subprocess.run(a, check=True, **k)

def runtime():
    dst = os.path.join("build", "win-runtime"); rm(dst); os.makedirs("build", exist_ok=True)
    with tarfile.open(get(*PY)) as t: t.extractall("build/win-python", filter="data")
    shutil.move("build/win-python/python", dst); rm("build/win-python"); lib = os.path.join(dst, "Lib"); site = os.path.join(lib, "site-packages"); rm(site)
    run(sys.executable, "-m", "pip", "install", "-q", "--no-deps", "--only-binary=:all:", "--no-compile", "--no-warn-script-location", "--target", site, "--require-hashes", "-r", "scripts/requirements.txt")
    for d in ("include", "libs", "tcl", "Scripts", "share"): rm(dst, d)
    for d in ("test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3", "pydoc_data", "turtle.py"): rm(lib, d)
    for f in os.listdir(os.path.join(dst, "DLLs")):
        if f.lower().startswith(("tcl", "tk", "_tkinter", "_test")): rm(dst, "DLLs", f)
    rm(site, "bin"); rm(site, "pyocd", "debug", "svd", "svd_data.zip")       # chip descriptions for pyOCD's own chips only
    for d, dirs, _ in os.walk(site):
        for x in list(dirs):
            if x in ("tests", "test"): rm(d, x); dirs.remove(x)
    with open(os.path.join(site, "sitecustomize.py"), "w") as f:              # also reaches pyOCD, which the kit's tools start themselves
        f.write("import sys\nsys.dont_write_bytecode = True\nfor _s in (sys.stdout, sys.stderr):\n    if _s is not None:\n        _s.reconfigure(encoding='utf-8', errors='backslashreplace')\n")
    return dst

def main():
    run(sys.executable, "scripts/check_kit.py")             # build/ may come from another computer
    rm(OUT); os.makedirs("build", exist_ok=True)
    # the window, with .NET and the Windows App SDK inside, so nothing else has to be installed
    run("dotnet", "publish", "FauxPi.csproj", "-c", "Release", "-o", os.path.abspath(OUT), "-v", "minimal", "-nologo", f"-p:Version={open('VERSION').read().strip()}", "-p:Platform=x64", f"-p:Simulator={int(SIM)}", f"-p:IntermediateOutputPath={os.path.abspath('build/win-obj' + ('-sim' if SIM else ''))}\\", cwd="windows")      # global.json there names the exact .NET
    for d in os.listdir(OUT):                                                   # the framework's own words in other languages; the app is in English
        if os.path.isdir(os.path.join(OUT, d)) and d != "en-us" and os.listdir(os.path.join(OUT, d)) and all(f.endswith(".mui") for f in os.listdir(os.path.join(OUT, d))): rm(OUT, d)
    window = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(OUT) for f in fs); print(f"window and frameworks: {window / 1e6:.0f} MB"); os.makedirs(RES)
    rt = "build/win-runtime" if SIM and os.path.isdir("build/win-runtime") else runtime()
    shutil.copytree(rt, os.path.join(RES, "runtime"))
    for d in ("kit", "docs", "photos", "pack"): shutil.copytree(os.path.join("build", d), os.path.join(RES, d))
    for d in ("SCHOOL LAB EDITION", "START HERE.pdf", "J26 TOOLS ON MAC AND LINUX.pdf"): rm(RES, "docs", d)
    rm(RES, "photos", "photos")
    shutil.copytree("web", os.path.join(RES, "web"))
    shutil.copytree("engine", os.path.join(RES, "engine"), ignore=shutil.ignore_patterns("__pycache__"))
    for f in ("kit-manifest.json", "kit-version.txt"): shutil.copy(os.path.join("build", f), RES)
    # the kit's own copy of Zadig, unmodified, with its licenses and source. The app only starts the exact file it was built with.
    if hashlib.sha256(open("build/release/FauxPi-Beta/third_party/zadig/zadig-2.9.exe", "rb").read()).hexdigest() not in open("windows/Engine.cs", encoding="utf-8").read(): sys.exit("Zadig changed: update its checksum in windows/Engine.cs")
    shutil.copytree("build/release/FauxPi-Beta/third_party/zadig", os.path.join(RES, "zadig"))
    lic = os.path.join(RES, "licenses"); os.makedirs(lic); kit = "build/docs/"
    for a, b in (("LICENSE.txt", "Faux Pi - code (MIT).txt"), ("LICENSE-DOCS.txt", "Faux Pi - documents (CC BY 4.0).txt"), ("NOTICE.txt", "Faux Pi - notice.txt"), ("THIRD-PARTY NOTICES.txt", "THIRD-PARTY NOTICES.txt")): shutil.copy(kit + a, os.path.join(lic, b))
    shutil.copy("web/vendor/LICENSE-three.txt", os.path.join(lic, "three.js (MIT).txt"))
    with open(os.path.join(lic, "Zadig (GPL) - source.txt"), "w") as f:
        f.write("Zadig 2.9 by Pete Batard / Akeo Consulting: a separate program under the GNU GPL, version 3, included unmodified.\nLicense and source: Resources\\zadig\n")
    # compiled once, never checked by date: nothing is written into the program folder at run time
    subprocess.run([os.path.join(RES, "runtime", "python.exe"), "-I", "-m", "compileall", "-q", "-f", "--invalidation-mode", "unchecked-hash", "-s", os.path.abspath(RES), os.path.join(RES, "runtime", "Lib"), os.path.join(RES, "engine")], stdout=subprocess.DEVNULL)
    size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(OUT) for f in fs)
    need = [f for d, _, fs in os.walk(RES) for f in fs if f.lower().endswith((".pyd", ".dll", ".exe")) and b"MSVCP140" in open(os.path.join(d, f), "rb").read().upper()]
    print(f"Built {OUT}: {size / 1e6:.0f} MB. Files that need Microsoft's C++ runtime (msvcp140): {need}")
main()
