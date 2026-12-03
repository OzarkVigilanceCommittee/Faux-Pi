# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Check a firmware backup read from the dryer and decide whether it's safe to flash the mod.

Usage: python check_backup.py <dump.bin> <backups folder>

Writes into the backups folder:
  backup_status.txt       one word (below)
  MY_FACTORY_BACKUP.bin   your factory firmware (never overwritten once saved)
  MY_MOD_90C.bin          YOUR firmware with this kit's patches applied
                          (keeps your dryer's own saved settings)

Status words:
  STOCK_MATCH    exactly the known factory firmware
  SETTINGS_ONLY  same factory program code; only saved settings / data differ (fine)
  ALREADY_MOD    a temperature mod (this kit at any maximum, an older kit, or the
                 original mod) is on the board
  DIFFERENT      the program code itself differs: don't flash the mod, ask first
  UNREADABLE     wrong size / blank: don't flash, ask first

No firmware images are stored in this kit. The factory firmware is recognized by
SHA-256 checksums, and every change is listed byte by byte in PATCHES below.
"""
import hashlib
import os
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import percal  # noqa: E402
import aotimer  # noqa: E402
import oscal  # noqa: E402
import setmax  # noqa: E402
from ui import GREEN, YEL, RED, RST  # noqa: E402

SIZE = 128 * 1024

# Checksums of the known factory firmware (Space Pi X4 Lite, 75 C version).
STOCK_SHA = "eaf47944c9102b2e1ff658e3824a0d5f3b94e74d69927b4cb3a9d7d6a2aff69e"     # whole 128 KB
FACTORY_CODE_SHA = "14ea7ea1d1ebf34789138bc4e2ec97086e5fe9a3cfba64bc360034b4a4ad027d"  # code areas
KIT_CODE_SHA = "b1b3ba4ac3f5599e838ea34c4eea4bcf96f3d3ad47fa15f85fc6ba8468235a9f"      # after PATCHES

# Areas that hold data, not program code, so they may differ between units:
#  - 0x1DDD0-0x1DDF3: 36 bytes nothing in the code points to
#  - 0x1F800-end:     the page where the dryer saves your settings (temps/times + checksum)
DATA_AREAS = [(0x1DDD0, 0x1DDF4), (0x1F800, SIZE)]

SENSOR_C_ADDR = 0x0A94                       # float32 sensor offset, factory 50.0
SENSOR_C_FACTORY = struct.pack("<f", 50.0)   # 00 00 48 42

# ---------------------------------------------------------------------------------
# PATCHES: offset -> (factory byte, kit byte, other bytes known from older mods)
# Every site was traced by disassembly for this kit; notes give the instruction.
# "Older" values are only used to recognize a dryer that already has a mod on it.
# ---------------------------------------------------------------------------------
PATCHES = {
    # Maximum setting 75 -> 90 C (both chambers, and the menu)
    0x1096: (0x4B, 0x5A, ()),        # movs r5,#75 -> #90    setting clamp max, left
    0x10AC: (0x4B, 0x5A, ()),        # cmp  r2,#75 -> #90    setting clamp max, right
    0x531C: (0x4B, 0x5A, ()),        # movs r2,#75 -> #90    menu max (C)
    0x53F0: (0x4B, 0x5A, ()),        # cmp  r0,#75 -> #90    menu max (C)
    0x5402: (0x4B, 0x5A, ()),        # cmp  r0,#75 -> #90    menu max (C)
    0x531E: (0xA7, 0xB9, ()),        # movs r1,#167 -> #185  menu max (F)
    0x5332: (0xA7, 0xB9, ()),        # cmp  r0,#167 -> #185  menu max (F)
    0x53BC: (0xA7, 0xB9, ()),        # cmp  r0,#167 -> #185  menu max (F)
    # Minimum setting 45 -> 40 C (older mods used 1 C; below ~40 C the heater-fault check trips)
    0x1090: (0x2D, 0x28, (0x01,)),   # movs r4,#45 -> #40    setting clamp min, left
    0x10A4: (0x2D, 0x28, (0x01,)),   # cmp  r2,#45 -> #40    setting clamp min, right
    0x1460: (0x2D, 0x28, (0x01,)),   # cmp  r1,#45 -> #40    heating lower bound, left
    0x14C8: (0x2D, 0x28, (0x01,)),   # cmp  r0,#45 -> #40    heating lower bound, right
    0x536A: (0x2D, 0x28, (0x01,)),   # movs r2,#45 -> #40    menu min (C)
    0x5450: (0x2D, 0x28, (0x01,)),   # cmp  r0,#45 -> #40    menu min (C)
    0x5464: (0x2D, 0x28, (0x01,)),   # cmp  r0,#45 -> #40    menu min (C)
    0x536C: (0x71, 0x68, ()),        # movs r1,#113 -> #104  menu min (F)
    0x5380: (0x71, 0x68, ()),        # cmp  r0,#113 -> #104  menu min (F)
    0x5416: (0x71, 0x68, ()),        # cmp  r0,#113 -> #104  menu min (F)
    # Heater-fault (E2 "PTC fault") threshold 45.0 -> 35.0 C
    0x2E5E: (0xE1, 0xAF, ()),        # cmp.w r1,#450 -> #350 (C x 10)
    # Filament presets (temperature only). Table at 0x69CE, 9 entries of
    # 7 bytes: 6 display segments + temperature (C). Curated from manufacturer data.
    0x69DB: (0x4B, 0x46, ()),        # ABS   75 -> 70 C
    0x69E2: (0x41, 0x3C, ()),        # PETG  65 -> 60 C
    0x6A05: (0x4B, 0x55, ()),        # PA-CF 75 -> 85 C
    0x6A0C: (0x3C, 0x41, ()),        # TPU   60 -> 65 C
    #       PLA 50, PET 75, PC 75, ASA 75, PA 75: unchanged (already match)
    # Kept at factory (older mods changed these right-chamber-only bytes)
    0x0FA7: (0xD0, 0xD0, (0xE0,)),   # beq (factory) / b  (older mods)
    0x14EC: (0xFD, 0xFD, (0x3D, 0x20)),
    0x14ED: (0xBE, 0xBE, (0xBF,)),
    0x1512: (0xEA, 0xEA, (0x2A, 0x0D)),
    0x1513: (0xBE, 0xBE, (0xBF,)),
}
# Step 4 can raise the maximum above 90 C (setmax.py). Recognize every choice it can
# leave on a dryer, so step 3 still rebuilds the factory image from it.
_C_EXTRA, _F_EXTRA = setmax.known_values()
for _o in setmax.C_SITES:
    _f, _k, _old = PATCHES[_o]
    PATCHES[_o] = (_f, _k, _old + tuple(v for v in _C_EXTRA if v != _k))
for _o in setmax.F_SITES:
    _f, _k, _old = PATCHES[_o]
    PATCHES[_o] = (_f, _k, _old + tuple(v for v in _F_EXTRA if v != _k))
# Older mods also left an unused 24-byte routine in blank flash here. This kit doesn't
# use it; it's recognized by checksum only and erased back to blank (FF).
OLD_HELPER = (0x6E78, 0x6E90, "9cc4f0af673de1478c5874b90878eecf078b15ad8f80ac2415c58a60879b27d1")



def sha(b):
    return hashlib.sha256(b).hexdigest()


def code_bytes(b):
    """The image with the data areas left out."""
    out, prev = bytearray(), 0
    for a, e in DATA_AREAS:
        out += b[prev:a]
        prev = e
    return bytes(out + b[prev:])


def code_sha(b):
    return sha(code_bytes(b))


def normalize(buf):
    """Undo any known mod on buf (in place): per-chamber patch, calibration, PATCHES
    sites, old helper. Returns True if anything was changed. Bytes that aren't a
    known value are left alone, so a different firmware still fails the checksum."""
    changed = False
    if oscal.is_patched(buf):
        oscal.strip(buf)
        changed = True
    if aotimer.is_patched(buf):
        aotimer.strip(buf)
        changed = True
    if percal.is_patched(buf):
        percal.strip(buf)
        changed = True
    if bytes(buf[SENSOR_C_ADDR:SENSOR_C_ADDR + 4]) != SENSOR_C_FACTORY:
        (v,) = struct.unpack("<f", bytes(buf[SENSOR_C_ADDR:SENSOR_C_ADDR + 4]))
        if 20.0 <= v <= 80.0:               # 50 - offset, offset -30..+30
            buf[SENSOR_C_ADDR:SENSOR_C_ADDR + 4] = SENSOR_C_FACTORY
            changed = True
    for off, (factory, kit, older) in PATCHES.items():
        if buf[off] != factory and buf[off] in (kit,) + older:
            buf[off] = factory
            changed = True
    a, e, h = OLD_HELPER
    if sha(bytes(buf[a:e])) == h:
        buf[a:e] = b"\xff" * (e - a)
        changed = True
    return changed


def apply_patches(buf):
    """Factory code -> this kit's code (in place). Settings/data areas untouched."""
    for off, (factory, kit, _older) in PATCHES.items():
        assert buf[off] == factory, f"unexpected byte at 0x{off:04X}"
        buf[off] = kit
    if code_sha(bytes(buf)) != KIT_CODE_SHA:
        raise SystemExit("  [X] Internal self-check failed (patched code checksum). Nothing was saved.")
    return buf


def build_mod_from(data):
    """Any recognized dump (factory, or modded by any kit/the original mod) ->
    (status-relevant flag, this kit's MY_MOD image), or None if not recognized."""
    buf = bytearray(data)
    changed = normalize(buf)
    if code_sha(bytes(buf)) != FACTORY_CODE_SHA:
        return None
    factory = bytes(buf)
    return changed, factory, bytes(apply_patches(buf))


def main():
    dump_path, backups = sys.argv[1], sys.argv[2]
    mine_path = os.path.join(backups, "MY_FACTORY_BACKUP.bin")
    mymod_path = os.path.join(backups, "MY_MOD_90C.bin")
    status_path = os.path.join(backups, "backup_status.txt")

    data = open(dump_path, "rb").read()[:SIZE] if os.path.isfile(dump_path) else b""
    result = None
    if len(data) != SIZE or data in (b"\xff" * SIZE, b"\x00" * SIZE):
        status = "UNREADABLE"
    else:
        result = build_mod_from(data)
        if result is None:
            status = "DIFFERENT"
        elif sha(data) == STOCK_SHA:
            status = "STOCK_MATCH"
        elif not result[0]:
            status = "SETTINGS_ONLY"
        else:
            status = "ALREADY_MOD"
            if percal.is_patched(data):
                print("  (Found this kit's per-chamber calibration on the dryer.)")
            if aotimer.is_patched(data):
                print("  (Found the Always On timer on the dryer.)")
            if oscal.is_patched(data):
                pts = oscal.read_points(data[oscal.REC_OFF:oscal.REC_OFF + oscal.REC_PAGE])
                n = (len(pts[0]), len(pts[1])) if pts else (0, 0)
                print(f"  (Found the on-screen calibration build: {n[0]} left / {n[1]} right points.)")
                saved = os.path.join(backups, "ONSCREEN_POINTS.bin")
                base_file = os.path.join(backups, "ONSCREEN_BASE.txt")
                if pts:
                    with open(saved, "wb") as f:
                        f.write(data[oscal.REC_OFF:oscal.REC_OFF + oscal.REC_PAGE])
                    # The points are corrections on top of these starting values;
                    # step 4 only reuses them while the starting values stay the same.
                    with open(base_file, "w", encoding="utf-8") as f:
                        f.write(oscal.base_text(oscal.base_values(data)))
                elif os.path.isfile(saved):
                    # The dryer has none now (cleared on the dryer): set the old copy aside
                    # so step 4 can't bring cleared points back.
                    os.replace(saved, os.path.join(backups, "ONSCREEN_POINTS.cleared.bin"))
                    if os.path.isfile(base_file):
                        os.replace(base_file, os.path.join(backups, "ONSCREEN_BASE.cleared.txt"))

    # Permanent factory backup, never overwritten.
    if not os.path.isfile(mine_path):
        if status in ("STOCK_MATCH", "SETTINGS_ONLY", "DIFFERENT"):
            shutil.copyfile(dump_path, mine_path)
            print(f"  Saved your permanent backup copy: {mine_path}")
        elif status == "ALREADY_MOD":
            # Rebuilt by undoing the mod; its program code checksum equals factory.
            with open(mine_path, "wb") as f:
                f.write(result[1])
            print(f"  Saved a factory backup rebuilt from your modded firmware: {mine_path}")
            print("  (Its program code checks out identical to factory; your settings are kept.)")

    if result is not None:
        with open(mymod_path, "wb") as f:
            f.write(result[2])

    with open(status_path, "w") as f:
        f.write(status + "\n")

    print()
    if status == "STOCK_MATCH":
        print(GREEN + "  [OK] PERFECT MATCH: your dryer has exactly the factory firmware this")
        print("       kit was made for. It's safe to continue to step 4." + RST)
    elif status == "SETTINGS_ONLY":
        print(GREEN + "  [OK] SAME FACTORY FIRMWARE: the program code matches the version this kit")
        print("       was made for; only your dryer's saved settings differ (normal).")
        print("       Step 4 will keep your settings. It's safe to continue to step 4." + RST)
    elif status == "ALREADY_MOD":
        print(YEL + "  [i] This dryer already has a temperature mod on it (this kit, an older one, or")
        print("      the original mod). Run step 4 to put on this kit's version, including its")
        print("      fixes and your chosen calibration, or step 5 to go back to factory." + RST)
    elif status == "DIFFERENT":
        print(RED + "  [STOP] Your dryer's PROGRAM CODE is a different version from the one this")
        print("         kit was made for. Don't run step 4. Your backup is saved, so nothing")
        print("         is lost. Send a screenshot of this window to whoever gave you the kit." + RST)
    else:
        print(RED + "  [STOP] The backup didn't read correctly (wrong size or blank).")
        print("         Don't run step 4. Check the wires and run step 3 again.")
        print("         Still failing? Send a screenshot of this window to whoever gave you the kit." + RST)
    return 0 if status in ("STOCK_MATCH", "SETTINGS_ONLY", "ALREADY_MOD") else 1


if __name__ == "__main__":
    import kitlog
    kitlog.start()            # copies this run's output to the board's session_log.txt
    sys.exit(main())
