"""A second way to reach the chip, for ST-Links pyOCD can't work with.

Seen 2026-11-15 on a V2 clone with old firmware (V2J27): pyOCD found the ST-Link but never
reached the chip ("DP fault", "No cores were discovered", then "Get IDCODE error"), while
OpenOCD connected on its first try, read, wrote and verified the same dryer.

The kit's tools/pyocd_run.py runs this file in place of pyOCD when FAUXPI_MOCK_PYOCD points to
it (the kit's own hook for its simulator), so the kit's tools stay unchanged and still do all
their own checks: size of every read, and read-back of every byte written.
engine.py turns it on only after pyOCD failed to CONNECT, never partway through a write.
It answers only the commands the kit uses and refuses anything else.
"""
import os
import re
import shlex
import subprocess
import sys

FLASH, SIZE = 0x08000000, 128 * 1024
UID = (0x1FFFF7E0, 20)
OCD = os.environ.get("FAUXPI_OPENOCD", "")
CFG = os.environ.get("FAUXPI_OPENOCD_SCRIPTS", "")


def brace(path):
    if os.name == "nt":
        path = path.replace("\\", "/")
    if re.search(r"[{}\\\n]", path):
        raise ValueError("path not usable here")
    return "{" + path + "}"


def translate(cmds):
    """pyOCD commands -> OpenOCD commands. ValueError on anything the kit doesn't send."""
    out, writes = ["init", "halt"], False
    for c in cmds:
        w = shlex.split(c)
        if w == ["status"]:
            pass                                    # init + halt already prove the chip answers
        elif w == ["reset"]:
            out.append("reset run")
        elif w == ["reset", "halt"]:
            out.append("reset halt")
        elif w[0] == "savemem" and len(w) == 4:
            addr, size = int(w[1], 0), int(w[2], 0)
            if (addr, size) not in ((FLASH, SIZE), UID):
                raise ValueError(c)
            out.append(f"dump_image {brace(w[3])} {addr:#x} {size}")
        elif w[0] == "load" and len(w) == 3 and int(w[2], 0) == FLASH and os.path.getsize(w[1]) == SIZE:
            out.append(f"flash write_image erase {brace(w[1])} {FLASH:#x} bin")
            writes = True
        else:
            raise ValueError(c)
    return out + ["shutdown"], writes


def interface():
    """The mode that worked on the V2J27 clone is hla_swd. In OpenOCD 0.12.0 that is stlink.cfg;
    newer builds, the bundled one included, moved it to stlink-hla.cfg and refuse it in stlink.cfg."""
    hla = "interface/stlink-hla.cfg"
    return hla if CFG and os.path.exists(os.path.join(CFG, hla)) else "interface/stlink.cfg"


def main(argv):
    if argv[:1] == ["--version"]:
        print("OpenOCD link")
        return 0
    if argv[:1] != ["cmd"]:
        print(f"OpenOCD link: unsupported {argv!r}")
        return 2
    khz = next((int(argv[i + 1].rstrip("kK")) for i, a in enumerate(argv[:-1]) if a == "-f"), 480)
    try:
        cmds, writes = translate([argv[i + 1] for i, a in enumerate(argv[:-1]) if a == "-c"])
    except ValueError as e:
        print(f"OpenOCD link: refused {e}")
        return 2
    args = [OCD] + (["-s", CFG] if CFG else []) + [
        "-c", "gdb_port disabled; tcl_port disabled; telnet_port disabled",
        "-f", interface(), "-c", "transport select hla_swd", "-f", "target/stm32f3x.cfg",
        "-c", f"adapter speed {khz}"]
    for c in cmds:
        args += ["-c", c]
    print(f"Using OpenOCD{' (writing takes about 10 seconds)' if writes else ''}", flush=True)
    r = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    out = r.stdout.decode("utf-8", "replace")
    print(out, flush=True)
    if re.search(r"Error: (open failed|no device found|unable to open ftdi)|LIBUSB_ERROR_(NO_DEVICE|NOT_FOUND)", out) \
            and "Target voltage" not in out:
        print("No connected debug probes")          # the words the kit looks for
        return 3
    return r.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
