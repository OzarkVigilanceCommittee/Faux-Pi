# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""tools/chip_pack.py with simulated websites and a simulated chip pack (no internet).

Needs a Python with pyOCD, such as the one step 1 makes:  .venv-linux/bin/python dev/ci/test_chip_pack.py
"""
import hashlib
import http.server
import io
import json
import os
import sys
import tempfile
import threading
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools"))
import chip_pack
import cmsis_pack_manager

PDSC = """<?xml version="1.0" encoding="UTF-8"?>
<package schemaVersion="1.3" xmlns:xs="http://www.w3.org/2001/XMLSchema-instance">
  <vendor>GigaDevice</vendor><url>http://127.0.0.1/</url><name>GD32F30x_DFP</name>
  <description>Simulated pack for tests</description>
  <releases><release version="2.2.1" date="2020-01-01">Simulated</release></releases>
  <devices><family Dfamily="GD32F30x Series" Dvendor="GigaDevice:123">
    <processor Dcore="Cortex-M4" DcoreVersion="r0p1" Dfpu="1" Dmpu="1" Dendian="Little-endian" Dclock="120000000"/>
    <subFamily DsubFamily="GD32F303"><device Dname="GD32F303CB">
      <memory id="IROM1" start="0x08000000" size="0x20000" startup="1" default="1"/>
      <memory id="IRAM1" start="0x20000000" size="0x8000" init="0" default="1"/>
      <algorithm name="Flash/GD32F30x_HD.FLM" start="0x08000000" size="0x20000" default="1"/>
    </device></subFamily>
  </family></devices>
</package>
"""


def simulated_pack():
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("GigaDevice.GD32F30x_DFP.pdsc", PDSC)
        z.writestr("Flash/GD32F30x_HD.FLM", b"simulated")
    return data.getvalue()


GOOD = simulated_pack()
OTHER = {"OTHER": {"name": "OTHER", "memories": {}, "algorithms": [], "processors": [], "vendor": None,
                   "family": "x", "sub_family": None,
                   "from_pack": {"vendor": "a", "pack": "b", "version": "1", "url": "u"}}}


class Site(http.server.BaseHTTPRequestHandler):
    answers = []        # what the next requests get: "ok", "503", "cut", "wrong"

    def do_GET(self):
        kind = Site.answers.pop(0)
        if kind == "503":
            return self.send_error(503)
        body = GOOD if kind != "wrong" else GOOD + b"x"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body[:len(body) // 2] if kind == "cut" else body)

    def log_message(self, *args):
        pass


def case(name, runs, on_disk=None):
    """runs = (what the site answers, exit code wanted) for each run of chip_pack.py, in one folder."""
    why = []
    with tempfile.TemporaryDirectory() as d:
        folder = os.path.join(d, "GigaDevice", "GD32F30x_DFP")
        index = os.path.join(d, "index.json")
        with open(index, "w", encoding="utf-8") as f:
            json.dump(OTHER, f)
        if on_disk is not None:
            os.makedirs(folder)
            with open(os.path.join(folder, "2.2.1.pack"), "wb") as f:
                f.write(on_disk)
        cmsis_pack_manager.Cache = lambda silent, no_timeouts: CACHE(silent, no_timeouts, json_path=d, data_path=d)
        for answer, want in runs:
            Site.answers = [answer] if answer else []
            rc = chip_pack.main()
            with open(index, encoding="utf-8") as f:
                names = json.load(f)
            files = os.listdir(folder)
            if rc != want:
                why.append(f"exit code {rc}, expected {want}")
            if ("GD32F303CB" in names) != (want == 0):
                why.append("chip in the list: %s" % ("GD32F303CB" in names))
            if "OTHER" not in names:
                why.append("the rest of the list is gone")
            if files != (["2.2.1.pack"] if want == 0 or on_disk is not None else []):
                why.append(f"files: {files}")
            if Site.answers:
                why.append("the site wasn't asked")
    print(f"{'FAIL' if why else 'PASS'}  {name}" + ("" if not why else "  -> " + "; ".join(why)))
    return not why


CACHE = cmsis_pack_manager.Cache
os.environ["no_proxy"] = os.environ["NO_PROXY"] = "127.0.0.1"
site = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
threading.Thread(target=site.serve_forever, daemon=True).start()
chip_pack.URL = f"http://127.0.0.1:{site.server_port}/chip.pack"
chip_pack.SHA256 = hashlib.sha256(GOOD).hexdigest()
results = [
    case("pack already on this computer: used, no website needed", [(None, 0)], GOOD),
    case("no pack on this computer: downloaded from the chip maker", [("ok", 0)]),
    case("website fails, then works", [("503", 1), ("ok", 0)]),
    case("download cut off: nothing kept, next try works", [("cut", 1), ("ok", 0)]),
    case("wrong file: refused, nothing kept", [("wrong", 1)]),
    case("damaged pack on this computer: replaced", [("ok", 0)], GOOD[:200]),
    case("damaged pack and no website: fails", [("503", 1)], GOOD[:200]),
]
print("%d passed, %d failed" % (sum(results), len(results) - sum(results)))
sys.exit(0 if all(results) else 1)
