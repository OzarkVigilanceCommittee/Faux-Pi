# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Emulation tests for the smoother heat hold (tools/smoothhold.py), on-screen calibration build.

python test_smoothhold.py [test names]      Needs DFK_FACTORY (see README.txt).
t_heat compares a 100 C warm-up and hold with and without the patch (slow: a few minutes).
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import mkimg, setmax, percal, aotimer, smoothhold
import check_backup as cb
from harness import Board
from plant import Plant
import plant

class MidChamber(plant.Chamber):
    """Heater between plant.py's (fast enough to trip the 140 C element cutoff on a quick warm-up)
    and test_anneal's GentleChamber (too weak to reach 100 C), so a 100 C warm-up and hold can run."""
    def step(self, dt):
        Kh, Bh, Ka, La, tau = 20.0, 0.25, 0.0215, 0.010, 8.0
        self.heater += dt * (Kh * self.duty - Bh * (self.heater - self.air))
        self.air += dt * (Ka * (self.heater - self.air) - La * (self.air - self.amb))
        self.sens += dt * (self.air - self.sens) / tau
        self.max_air = max(self.max_air, self.air)
from tools_t import ch

def oscal_img(maxc=100, smooth=True):
    img = bytearray(mkimg.oscal(mkimg.base_from_percal(percal.read_values())))
    if maxc != 90: setmax.apply(img, maxc)
    if smooth: smoothhold.apply(img)
    return bytes(img)

def t_sites_factory():
    assert smoothhold.is_factory(mkimg.FAC), "factory dump doesn't carry the expected heater-control bytes"
    assert not smoothhold.is_patched(mkimg.FAC)
    return "both sites hold the factory bytes in the factory dump"

def t_apply_strip():
    out = []
    for kind in ('oscal', 'percal'):
        img = bytearray(oscal_img(90, False) if kind == 'oscal' else mkimg.kit_percal())
        if kind == 'percal': aotimer.apply(img)
        before = bytes(img)
        smoothhold.apply(img); assert smoothhold.is_patched(img)
        assert sum(a != b for a, b in zip(before, img)) <= 8
        again = bytes(img); smoothhold.apply(img); assert bytes(img) == again, "apply twice changed the image"
        smoothhold.strip(img); assert bytes(img) == before, "strip didn't restore the image"
        out.append(kind)
    return "apply / apply again / strip round-trip on " + " and ".join(out) + " builds"

def t_step3_recognizes():
    base = bytes(cb.build_mod_from(mkimg.FAC)[2])
    for maxc in setmax.CHOICES:
        for smooth in (False, True):
            r = cb.build_mod_from(oscal_img(maxc, smooth))
            assert r is not None and r[0] and r[2] == base, f"{maxc} C smooth={smooth}: not recognized"
    img = bytearray(mkimg.kit_percal()); aotimer.apply(img); smoothhold.apply(img)
    r = cb.build_mod_from(bytes(img)); assert r is not None and r[2] == base, "per-chamber + smooth hold not recognized"
    return "step 3 rebuilds the same base from every heat level with and without the patch"

def reading(d):
    """Left chamber reading the firmware regulates on (its calibrated value, C)."""
    import struct
    ptr = d.u32(0x20000168 + 0xC)
    return struct.unpack('<i', d.mu.mem_read(ptr + 0x60, 4))[0] / 10.0

def run(smooth, seconds=600):
    b = Board(oscal_img(100, smooth), 24, 24); p = Plant(b); p.L = MidChamber(); p.R = MidChamber()
    b.run(4000); d = b.d
    SET_L = 0x20000748 + 3
    b.press('set', hold=100, gap=300)
    for i in range(40):
        if d.u8(SET_L) >= 100: break
        b.press('up', hold=60, gap=200)
    b.run(6000)
    assert d.u8(SET_L) == 100, f"left setting is {d.u8(SET_L)}, not 100"
    d.keys.held = {'chamber'}; b.run(1200); d.keys.held = set(); b.run(500)
    rd, errs, hot = [], False, 0.0
    for i in range(seconds):
        b.run(1000)
        rd.append(reading(d)); hot = max(hot, p.L.heater)
        errs |= 'E' in ''.join(ch(x) for x in b.lcd)
    tgt = 98.0
    t97 = next((i for i, v in enumerate(rd) if v >= tgt - 1), None)
    over = max(rd) - tgt
    tail = rd[-120:]
    return dict(over=round(over, 2), warm=t97, tail_lo=round(min(tail) - tgt, 2), tail_hi=round(max(tail) - tgt, 2),
                heater_peak=round(hot, 1), errs=errs)

def t_heat():
    s = run(False); m = run(True)
    assert not s['errs'] and not m['errs'], f"E code shown: stock {s['errs']}, smooth {m['errs']}"
    assert m['heater_peak'] < 140, "heater element reached the factory 140 C cutoff"
    assert m['over'] < s['over'], f"overshoot not reduced: {m['over']} vs {s['over']}"
    assert abs(m['tail_lo']) <= 1.5 and m['tail_hi'] <= 1.5, f"hold not within 1.5 C: {m}"
    return f"stock {s} | smooth {m}"

TESTS = [t_sites_factory, t_apply_strip, t_step3_recognizes, t_heat]

if __name__ == '__main__':
    want = [a for a in sys.argv[1:] if a.startswith('t_')]
    fails = 0
    for t in TESTS:
        if want and t.__name__ not in want: continue
        try:
            print('PASS ', t.__name__, '->', t(), flush=True)
        except Exception as e:
            fails += 1
            import traceback; print('FAIL ', t.__name__, '->', repr(e), flush=True); traceback.print_exc(limit=2)
    print('ALL PASSED' if not fails else f'{fails} FAILED'); sys.exit(1 if fails else 0)
