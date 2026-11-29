# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Emulation tests for the step 4 heat-level choice (90/95/100 C; 105 C retired but still recognized).

python test_maxtemp.py            quick tests (clamp, display, step 3 recognition)
python test_maxtemp.py heat       adds a closed-loop heating run at each maximum (slow)
Needs DFK_FACTORY (see README.txt).
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import mkimg, setmax, check_backup as cb, percal, oscal
from harness import Board
from plant import Plant
from tools_t import ch

SET_L = 0x20000748 + 3

def image(maxc, kind='percal'):
    img = bytearray(mkimg.kit_percal() if kind == 'percal' else mkimg.kit_mod())
    if maxc != 90: setmax.apply(img, maxc)
    return bytes(img)

def hundreds_lit(lcd): return bool(lcd[0] & 1)      # leading "1" segment
def digits(lcd): return ch(lcd[0]) + ch(lcd[1])

def t_clamp_and_display(maxc):
    b = Board(image(maxc)); d = b.d; b.run(4000)
    b.press('set', hold=100, gap=300)
    for i in range(maxc - 75 + 6): b.press('up', hold=100, gap=250)     # overshoot by 6 presses
    b.run(8000)
    s = d.u8(SET_L); lcd = b.lcd
    assert s == maxc, f"setting stopped at {s}, expected {maxc}"
    shown = ('1' if hundreds_lit(lcd) else '') + digits(lcd)
    assert shown == str(maxc), f"display shows {shown!r}, expected {maxc}"
    return f"{maxc}: buttons stop at {s}, display reads {shown}"

def t_recognized():
    out = []
    fac = mkimg.FAC
    base = bytes(cb.build_mod_from(fac)[2])
    for m in setmax.CHOICES + setmax.RETIRED:
        for kind in ('offset', 'percal', 'oscal'):
            img = bytearray(base)
            if kind == 'percal': percal.apply(img, percal.read_values())
            if kind == 'oscal': img = bytearray(mkimg.oscal())
            if m != 90:
                for o in setmax.C_SITES: img[o] = m
                for o in setmax.F_SITES: img[o] = setmax.f_limit(m)
            r = cb.build_mod_from(bytes(img))
            assert r is not None and r[0] and r[2] == base, f"{m} C {kind}: not recognized"
        out.append(str(m))
    return "step 3 rebuilds factory + base image from every choice (" + ", ".join(out) + " C; offset, per-chamber, on-screen)"

def t_heat(maxc, seconds=240):
    b = Board(image(maxc, 'offset'), 24, 24); p = Plant(b); b.run(4000); d = b.d
    b.press('set', hold=100, gap=300)
    for i in range(maxc - 75): b.press('up', hold=60, gap=200)
    b.run(6000)
    d.keys.held = {'chamber'}; b.run(1200); d.keys.held = set(); b.run(500)
    peak = 0.0; errs = False
    for i in range(seconds):
        b.run(1000); peak = max(peak, p.L.air)
        errs |= 'E' in ''.join(ch(x) for x in b.lcd)
    return maxc, round(p.L.air, 1), round(peak, 1), round(p.L.heater, 1), errs

if __name__ == '__main__':
    print(t_recognized())
    for m in setmax.CHOICES: print(t_clamp_and_display(m))
    if 'heat' in sys.argv:
        for m in setmax.CHOICES:
            print("heat %d: air %.1f (peak %.1f), heater %.1f, error shown: %s" % t_heat(m))
    print("ALL PASSED")
