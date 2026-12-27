# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Keep each dryer board's backups in its own folder, chosen by the chip's unique ID.

The GD32F303 has a factory-programmed 96-bit unique ID. Steps 2-5 read it, so a
backup can only ever be used on the board it came from, even when you flash many
boards on one computer.

  board.py select <id file> <backups folder> <out .bat> [--new]
      step 3 uses --new (creates the folder for a new board, asks for a label);
      steps 4 and 5 refuse a board that has no backup on this computer.
  board.py show   <id file> <backups folder>             (step 2: just tells you)
  board.py last   <backups folder> <out .bat>            (step 6: last board used)

<id file> is 20 bytes read from 0x1FFFF7E0: flash size (KB, 16 bit), SRAM size,
4 reserved bytes, then the 12-byte unique ID.

Layout:  backups\\<board id>\\  MY_FACTORY_BACKUP.bin, MY_MOD_90C.bin, flash_log.txt ...
                              label.txt (your note: customer, order number...)
         backups\\BOARDS.csv   one line per board: id, first seen, label
Part of the Faux Pi, MIT license.
"""
import datetime
import os
import re
import shutil
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kitlog  # noqa: E402
from ui import GREEN, YEL, RED, RST  # noqa: E402

LEGACY_FILES = ("MY_FACTORY_BACKUP.bin", "MY_MOD_90C.bin", "MY_MOD_90C_PERCHAMBER.bin",
                "backup_status.txt", "flash_log.txt")


def clean(text, limit=40):
    """Keep labels safe to show in a .bat file and in a CSV."""
    return re.sub(r"\s+", " ", re.sub(r"[^A-Za-z0-9 _.#-]", "", text)).strip()[:limit]


def board_id(id_path):
    """Return 'B-<24 hex>' from the ID file, or None if it doesn't look right."""
    try:
        raw = open(id_path, "rb").read()
    except OSError:
        return None
    if len(raw) != 20:
        return None
    (flash_kb,) = struct.unpack("<H", raw[0:2])
    uid = raw[8:20]
    if flash_kb != 128 or uid in (b"\xff" * 12, b"\x00" * 12):
        return None
    return "B-" + uid.hex().upper()


def ask(prompt, private=False):
    try:
        if private:
            kitlog.private = True
        return input(prompt)
    except EOFError:
        return ""
    finally:
        kitlog.private = False


def fallback_id():
    print(YEL + "  [!] Couldn't read this board's unique ID." + RST)
    print("      Type a short name for THIS board so its backups stay separate")
    print("      (letters and numbers, e.g. MyDryer or Order1042).")
    while True:
        name = re.sub(r"[^A-Za-z0-9_-]", "", ask("  Board name: "))[:24]
        if name:
            return "N-" + name


def label_of(folder):
    try:
        label = clean(open(os.path.join(folder, "label.txt"), encoding="utf-8").read())
    except OSError:
        return ""
    kitlog.hide(label)          # it can be somebody's name, and people send the logs on
    return label


def legacy_present(root):
    return os.path.isfile(os.path.join(root, "MY_FACTORY_BACKUP.bin"))


def migrate_legacy(root, folder):
    os.makedirs(folder, exist_ok=True)
    moved = 0
    for name in os.listdir(root):
        src = os.path.join(root, name)
        if os.path.isfile(src) and (name in LEGACY_FILES or re.match(r"backup_.*\.bin$", name)
                                    or re.match(r"MY_MOD_90C_.*\.bin$", name)):
            shutil.move(src, os.path.join(folder, name))
            moved += 1
    return moved


def add_index(root, bid, label):
    path = os.path.join(root, "BOARDS.csv")
    new = not os.path.isfile(path)
    with open(path, "a", encoding="utf-8") as f:
        if new:
            f.write("board id,first seen,label\n")
        f.write(f"{bid},{datetime.datetime.now():%Y-%m-%d %H:%M},{label}\n")


def write_bat(out_bat, root, bid, folder, label):
    """Write the board's paths for the calling script: a .bat for Windows, or
    shell variable lines when out_bat ends in .sh (Linux/macOS)."""
    j = lambda name: os.path.join(folder, name)
    values = [("BOARD", bid), ("BOARDLABEL", label), ("BACKUPS", folder),
              ("MYBACKUP", j("MY_FACTORY_BACKUP.bin")), ("STATUSFILE", j("backup_status.txt")),
              ("MYMOD", j("MY_MOD_90C.bin")), ("MYMODPC", j("MY_MOD_90C_PERCHAMBER.bin")), ("MYMODOS", j("MY_MOD_90C_ONSCREEN.bin")),
              ("FLASHLOG", j("flash_log.txt"))]
    if out_bat.endswith(".sh"):
        with open(out_bat, "w", newline="\n") as f:
            for k, v in values:
                f.write(f"{k}='{v}'\n")       # label is cleaned: no quotes inside
    else:
        with open(out_bat, "w", newline="\r\n") as f:
            f.write("@echo off\n")
            for k, v in values:
                f.write(f'set "{k}={v}"\n')
    with open(os.path.join(root, "LAST_BOARD.txt"), "w") as f:
        f.write(bid + "\n")


def describe(bid, folder):
    label = label_of(folder)
    return f"{bid}" + (f"  ({label})" if label else "")


def cmd_select(id_path, root, out_bat, new):
    os.makedirs(root, exist_ok=True)
    bid = board_id(id_path) or fallback_id()
    folder = os.path.join(root, bid)

    if not os.path.isdir(folder) and legacy_present(root):
        print()
        print(YEL + "  Backups from an older kit version (made before boards had their own" + RST)
        print(YEL + "  folders) are in the backups folder." + RST)
        yn = ask("  Did they come from THIS board, the one connected now? Type Y or N: ")
        if yn.strip().upper() == "Y":
            n = migrate_legacy(root, folder)
            add_index(root, bid, "")
            print(GREEN + f"  Moved {n} file(s) into {os.path.join('backups', bid)}" + RST)
        else:
            print("  OK, left them where they are.")

    if not os.path.isdir(folder):
        if not new:
            print()
            print(RED + f"  [STOP] Board {bid} has no backup on this computer." + RST)
            print(RED + "         Run step 3 (back up + check) for this board first." + RST)
            return 1
        os.makedirs(folder)
        print()
        print(f"  New board: {bid}")
        label = clean(ask("  Label for it, e.g. customer name or order number (Enter to skip): ", private=True))
        if label:
            with open(os.path.join(folder, "label.txt"), "w", encoding="utf-8") as f:
                f.write(label + "\n")
        add_index(root, bid, label)

    label = label_of(folder)
    print(GREEN + f"  Board: {describe(bid, folder)}" + RST)
    print(f"  Its files: {os.path.join('backups', bid)}")
    write_bat(out_bat, root, bid, folder, label)
    return 0


def cmd_show(id_path, root):
    bid = board_id(id_path)
    if bid is None:
        print(YEL + "  (Couldn't read this board's unique ID; steps 3-5 will ask for a name.)" + RST)
        return 0
    folder = os.path.join(root, bid)
    if os.path.isfile(os.path.join(folder, "MY_FACTORY_BACKUP.bin")):
        print(GREEN + f"  Board: {describe(bid, folder)} - backed up on this computer." + RST)
    else:
        print(f"  Board: {bid} - new to this computer (step 3 will back it up).")
    return 0


def cmd_last(root, out_bat):
    try:
        bid = open(os.path.join(root, "LAST_BOARD.txt")).read().strip()
    except OSError:
        bid = ""
    folder = os.path.join(root, bid) if bid else ""
    if not bid or not os.path.isdir(folder):
        print("  No board used yet on this computer.")
        return 1
    write_bat(out_bat, root, bid, folder, label_of(folder))
    print(f"  Report for board: {describe(bid, folder)}")
    return 0


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "select":
        return cmd_select(sys.argv[2], sys.argv[3], sys.argv[4], "--new" in sys.argv[5:])
    if cmd == "show":
        return cmd_show(sys.argv[2], sys.argv[3])
    if cmd == "last":
        return cmd_last(sys.argv[2], sys.argv[3])
    print(__doc__)
    return 2


if __name__ == "__main__":
    kitlog.start()            # copies this run's output to the board's session_log.txt
    sys.exit(main())
