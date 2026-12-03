# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
r"""Heat level (maximum temperature) for step 4.

The kit's base image (MY_MOD_90C.bin) has a 90 C maximum. This changes the same
eight limit bytes to the chosen value. Nothing else moves.

The names and which levels count as tested live ONLY in LEVELS below. To move a
name or add / drop a level, edit that table; the step 4 menus in
tools\steps\flash.bat and fauxpi.sh read it from here.

Usage:
  python setmax.py <image.bin> <90|95|100>        set the maximum (edits the file)
  python setmax.py --menu                         print the step 4 menu
  python setmax.py --pick N --bat FILE            menu choice N -> FILE with
                                                  set "MAXC=.." / "LEVEL=.." / "TESTED=.."
  python setmax.py --pick N --sh                  same, as shell assignments
  (--pick exits 2 for a choice that isn't on the menu)
"""
import sys

# (max C, name, tested on a real dryer)
LEVELS = (
    (90, "Original Recipe", True),
    (95, "Crispy", True),
    (100, "Extra Crispy", True),
)
CHOICES = tuple(c for c, _, _ in LEVELS)
# Maximums earlier betas and dev builds could flash that are no longer offered (105 C);
# step 3 still recognizes a dryer flashed with them.
RETIRED = (105,)
C_SITES = (0x1096, 0x10AC, 0x531C, 0x53F0, 0x5402)  # setting clamp L/R, menu max (C)
F_SITES = (0x531E, 0x5332, 0x53BC)                  # menu max (F)
BASE_C, BASE_F = 90, 185                            # the kit's 90 C build


def f_limit(max_c):
    """F-mode menu maximum: 5 C below the C maximum, as in the 90 C build (185 F)."""
    return round((max_c - 5) * 9 / 5 + 32)


def known_values():
    """(C bytes, F bytes) any Faux Pi maximum choice can leave on a dryer."""
    allc = tuple(CHOICES) + RETIRED
    return allc, tuple(f_limit(c) for c in allc)


def current_max(buf):
    vals = {buf[o] for o in C_SITES}
    return vals.pop() if len(vals) == 1 else None


def apply(buf, max_c):
    if max_c not in CHOICES:
        raise SystemExit(f"  [X] Maximum must be one of {', '.join(map(str, CHOICES))}.")
    for o in C_SITES:
        if buf[o] != BASE_C:
            raise SystemExit(f"  [X] Unexpected byte at 0x{o:04X}: not this kit's 90 C build. Nothing was changed.")
    for o in F_SITES:
        if buf[o] != BASE_F:
            raise SystemExit(f"  [X] Unexpected byte at 0x{o:04X}: not this kit's 90 C build. Nothing was changed.")
    for o in C_SITES:
        buf[o] = max_c
    for o in F_SITES:
        buf[o] = f_limit(max_c)
    return buf


def level_name(max_c):
    return {c: n for c, n, _ in LEVELS}.get(max_c, f"{max_c} C")


def menu_lines():
    w = max(len(n) for _, n, _ in LEVELS)
    out = [" " + "-" * 69, "  HEAT LEVEL (maximum temperature)"]
    for i, (c, n, tested) in enumerate(LEVELS, 1):
        note = "tested on a real dryer" + ("  [Enter]" if i == 1 else "") if tested else "not tested on a real dryer yet"
        out.append(f"    {i} = {n:<{w}}  {c:>3} C   {note}")
    untested = [c for c, _, t in LEVELS if not t]
    if untested:
        out.append(f"  {min(untested)} C and up are not tested on a real dryer yet. See KNOWN ISSUES.txt.")
    out.append(" " + "-" * 69)
    return out


def pick(choice):
    """Menu number (1-based, blank = 1) -> (max C, name, tested), or None."""
    choice = (choice or "1").strip().strip('"') or "1"
    if not choice.isdigit() or not 1 <= int(choice) <= len(LEVELS):
        return None
    return LEVELS[int(choice) - 1]


def _cli(argv):
    if argv[:1] == ["--menu"]:
        print("\n".join(menu_lines()))
        return 0
    if argv[:1] == ["--pick"]:
        lv = pick(argv[1] if len(argv) > 1 else "")
        if lv is None:
            return 2
        c, n, t = lv
        if argv[2:3] == ["--bat"]:
            with open(argv[3], "w", newline="\r\n") as f:
                f.write(f'@set "MAXC={c}"\n@set "LEVEL={n}"\n@set "TESTED={int(t)}"\n')
        else:
            print(f"MAXC={c}; LEVEL='{n}'; TESTED={int(t)}")
        return 0
    path, m = argv[0], int(argv[1])
    data = bytearray(open(path, "rb").read())
    apply(data, m)
    open(path, "wb").write(bytes(data))
    print(f"  Maximum set to {m} C, {level_name(m)} (F mode up to {f_limit(m)} F).")
    return 0


if __name__ == "__main__":
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import kitlog
    kitlog.start()            # copies this run's output to the board's session_log.txt
    sys.exit(_cli(sys.argv[1:]))

