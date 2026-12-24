# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Emulation tests for Convection Cooking 3 (tools/steadyheat.py, source firmware/cc2/), whole firmware.

python test_cc2.py [test names]      Needs DFK_FACTORY (see README.txt), arm-none-eabi-gcc and gcc.
The heat tests use plant.FittedChamber (fitted to 7 real runs) in real dryer time: slow (about 30 min each).
test_cc3_sim.py runs the same control source over many hours and odd dryers in seconds. t_match checks every power choice the dryer
code makes against the PC build of the same C file.
"""
import os, sys, struct, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import mkimg, setmax, percal, aotimer, smoothhold, steadyheat, uartstat, j26cmd
import cc2_build as nb
import check_backup as cb
from harness import Board
from plant import Plant, FittedChamber
from tools_t import ch

def base_img(maxc=100):
    img = bytearray(mkimg.oscal(mkimg.base_from_percal(percal.read_values())))
    if maxc != 90: setmax.apply(img, maxc)
    return img

def cc1(img):
    """What V8.11.dev put on the dryer: the first Convection Cooking."""
    for o, (old, new) in steadyheat.OLD_SITES.items(): img[o:o + len(new)] = new
    img[steadyheat.OLD_CODE_OFF:steadyheat.OLD_CODE_OFF + len(steadyheat.OLD_CODE)] = steadyheat.OLD_CODE
    return img

def image(kind, maxc=100, full=False):
    """full=True: the whole C2 build as step 4 makes it (status line + J26 commands too)."""
    img = base_img(maxc)
    if full: uartstat.apply(img); j26cmd.apply(img)
    if kind == 'cc1': cc1(img)
    if kind == 'cc2': steadyheat.apply(img)
    if kind == 'v813':                   # Convection Cooking 2 as flashed in V8.13.dev
        for o, (old, new) in steadyheat.SITES.items(): img[o:o + len(new)] = new
        c = steadyheat.PREV_CODE['V8.13.dev']; img[steadyheat.CODE_OFF:steadyheat.CODE_OFF + len(c)] = c
    if kind.startswith('cc2cap'):        # a variant built on the fly, e.g. 'cc2cap30'
        code, sites, _ = nb.assemble(float(kind[6:]))
        for o, (old, new) in sites.items(): img[o:o + len(new)] = new
        img[steadyheat.CODE_OFF:steadyheat.CODE_OFF + len(code)] = code
    return bytes(img)

def _reading_raw(d, c):
    ptr = d.u32(0x20000174 + 4 * c); return struct.unpack('<i', d.mu.mem_read(ptr + 0x60, 4))[0]

def t_sites_factory():
    assert steadyheat.is_factory(mkimg.FAC), "factory dump doesn't carry the expected heater-control bytes"
    assert steadyheat.is_factory(base_img(100)), "on-screen build touches the Convection Cooking areas"
    img = bytearray(mkimg.kit_percal()); aotimer.apply(img); assert steadyheat.is_factory(img), "per-chamber build touches them"
    e = steadyheat.CODE_OFF; assert e >= j26cmd.OLD_CODE_OFF + j26cmd.OLD_CODE_AREA and e + steadyheat.CODE_AREA <= j26cmd.CODE_OFF, "overlaps the J26 command code"
    assert e + steadyheat.CODE_AREA <= 0x1F000, "runs into the saved points page"
    return f"factory/blank in all builds; code {len(steadyheat.CODE)} of {steadyheat.CODE_AREA} bytes at 0x{e:05X}"

def t_apply_strip():
    out = []
    for kind in ('oscal', 'percal'):
        img = bytearray(base_img(90) if kind == 'oscal' else mkimg.kit_percal())
        if kind == 'percal': aotimer.apply(img)
        before = bytes(img)
        steadyheat.apply(img); assert steadyheat.is_new(img) and not steadyheat.is_old(img)
        again = bytes(img); steadyheat.apply(img); assert bytes(img) == again, "apply twice changed the image"
        steadyheat.strip(img); assert bytes(img) == before, "strip didn't restore the image"
        cc1(img); assert steadyheat.is_old(img) and steadyheat.which(img).startswith("Convection Cooking (first")
        steadyheat.apply(img); assert steadyheat.is_new(img) and not steadyheat.is_old(img), "didn't replace the first version"
        steadyheat.strip(img); assert bytes(img) == before, "first version -> 2 -> strip isn't the clean image"
        cc1(img); steadyheat.strip(img); assert bytes(img) == before, "strip of the first version"
        out.append(kind)
    return "apply / again / strip, and first version -> 2 replacement, on " + " and ".join(out) + " builds"

def t_step3_recognizes():
    base = bytes(cb.build_mod_from(mkimg.FAC)[2])
    for maxc in setmax.CHOICES:
        for kind in ('cc1', 'cc2'):
            r = cb.build_mod_from(image(kind, maxc))
            assert r is not None and r[0] and r[2] == base, f"{maxc} C with {kind}: not recognized"
    full = bytearray(base_img(100)); uartstat.apply(full); j26cmd.apply(full); cc1(full)   # the dryer today (V8.11.dev)
    r = cb.build_mod_from(bytes(full)); assert r is not None and r[2] == base, "V8.11.dev image (J26 + first version) not recognized"
    full = bytearray(base_img(100)); uartstat.apply(full); j26cmd.apply(full); steadyheat.apply(full)   # C2 build
    r = cb.build_mod_from(bytes(full)); assert r is not None and r[2] == base, "C2 image not recognized"
    return "step 3 rebuilds the same base from every heat level with either version, the V8.11.dev image and the C2 image"

def run(kind, c=0, setting=60, seconds=1800, match=False, lid_at=None, amb=21.6, chamber=None, trace=None, full=False):
    """Start one chamber at `setting` and log it in real dryer time. Returns stats."""
    from unicorn import UC_HOOK_CODE
    from unicorn.arm_const import UC_ARM_REG_R0
    b = Board(image(kind, 100, full), amb, amb); p = Plant(b)
    v = percal.read_values()
    p.L = (chamber or {}).get('L') or FittedChamber('L', amb).calibrated(v['left_scale'], v['left_offset'])
    p.R = (chamber or {}).get('R') or FittedChamber('R', amb).calibrated(v['right_scale'], v['right_offset'])
    b.run(4000); d = b.d
    if c: b.press('chamber', hold=150, gap=400)
    SET = 0x20000748 + (3 if c == 0 else 8)
    b.press('set', hold=100, gap=300)
    for i in range(80):
        if d.u8(SET) == setting: break
        b.press('up' if d.u8(SET) < setting else 'down', hold=60, gap=200)
    b.run(6000)
    assert d.u8(SET) == setting, f"setting is {d.u8(SET)}, not {setting}"
    lib = (nb.host_lib(float(kind[6:]) if kind.startswith('cc2cap') else None)) if match else None
    ref, cur, diffs, calls = (nb.Ref(lib) if match else None), {}, [], [0]
    if match:
        st = nb.RAM + 0x40 * c; run_at = nb.build()[1]['cc2_run']
        def h_in(uc, a, s, u):
            cur.clear()
            if d.mu.reg_read(UC_ARM_REG_R0) == c:
                ms = d.u32(0x20000020); last = d.u32(st + nb.S_LAST); mine = d.u32(st + nb.S_MINE)
                init = ((ms - last) & 0xFFFFFFFF) > 5000 or d.u32(0x2000056C + 0x50 + 4 * c) != mine
                cur.update(ts=_reading_raw(d, c), tn=struct.unpack('<h', d.mu.mem_read(0x200001CE + 2 * c, 2))[0],
                           tr=d.u8(0x200001C4 + c), init=init, was=d.u32(0x2000056C + 0x50 + 4 * c))
        def h_out(uc, a, s, u):
            if cur:
                calls[0] += 1
                want = lib.cc2_host_duty(ref.st, cur['ts'], cur['tn'], cur['tr'], int(cur['init']), 0, cur['was'], 130.0)        # 130: no heater limit of its own
                diffs.append(abs(d.mu.reg_read(UC_ARM_REG_R0) - want)); cur.clear()
        d.mu.hook_add(UC_HOOK_CODE, h_in, begin=run_at, end=run_at)
        for a in nb.SETPWM: d.mu.hook_add(UC_HOOK_CODE, h_out, begin=a, end=a)
    d.keys.held = {'chamber'}; b.run(1200); d.keys.held = set(); b.run(500)
    chm = p.L if c == 0 else p.R
    rd, hot, errs, rows, pw = [], 0.0, False, [], []
    for i in range(seconds):
        if lid_at is not None and i == lid_at: chm.open_lid()
        b.run(1000)
        r = _reading_raw(d, c) / 10.0; rd.append(r); hot = max(hot, chm.heater); pw.append(chm.duty)
        errs |= d.u32(0x20000168) != 0        # fault word (the E on the screen can also be a material name, PETG)
        if trace is not None and i % 5 == 0:
            rows.append((i, r, round(chm.heater, 2), round(chm.duty, 3), d.u8(nb.RAM + 0x40 * c + nb.S_MODE) if kind.startswith('cc2') else 0))
    tgt = setting - 2.0
    warm = next((i for i, v in enumerate(rd) if v >= tgt - 0.5), None)
    tail = rd[-600:] if lid_at is None else rd[lid_at - 600:lid_at]
    out = dict(kind=kind, setting=setting, warm_s=warm, over=round(max(rd[:lid_at] if lid_at else rd) - tgt, 2),
               hold_lo=round(min(tail) - tgt, 2), hold_hi=round(max(tail) - tgt, 2),
               hold_mean=round(sum(tail) / len(tail) - tgt, 2), heater_peak=round(hot, 1), errs=errs,
               cuts=sum(b < .005 <= a and v < tgt + 0.9 for a, b, v in zip(pw, pw[1:], rd[1:])))     # power to 0 % without being over target
    if lid_at is not None:
        back = next((i - lid_at for i in range(lid_at + 5, len(rd)) if all(abs(v - tgt) <= 0.3 for v in rd[i:i + 120])), None)
        out['lid_back_s'] = back
    if match: out.update(calls=calls[0], max_diff=max(diffs) if diffs else None)
    if trace is not None: json.dump(rows, open(trace, 'w'))
    return out

def t_match(full=False, kind='cc2'):
    r = run(kind, 0, 60, seconds=900, match=True, full=full)
    assert r['calls'] > 200, f"routine was called only {r['calls']} times"
    assert r['max_diff'] == 0, f"dryer and PC reference differ by up to {r['max_diff']} of 800"
    return f"{r['calls']} calls, dryer power = PC reference power every time"

def _heat(c, setting, seconds):
    res = {k: run(k, c, setting, seconds, full=k != 'stock') for k in ('stock', 'v813', 'cc2')}
    s, o, n = res['stock'], res['v813'], res['cc2']
    assert n['cuts'] == 0, f"power cut to 0 % {n['cuts']} times"
    assert not any(r['errs'] for r in res.values()), f"E code shown: {res}"
    assert n['heater_peak'] < 140, "heater element reached the factory 140 C cutoff"
    assert n['over'] <= 0.7, f"overshoot {n['over']}"
    assert n['warm_s'] is not None and n['warm_s'] <= min(s['warm_s'] or 1e9, o['warm_s'] or 1e9) * 1.25, f"warm-up more than 25 % slower than the quickest: {res}"
    assert n['hold_hi'] - n['hold_lo'] <= 0.4 and abs(n['hold_mean']) <= 0.3, f"hold not tight: {n}"
    return " | ".join(json.dumps(r) for r in res.values())

def t_heat_60(): return _heat(1, 60, 2100)
def t_heat_100(): return _heat(1, 100, 3000)

def t_lid():
    r = run('cc2', 1, 60, seconds=2700, lid_at=1500, full=True)
    assert r['cuts'] == 0 and r['lid_back_s'] is not None and r['lid_back_s'] <= 900, f"slow to recover from lid open: {r}"
    return json.dumps(r)

TESTS = [t_sites_factory, t_apply_strip, t_step3_recognizes, t_match, t_heat_60, t_heat_100, t_lid]

if __name__ == '__main__':
    want = [a for a in sys.argv[1:] if a.startswith('t_')]
    fails = 0
    for t in TESTS:
        if want and t.__name__ not in want: continue
        try:
            print('PASS ', t.__name__, '->', t(), flush=True)
        except Exception as e:
            fails += 1
            import traceback; print('FAIL ', t.__name__, '->', repr(e), flush=True); traceback.print_exc(limit=3)
    print('ALL PASSED' if not fails else f'{fails} FAILED'); sys.exit(1 if fails else 0)
