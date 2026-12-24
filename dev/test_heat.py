# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Heater test and heater watch, whole firmware in the emulator (firmware/guard/heat_fw.c, part of tools/safetystops.py).

python test_heat.py [test names]        Needs DFK_FACTORY (see README.txt).
Long waits are shortened by moving the test's own clocks; test_heat_sim.py runs them in full, on hundreds of dryers.
Every test also runs test_edge.py's guard."""
import os, struct, sys, time, random
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import mkimg, heaterlimits, oscal, test_j26cmd as T, test_edge as E, test_stops as S, guard_build as gb
import percal
from plant import FittedChamber
from tools_t import cs

HT = 0x20002200; ST, CH, WORD, SETS = HT + 532, HT + 533, HT + 534, HT + 535
T0, NEAR = HT + 536, HT + 544
OFF, MENU, RUN, RESULT, WARM = range(5)
CUT, OWN, BEGIN, END, HOLDS, NOSAVE = 11, 12, 13, 14, 15, 16
OK = 4321
GL = {0x1E: 't', 0x9E: 'E', 0xBC: 'S', 0xCE: 'P', 0xEE: 'A', 0x6E: 'H', 0x36: 'o', 0x1A: 'L', 0x76: 'd', 0x9A: 'C', 0x26: 'n', 0x20: 'i', 0x06: 'r', 0x8E: 'F', 0: ' ',
      0xFA: '0', 0x60: '1', 0xD6: '2', 0xF4: '3', 0x6C: '4', 0xBE: '6', 0xE0: '7', 0xFE: '8', 0xFC: '9'}

def st(r): return r.d.u8(ST)
def lim(r, c): return r.d.u8(HT + 256 * c + 251), r.d.u8(HT + 256 * c + 252)
def cuts(r, c): return r.d.u8(HT + 256 * c + 253)
def saved(r): return heaterlimits.read(heaterlimits.area(r.d.flash_image()))
def poke32(r, a, v): r.d.mu.mem_write(a, struct.pack('<I', v & 0xFFFFFFFF))
def ms(r): return r.d.u32(0x20000020)
def ev(r, c): return [(l[2], l[6]) for l in S.lines(r) if l[1] == c and l[2] in (CUT, OWN, BEGIN, END, HOLDS, NOSAVE)]
def words(r, t=2500):
    w = set()
    for _ in range(t // 100): r.run(100); w.add(''.join(GL.get(b & 0xFE, '?') for b in r.b.lcd[14:20]).strip())
    return w
def press(r, *k, hold=100, gap=300): E.hold(r, k, hold, gap)
def pick(r, c):
    if S.sel(r) != c: press(r, 'chamber', hold=100, gap=400)
    assert S.sel(r) == c
def menu(r, c=0):
    pick(r, c); press(r, 'up', 'down', hold=2000); assert cs(r.d)['state'] == 2, cs(r.d)
def begin(r, c=0):
    menu(r, c); press(r, 'down'); assert st(r) == MENU, st(r); press(r, 'set'); assert st(r) == MENU and not r.tgt(c), 'one SET must not start it'
    press(r, 'set'); assert st(r) == RUN and r.tgt(c) == 100 and r.d.u8(CH) == c, (st(r), r.tgt(c))
def heat(r, c, t=99.0, h=118.0):
    """Jump to a chamber at temperature."""
    x = S.ch(r, c); x.air = x.sens = t; x.e = x.heater = h
def steady(r, c, t=100):
    """The chamber fitted to the developer's runs, near its setting, once the power has been on for more than a minute."""
    v = percal.read_values(); k = ('left', 'right')[c]; x = FittedChamber('LR'[c], 22.0, t - 15.0).calibrated(v[k + '_scale'], v[k + '_offset'])
    x.m = t - 21.0; x.e = x.heater = t + 12.0; x.h = t + 4.0; x.c = t + 24.0; setattr(r.pl, 'LR'[c], x); r.run(1500); S.start(r, c, t); t0 = r.d.ms
    while r.d.u8(HT + 256 * c + 250) < 34 or min(r.d.mu.mem_read(HT + 256 * c + 192, r.d.u8(HT + 256 * c + 250))[-33:]) < 30: r.run(2000); assert r.d.ms - t0 < 300000, 'no steady power'
def quiet(r, c): assert not r.tgt(c) and not S.pwm(r, c), (r.tgt(c), S.pwm(r, c))
def settings(r): return bytes(r.d.flash_image()[0x1F800:])

def t_menu():
    r = S.rig(); out = []
    for c in (0, 1):
        menu(r, c); assert words(r, 1200) & {'CAL'}
        press(r, 'down'); assert st(r) == MENU and 'tESt' in words(r, 1200) and '' in words(r, 1200), st(r)
        press(r, 'down'); assert st(r) == OFF and cs(r.d)['state'] == 2 and r.d.u8(0x20001800 + 0x3E) == 1, 'DOWN from tESt: AnnEAL'
        press(r, 'up'); assert st(r) == MENU, 'UP from AnnEAL: tESt'
        press(r, 'up'); assert st(r) == OFF and cs(r.d)['state'] == 2 and r.d.u8(0x20001800 + 0x3E) == 0, 'UP from tESt: CAL'
        press(r, 'up'); assert r.d.u8(0x20001800 + 0x3E) == 1 and st(r) == OFF, 'UP from CAL: AnnEAL, as before'
        press(r, 'up'); press(r, 'chamber'); assert st(r) == OFF and S.sel(r) == c, 'the chamber key only closes it'
        menu(r, c); press(r, 'down'); r.run(5600); assert st(r) == OFF and cs(r.d)['state'] == 0, 'closes after 5 s'
        menu(r, c); press(r, 'down', hold=1600); assert st(r) == MENU, 'one press, however long'; press(r, 'chamber')
        quiet(r, c)
    assert not ev(r, 0) and not ev(r, 1)
    return r.g.check('CAL, tESt, AnnEAL in a ring, both ways; 5 s and the chamber key close it; nothing starts')

def _full(c, how):
    r = S.rig(); before = settings(r); base = r.d.u8(0x20000748 + 3 + 5 * c)
    if how == 'keys': begin(r, c)
    else: pick(r, c); assert r.cmd('H', c, 1, OK) == 0 and st(r) == RUN
    w = words(r, 4500); assert 'tESt' in w and len(w) == 2, w
    r.run(6000); assert S.pwm(r, c) and E.fan(r, c) and not r.tgt(1 - c), 'heats'
    assert not saved(r), 'nothing saved yet'
    heat(r, c); r.run(5000); assert r.d.u32(NEAR), 'at temperature'
    r.d.mu.mem_write(HT + 564, struct.pack('<16h', *[990] * 16)); r.d.mu.mem_write(HT + 596, b'\x10'); poke32(r, NEAR, r.d.u32(NEAR) - 1185000); poke32(r, T0, r.d.u32(T0) - 2400000); r.run(8000); assert st(r) == RUN
    r.run(9000); assert st(r) == RESULT, st(r); quiet(r, c)
    w = words(r); assert 'PASS' in w, w
    e = ev(r, c); assert e[0] == (BEGIN, 100) and e[-2] == (END, 1) and e[-1][0] == HOLDS and e[-1][1] >= 97, e
    s = saved(r); side = ('left', 'right')[c]; assert s and s[side][:3] == (130, 130, 1) and s[side][3] >= 97 and s[('right', 'left')[c]] == (130, 130, 0, 0), s
    assert settings(r) == before and r.d.u8(0x20000748 + 3 + 5 * c) == base, 'the saved setting must not change'
    press(r, 'chamber', hold=100); assert st(r) == OFF, 'any key clears PASS'; quiet(r, c)
    S.start(r, c, 60); r.run(6000); assert S.pwm(r, c) or S.ch(r, c).sens > 58; S.stop_(r, c)
    q = T.Rig(r.d.flash_image()); assert lim(q, c) == (130, 130) and saved(q) == s and q.cmd('H', c) == 0 and T.ack(q)[1:] == [130, 130, 1, s[side][3], 0, 0], T.ack(q)
    return r.g.check(f"{side}, started by {how}: tESt blinking, PASS, chamber off, setting unchanged, saved {s[side]}")
def t_full_left(): return _full(0, 'keys')
def t_full_right(): return _full(1, 'keys')
def t_full_j26(): return _full(0, 'J26')

def t_any_key_ends_it():
    out = []
    for k in (('set',), ('up',), ('down',), ('chamber',), ('up', 'down')):
        r = S.rig(); pick(r, 0); assert r.cmd('H', 0, 1, OK) == 0; r.run(5000); assert S.pwm(r, 0)
        press(r, *k); r.run(1500); assert st(r) == OFF and ev(r, 0)[-1] == (END, 3), (k, ev(r, 0)); quiet(r, 0); assert not r.tgt(1) and not saved(r)
        out.append('+'.join(k)); r.g.check()
    return 'stopped by ' + ', '.join(out)

def t_ended_from_outside():
    out = []
    def go(c=0, **k):
        r = S.rig(**k); pick(r, c); assert r.cmd('H', c, 1, OK) == 0; r.run(5000); assert S.pwm(r, c); return r
    for nm, op, code in (('J26 stop', ('X', 0), 3), ('test stop', ('H', 0, 2), 3), ('other chamber started', ('S', 1, 60, 30), 6), ('new setting', ('T', 0, 60), 3)):
        r = go(); assert r.cmd(*op) == 0, nm; r.run(1500); assert st(r) in (OFF, RESULT) and ev(r, 0)[-1] == (END, code), (nm, ev(r, 0)); quiet(r, 0); out.append(nm); r.g.check()
        if code == 6: assert r.tgt(1) == 60 and 'no End' in words(r), 'the other chamber keeps running'
    r = go(); poke32(r, T0, ms(r) - 9000 * 1000 - 6000); r.run(1500); assert ev(r, 0)[-1] == (END, 4) and 'no End' in words(r); quiet(r, 0); out.append('2.5 hours')
    r = go(); f = S.break_fan(r, 0); assert S.until_stop(r, 0, 40000); r.run(500); assert ev(r, 0)[-1] == (END, 5) and st(r) == OFF and 'no FAn' in words(r); r.d.on_ms.remove(f); quiet(r, 0); out.append('fan off')
    r = go(); r.d.mu.mem_write(T.FAULT, struct.pack('<H', 32)); r.run(1500); assert ev(r, 0)[-1] == (END, 5) and st(r) == OFF; quiet(r, 0); out.append('E3')
    r = go(); q = T.Rig(r.d.flash_image()); q.run(3000); assert st(q) == OFF and not q.tgt(0) and not saved(q); out.append('power lost: stays off')
    return ', '.join(out)

def t_refused():
    r = S.rig(); c = {}
    c['no confirm'] = r.cmd('H', 0, 1); c['wrong'] = r.cmd('H', 0, 1, 4320); c['what 6'] = r.cmd('H', 0, 6, OK); c['fault, no confirm'] = r.cmd('H', 0, 5); c['forget, no confirm'] = r.cmd('H', 0, 4); c['chamber 2'] = r.cmd('H', 2, 1, OK)
    c['nothing to stop'] = r.cmd('H', 0, 2); c['practice, off'] = r.cmd('H', 0, 3); assert list(c.values()) == [13, 13, 3, 13, 13, 2, 6, 6], c
    assert r.cmd('S', 1, 60, 30) == 0; c['other on'] = r.cmd('H', 0, 1, OK); assert c['other on'] == 5; pick(r, 0); press(r, 'up', 'down', hold=2000); press(r, 'down'); assert st(r) != MENU, 'not offered while the other runs'
    r.run(6000); assert r.cmd('X', 1) == 0; press(r, 'set'); assert r.d.u8(T.PAGE) != 6; c['SET page'] = r.cmd('H', 0, 1, OK); assert c['SET page'] == 8; r.run(16000)
    menu(r, 0); c['menu'] = r.cmd('H', 0, 1, OK); assert c['menu'] == 8, c; press(r, 'chamber')
    r.d.mu.mem_write(T.FAULT, struct.pack('<H', 32)); c['E3'] = r.cmd('H', 0, 1, OK); assert c['E3'] == 7; r.d.mu.mem_write(T.FAULT, b'\0\0'); assert r.cmd('X', 1) == 0
    heat(r, 0, 60.0, 60.0); r.run(3000); c['60 C'] = r.cmd('H', 0, 1, OK); assert c['60 C'] == 17 and not r.tgt(0) and 'CooL' in words(r, 1500); r.run(4000); assert st(r) == OFF
    menu(r, 0); press(r, 'down'); press(r, 'set'); press(r, 'set'); assert st(r) == WARM and 'CooL' in words(r, 1500) and not r.tgt(0)
    r = S.rig(start=30.0); E.anneal(r); r.run(3000); c['anneal'] = r.cmd('H', 1, 1, OK); assert c['anneal'] == 5 and E.phase(r) and not r.tgt(1)
    return r.g.check(f'answers {c}')

def _watch(kind, c):
    """A practice cutout during a normal run at 100 C: noticed, limits lower at once, saved, heater stays under them, chamber keeps running."""
    r = S.rig(kind); t = 100 if kind == 'oscal' else 90; steady(r, c, t); x = S.ch(r, c);     # the plain build in the tests is the 90 C one
    assert not ev(r, c) and not saved(r)
    if kind == 'oscal': assert r.cmd('H', c, 3) == 0
    else: r.d.mu.mem_write(HT + 256 * c + 248, struct.pack('<H', 400))
    t0 = r.d.ms
    while not cuts(r, c): r.run(1000); assert r.d.ms - t0 < 60000, 'not noticed'
    took = (r.d.ms - t0) / 1000; r.run(2500); a, b = lim(r, c); s = saved(r); assert 100 <= a <= b < 130 and s and s[('left', 'right')[c]] == (a, b, 0, 0) and lim(r, 1 - c) == (130, 130), (a, b, s)
    assert r.tgt(c) == t and not S.why(r, c); r.run(120000); assert cuts(r, c) == 1, 'counted twice'; pk = 0
    for _ in range(60): r.run(1000); pk = max(pk, x.heater)
    assert pk < b + 3.5 and r.tgt(c) == t and not S.why(r, c), (pk, b)
    if kind == 'oscal':
        assert [e[0] for e in ev(r, c)] == [CUT, OWN]; S.stop_(r, c); assert r.cmd('H', c) == 0 and T.ack(r)[1:] == [a, b, 0, 0, 0, 1], T.ack(r)
        q = T.Rig(r.d.flash_image()); assert lim(q, c) == (a, b); assert q.cmd('H', c, 4, OK) == 0; q.run(1000); assert lim(q, c) == (130, 130) and saved(q)[('left', 'right')[c]] == (130, 130, 0, 0)
    return r.g.check(f"{kind} {'LR'[c]}: noticed after {took:.0f} s, limits {a}/{b} C, heater then up to {pk:.0f} C, kept over a restart")
def t_watch_left(): return _watch('oscal', 0)
def t_watch_right(): return _watch('oscal', 1)
def t_watch_plain(): return _watch('percal', 0)

def t_calibration_keeps_limits():
    """Calibration points and heater limits share a flash page: saving either never loses the other."""
    r = S.rig(); x = r.pl.L; steady(r, 0); assert r.cmd('H', 0, 3) == 0; r.run(62000); s = saved(r); assert s; S.stop_(r, 0)
    r.pl.L = x          # a chamber that keeps still, for the calibration
    for x in (r.pl.L, r.pl.R): E.warm(x, 60.0)
    r.run(20000); out = []
    for c, t in ((0, 610), (1, 590), (0, 615)):
        assert r.cmd('C', c, t) == 0, (c, t); r.run(1500); p = oscal.read_points(r.d.flash_image()[0x1F000:0x1F800]); assert p and saved(r) == s, (p, saved(r)); out.append((len(p[0]), len(p[1])))
    p = oscal.read_points(r.d.flash_image()[0x1F000:0x1F800]); assert r.cmd('H', 1, 4, OK) == 0 and r.cmd('H', 0, 4, OK) == 0; r.run(1000)
    assert oscal.read_points(r.d.flash_image()[0x1F000:0x1F800]) == p and saved(r) == {'left': (130, 130, 0, 0), 'right': (130, 130, 0, 0)}
    assert r.cmd('Z', 0, 0, OK) == 0; r.run(1000); assert saved(r) and not oscal.read_points(r.d.flash_image()[0x1F000:0x1F800])[0]
    q = T.Rig(r.d.flash_image()); assert lim(q, 0) == (130, 130)
    return r.g.check(f'points saved {out}, limits kept each time; clearing one keeps the other')

def t_full_page():
    """All 64 slots used: the page is rewritten with the points, once."""
    img = bytearray(mkimg.step4('oscal', 100)); rec = b'HTL1' + bytes((120, 125, 130, 130, 0, 0, 0, 0)); rec += struct.pack('<I', oscal._crc(rec))
    r = S.rig(); x = r.pl.L; E.warm(x, 60.0); r.run(15000); assert r.cmd('C', 0, 610) == 0; r.run(1500); img = bytearray(r.d.flash_image()); img[0x1F400:0x1F800] = rec * 64
    q = T.Rig(bytes(img)); q.kind = 'oscal'; q.g = E.Guard(q); assert lim(q, 0) == (120, 125); p = oscal.read_points(bytes(img[0x1F000:0x1F800])); assert p
    assert q.cmd('H', 0, 4, OK) == 0; q.run(1500); f = q.d.flash_image(); assert oscal.read_points(f[0x1F000:0x1F800]) == p and saved(q)['left'] == (130, 130, 0, 0)
    assert f[0x1F800:] == bytes(img[0x1F800:]) and f[:0x1F000] == bytes(img[:0x1F000]) and sum(f[a:a + 4] == b'HTL1' for a in range(0x1F400, 0x1F800, 16)) == 1
    return q.g.check('page rewritten: points and the new record, nothing else')

def t_no_flash_use():
    """Nothing learned: not one byte of flash changes, whatever is started and stopped."""
    r = S.rig(); a = r.d.flash_image()
    S.start(r, 1, 60); S.stop_(r, 1); assert r.cmd('H', 0, 1, OK) == 0; r.run(4000); assert r.cmd('H', 0, 2) == 0; r.run(1000); assert r.cmd('H', 0) == 0
    b = r.d.flash_image(); d = [i for i in range(len(a)) if a[i] != b[i] and not 0x1F800 <= i < 0x1F810]; assert not d, [hex(i) for i in d[:5]]
    return r.g.check('flash untouched')

def t_auto_waits():
    """AUTO with humid air must not start the other chamber in the middle of a test."""
    r = T.Rig(E.auto_image()); r.kind = 'oscal'; r.g = E.Guard(r)
    for x in (r.pl.L, r.pl.R): E.warm(x, 25.0)
    pick(r, 0); assert r.cmd('H', 0, 1, OK) == 0; r.d.sensL.rh = r.d.sensR.rh = 85; r.run(80000); assert st(r) == RUN and not r.tgt(1), (st(r), r.tgt(1))
    assert r.cmd('H', 0, 2) == 0; r.run(80000); assert r.tgt(0) or r.tgt(1), 'AUTO works again afterwards'
    return r.g.check('AUTO held off during the test')

def _storm(seed):
    r = S.rig(); rnd = random.Random(seed); n = 0
    for i in range(300):
        k = rnd.random()
        if k < .5: E.send(r, rnd.choice('HHHHSXXTQ'), rnd.choice((0, 1, 0, 1, 2)), rnd.choice((0, 1, 1, 1, 2, 3, 4, 5, 60, 100, 2**32 - 1)), rnd.choice((0, 30, OK, OK, OK)))
        else: E.hold(r, rnd.choice((('chamber',), ('up',), ('down',), ('set',), ('up', 'down'))), rnd.choice((60, 100, 900, 2100)))
        r.run(rnd.choice((1, 100, 300, 1200))); n += 1
        for c in (0, 1): a, b = lim(r, c); assert 100 <= a <= b <= 130, (a, b)
        if st(r) == RUN: assert not (r.tgt(0) and r.tgt(1)) or r.run(300) or st(r) != RUN, 'both chambers in a test'
    for c in (0, 1): E.send(r, 'X', c); r.run(400); E.send(r, 'X', c); r.run(400)
    r.run(1000); assert not r.tgt(0) and not r.tgt(1) and st(r) != RUN
    return r.g.check(f'seed {seed}: {n} commands and key presses, {sum(e[0] == BEGIN for c in (0, 1) for e in ev(r, c))} tests started; stop still works')
def t_storm_1(): return _storm(1)
def t_storm_2(): return _storm(2)
def t_storm_3(): return _storm(3)

TESTS = [k for k in list(globals()) if k.startswith('t_')]
if __name__ == '__main__':
    fails = 0
    for n in (sys.argv[1:] or TESTS):
        t0 = time.time()
        try: info = globals()[n](); print('PASS', n, '%.0fs' % (time.time() - t0), info, flush=True)
        except Exception as e:
            fails += 1; import traceback; traceback.print_exc(limit=-3); print('FAIL', n, repr(e)[:700], flush=True)
    print('ALL PASSED' if not fails else f'{fails} FAILED'); sys.exit(1 if fails else 0)
