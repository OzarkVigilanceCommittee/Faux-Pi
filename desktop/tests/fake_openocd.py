"""Stands in for the openocd program: same flash file as the kit's simulator."""
import os, re, sys
mem = os.environ["FAUXPI_MOCK_MEM"]; mode = os.environ.get("FAKE_OCD", "ok")
cmds = [sys.argv[i + 1] for i, a in enumerate(sys.argv[:-1]) if a == "-c"]
if mode == "noprobe":
    print("Error: open failed"); sys.exit(1)
if mode == "nochip":
    print("Info : Target voltage: 1.62\nError: init mode failed (unable to connect to the target)"); sys.exit(1)
print("Info : STLINK V2J27S6 (API v2) VID:PID 0483:3748\nInfo : Target voltage: 3.179727")
for c in cmds:
    m = re.fullmatch(r"dump_image \{(.+)\} (0x[0-9a-f]+) (\d+)", c)
    if m:
        img = open(mem, "rb").read()
        if m[2] == "0x1ffff7e0": data = b"\x80\0\x40\0" + b"\0" * 4 + bytes(range(0x30, 0x3C))
        else:
            data = bytearray(img)
            if mode == "glitch":
                n = mem + ".n"; k = int(open(n).read()) if os.path.exists(n) else 0; open(n, "w").write(str(k + 1))
                data[0x13d44 + k * 0x490:0x13d44 + k * 0x490 + 36] = bytes(36)
        open(m[1], "wb").write(data)
    m = re.fullmatch(r"flash write_image erase \{(.+)\} 0x8000000 bin", c)
    if m: open(mem, "wb").write(open(m[1], "rb").read())
