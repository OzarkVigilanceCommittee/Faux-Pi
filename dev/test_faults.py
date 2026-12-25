# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""One-chamber fault stop, whole firmware in the emulator (firmware/guard/guard_fw.c, guard_fault).

python test_faults.py [test names]        Needs DFK_FACTORY (see README.txt).
The dryer's own codes: E1 heater over 140 C, E2 heater not warming, E3 heat not staying in (lid), E4 air sensor,
E5 heater sensor. Two bits each, left and right. Every test also runs test_edge.py's guard."""
import os, struct, sys, time, random
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import mkimg, test_j26cmd as T, test_edge as E, test_stops as S, test_heat as H, guard_build as gb
import oscal_build as ob, anneal_build as an

FAULT = T.FAULT; EV, BOTH = 17, 18; OFF_MS = 1500
def bit(c, e): return 1 << (2 * (e - 1) + c)
def faults(r): return r.d.u16(FAULT)
def put(r, v): r.d.mu.mem_write(FAULT, struct.pack('<H', v))
def raise_(r, c, e): put(r, faults(r) | bit(c, e))
def ev(r, c): return [(l[2], l[6]) for l in S.lines(r) if l[1] == c and l[2] in (EV, BOTH)]
def word(r): return H.words(r, 2200)
def name(c, e): return f"{'rL'[c == 0]} E{'1234S'[e - 1]}"       # 5 and S look the same on this display
def selected(r, c):
    for _ in range(2):                                      # a first press may only clear a message
        if S.sel(r) != c: E.hold(r, ('chamber',), 100, 400)
    assert S.sel(r) == c
def runs(r, c, ms=9000):
    """Still running: target set, fan on, power given in the next seconds."""
    n = r.g.heat_ms[c]; t = r.tgt(c); r.run(ms); assert t and r.tgt(c) == t and E.fan(r, c) and r.g.heat_ms[c] > n, (c, t, r.tgt(c), E.fan(r, c), r.g.heat_ms[c] - n, hex(faults(r)))
def off(r, c): assert not r.tgt(c) and not S.pwm(r, c), (r.tgt(c), S.pwm(r, c))
def two(kind='oscal', t=60):
    r = S.rig(kind, start=30.0)
    for c in (0, 1): S.start(r, c, t); r.run(300)
    r.run(5000); return r

def _codes(c, kind='oscal', codes=(1, 2, 3, 4, 5)):
    o = 1 - c
    for e in codes:
        r = two(kind); raise_(r, c, e); r.run(OFF_MS); off(r, c); assert S.why(r, c) == 4 + e and not S.why(r, o) and E.fan(r, c), (S.why(r, c), E.fan(r, c))
        runs(r, o)
        if e in (4, 5): put(r, faults(r) | bit(c, e))           # the dryer clears these two itself when the sensor reads
        for s in (c, o):                                        # the code shows whichever chamber is selected
            selected(r, s); raise_(r, c, e); w = word(r); assert name(c, e) in w and len(w) == 2, (w, s)
        selected(r, c); raise_(r, c, e); E.hold(r, ('set',), 100, 100); raise_(r, c, e); E.hold(r, ('chamber',), 1300, 300); t0 = r.d.ms; r.run(1500); off(r, c)      # trying to start it: fan on for 2 minutes from here
        if e < 4: assert S.why(r, c) == 4 + e, 'the message must stay while the fault does'
        runs(r, o, 4000); r.run(max(0, t0 + 112000 - r.d.ms)); assert E.fan(r, c), 'fan runs on for 2 minutes'
        r.run(20000); assert not E.fan(r, c), 'fan off after that'; runs(r, o, 3000)
        if kind == 'oscal': assert ev(r, c)[0] == (EV, e) and not ev(r, o), ev(r, c)
        selected(r, o); S.stop_(r, o) if kind == 'oscal' else S.key(r, o); r.run(2500); off(r, o); S.key(r, o); r.run(6000); assert r.tgt(o), 'the healthy chamber starts again from the panel'
        r.g.check()
    return f"{'LR'[c]} {kind}: E{', E'.join(map(str, codes))}: this chamber off, fan 2 min, the other keeps heating"
def t_left_e1_e2(): return _codes(0, codes=(1, 2))
def t_left_e3_e4(): return _codes(0, codes=(3, 4))
def t_left_e5(): return _codes(0, codes=(5,))
def t_right_e1_e2(): return _codes(1, codes=(1, 2))
def t_right_e3_e4(): return _codes(1, codes=(3, 4))
def t_right_e5(): return _codes(1, codes=(5,))
def t_plain_left(): return _codes(0, 'percal', (1, 5))
def t_plain_right(): return _codes(1, 'percal', (2, 4))

def _hot(r, c, t=150.0):
    x = S.ch(r, c); x.e = x.heater = t
def _over(c):
    """Really over 140 C: the factory's own check finds it. The other chamber runs on at 100 C, and its own check still works."""
    o = 1 - c; r = two(t=100); r.g.bad.clear(); t = r.d.ms
    while not faults(r): _hot(r, c); r.run(50); assert r.d.ms - t < 4000, 'no E1'
    r.run(300); off(r, c); assert faults(r) == bit(c, 1) and ev(r, c) == [(EV, 1)]
    r.g.bad = [b for b in r.g.bad if 'heater sensor' not in b[2]]; E.warm(S.ch(r, c), 60.0); runs(r, o, 30000); assert faults(r) == bit(c, 1), 'E1 stays until it is unplugged'
    t = r.d.ms
    while not faults(r) & bit(o, 1): _hot(r, o); r.run(50); assert r.d.ms - t < 4000, 'the other chamber\'s E1 is masked'
    r.run(300); off(r, 0); off(r, 1); E.warm(S.ch(r, o), 60.0); r.g.bad = [b for b in r.g.bad if 'heater sensor' not in b[2]]; r.run(5000); off(r, 0); off(r, 1)
    q = T.Rig(r.d.flash_image()); q.run(3000); assert not faults(q) and not S.why(q, 0) and not S.why(q, 1) and not q.tgt(0) and not q.tgt(1), 'clean after unplugging'
    return r.g.check(f"{'LR'[c]} over 140 C: off at once; the other ran on, then its own E1 stopped it too")
def t_over_140_left(): return _over(0)
def t_over_140_right(): return _over(1)

def _sensor(c, which):
    """A sensor really stops reading, then reads again: nothing restarts by itself, a key press clears the message."""
    o = 1 - c; e = {'air': 4, 'heater': 5}[which]; r = two(); s = (r.d.sensL, r.d.sensR)[c]; gone = [True]
    if which == 'air': s.ADDR = 0x39
    else:
        r.b.codes[-99] = 4095; r.d.on_ms.append(lambda d: gone[0] and setattr(r.b, ('heatL', 'heatR')[c], -99))
    t = r.d.ms
    while not S.why(r, c): r.run(200); assert r.d.ms - t < 30000, ('no stop', hex(faults(r)))
    took = (r.d.ms - t) / 1000; first = S.why(r, c); r.run(1000); off(r, c); runs(r, o, 8000)
    assert faults(r) == bit(c, e) and first == 4 + e, (hex(faults(r)), first)
    r.run(20000); runs(r, o, 5000); gone[0] = False; s.ADDR = 0x38; r.run(12000)
    assert not faults(r) and S.why(r, c) == 4 + e and not r.tgt(c), (hex(faults(r)), S.why(r, c), r.tgt(c)); assert name(c, e) in word(r), 'the message stays until somebody has seen it'
    selected(r, c); 
    if S.why(r, c): E.hold(r, ('set',), 100, 400)
    assert not S.why(r, c) and not r.tgt(c), 'cleared, still off'; assert r.cmd('S', c, 60, 30) == 0; r.run(8000); runs(r, c, 6000); runs(r, o, 3000)
    return r.g.check(f"{'LR'[c]} {which} sensor lost: E{e} after {took:.0f} s, other chamber runs on, no restart by itself, starts again after a key press")
def t_air_sensor_left(): return _sensor(0, 'air')
def t_air_sensor_right(): return _sensor(1, 'air')
def t_heater_sensor_left(): return _sensor(0, 'heater')
def t_heater_sensor_right(): return _sensor(1, 'heater')

def t_both_stop():
    out = []
    for what, f in (('both at once', bit(0, 1) | bit(1, 1)), ('different codes', bit(0, 3) | bit(1, 2)), ('unknown code', 1 << 10), ('unknown code with E1', 1 << 13 | 1)):
        r = two(); put(r, f); r.run(OFF_MS); off(r, 0); off(r, 1); r.run(4000); off(r, 0); off(r, 1); r.g.check(); out.append(what)
    r = two(); raise_(r, 1, 3); r.run(3000); off(r, 1); runs(r, 0, 5000); raise_(r, 0, 2); r.run(OFF_MS); off(r, 0); assert S.why(r, 0) == 6 and S.why(r, 1) == 7
    S.key(r, 0); r.run(3000); off(r, 0); out.append('one after the other'); r.g.check()
    return 'both chambers off: ' + ', '.join(out)

def _stuck_on(c):
    """A heater that stays hot although its power is off (switch stuck on): both chambers off, its fan stays on."""
    o = 1 - c; r = two(); r.g.LIM = dict(r.g.LIM); hold = [150.0]
    r.d.on_ms.append(lambda d: hold[0] and setattr(r.b, ('heatL', 'heatR')[c], hold[0]))
    r.run(6000); off(r, c); assert faults(r) & bit(c, 1); runs(r, o, 60000); r.run(60000); r.run(5000)
    off(r, o); assert (BOTH, 0) in ev(r, c) and E.fan(r, c), (ev(r, c), E.fan(r, c)); r.run(150000); assert E.fan(r, c), 'fan stays on while it is hot'
    S.key(r, o); r.run(3000); off(r, o); hold[0] = 40.0; r.run(20000); S.key(r, o); r.run(2000); off(r, o); r.run(105000); assert not E.fan(r, c), 'fan off once it has cooled'
    r.g.bad = [b for b in r.g.bad if 'heater sensor' not in b[2]]
    return r.g.check(f"{'LR'[c]}: heater stays at 150 C without power: other chamber off after 2 minutes, fan on until cool, no start until unplugged")
def t_stuck_on_left(): return _stuck_on(0)
def t_stuck_on_right(): return _stuck_on(1)

def t_hot_but_cooling():
    """Slow normal cooling from 140 C must not count as a heater stuck on."""
    from plant import FittedChamber
    out = []
    for c in (0, 1):
        r = two(); x = FittedChamber('LR'[c], 22.0, 100.0); x.e = x.heater = 146.0; x.h = 130.0; x.c = 150.0; x.m = 99.0; setattr(r.pl, 'LR'[c], x); r.run(4000); assert faults(r) == bit(c, 1), hex(faults(r))
        off(r, c); h = {}
        for t in range(4, 184, 10):
            r.run(10000); h[t + 10] = x.heater; assert r.tgt(1 - c), ('other chamber stopped', h)
        out.append(f"{'LR'[c]} {h[64]:.0f} C after 1 min, {h[124]:.0f} after 2"); r.g.bad = [b for b in r.g.bad if 'heater sensor' not in b[2]]; r.g.check()
    return '; '.join(out)

def t_idle_chamber():
    """A fault in a chamber that isn't running: the running one goes on, no fan starts for nothing."""
    out = []
    for c, e in ((0, 5), (1, 4), (0, 3)):
        r = S.rig(start=30.0); S.start(r, 1 - c, 60); r.run(6000); raise_(r, c, e); r.run(OFF_MS); runs(r, 1 - c); assert not E.fan(r, c) and S.why(r, c) == 4 + e; out.append(name(c, e)); r.g.check()
    r = S.rig(); raise_(r, 0, 1); raise_(r, 1, 1); r.run(5000); off(r, 0); off(r, 1); r.g.check()
    return 'idle chamber with ' + ', '.join(out) + ': the other runs on'

def t_anneal():
    r = E.rig(start=30.0); E.anneal(r); r.run(3000); raise_(r, 1, 2); r.run(4000); assert E.phase(r) == an.PH_RAMP and r.tgt(0), 'annealing goes on when the other chamber has a fault'; runs(r, 0); r.g.check()
    r = E.rig(start=30.0); E.anneal(r); r.run(3000); raise_(r, 0, 3); r.run(OFF_MS); off(r, 0); r.run(8000); off(r, 0); assert E.phase(r) != an.PH_RAMP, E.phase(r)
    return r.g.check('annealing: goes on with a fault in the other chamber, ends with its own')

def t_heater_test():
    out = []
    for c in (0, 1):
        r = S.rig(); H.pick(r, 0); assert r.cmd('H', 0, 1, H.OK) == 0; r.run(5000); assert H.st(r) == H.RUN
        raise_(r, c, 4 if c else 1); r.run(1500); assert H.ev(r, 0)[-1] == (H.END, 5) and H.st(r) == H.OFF and not H.saved(r), H.ev(r, 0); off(r, 0); r.g.check(); out.append('LR'[c])
    return 'the heater test ends with a fault in either chamber (' + ', '.join(out) + '), nothing saved'

def t_auto():
    """AUTO and humid air: never starts the faulty chamber, may start the healthy one."""
    r = E.rig(E.auto_image()); d = r.d; raise_(r, 0, 1); r.run(1000); d.sensL.rh = d.sensR.rh = 85; n = r.g.heat_ms[0]; r.run(80000)
    assert r.g.heat_ms[0] == n and not r.tgt(0) and r.tgt(1) == 60, (r.tgt(0), r.tgt(1)); runs(r, 1, 4000)
    return r.g.check('AUTO: faulty chamber stays off for 80 s of humid air, the healthy one starts')

def t_commands():
    """Laptop commands with a fault in the other chamber: stop and settings work, a start is refused (code 7), the fixed power stays allowed only as before."""
    r = two(); raise_(r, 1, 2); r.run(1500); out = [r.cmd('S', 1, 60, 30), r.cmd('T', 0, 70), r.cmd('M', 0, 0, 30), r.cmd('X', 1)]; r.run(500); off(r, 1); assert S.why(r, 1) == 6, 'a laptop stop must not clear a fault that is still there'
    runs(r, 0, 5000); out += [r.cmd('X', 0), r.cmd('S', 0, 60, 30)]; assert out == [7, 0, 0, 0, 0, 7], out; r.run(2000); off(r, 0); off(r, 1)
    return r.g.check(f'answers {out}')

def t_practice_fault():
    """/heatertest <side> fault confirm: the real way through, cleared by a restart."""
    out = []
    for c in (0, 1):
        r = two(); assert r.cmd('H', c, 5) == 13 and r.cmd('H', c, 5, H.OK) == 0; r.run(OFF_MS); off(r, c); assert faults(r) == bit(c, 3) and ev(r, c) == [(EV, 3)]; runs(r, 1 - c); assert name(c, 3) in word(r)
        r.g.check(); q = T.Rig(r.d.flash_image()); q.run(3000); assert not faults(q) and q.cmd('S', c, 60, 30) == 0; out.append(name(c, 3))
    return ', '.join(out)

def _storm(seed):
    r = S.rig(start=35.0); rnd = random.Random(seed); n = 0
    for i in range(160):
        k = rnd.random()
        if k < .25: raise_(r, rnd.randrange(2), rnd.choice((4, 5)))             # the dryer clears these by itself
        elif k < .6: E.send(r, rnd.choice('SSSXTH'), rnd.randrange(2), rnd.choice((1, 60, 100)), rnd.choice((30, H.OK)))
        else: E.hold(r, rnd.choice((('chamber',), ('up',), ('down',), ('set',), ('up', 'down'))), rnd.choice((60, 100, 1300)))
        r.run(rnd.choice((1, 50, 300, 1500))); n += 1
    for _ in range(3):
        for c in (0, 1): E.send(r, 'X', c); r.run(400)
    r.run(6000); off(r, 0); off(r, 1); assert not faults(r), hex(faults(r))
    for c in (0, 1): E.send(r, 'X', c); r.run(400)
    r.d.mu.mem_write(0x20000534, b'\x06') if r.d.u8(0x20000534) == 6 else r.run(16000)
    for c in (0, 1): assert r.cmd('S', c, 60, 30) == 0; r.run(300)
    r.run(6000); runs(r, 0, 3000); runs(r, 1, 3000)
    return r.g.check(f'seed {seed}: {n} faults, commands and keys mixed; both chambers work afterwards')
def t_storm_1(): return _storm(1)
def t_storm_2(): return _storm(2)

if __name__ == '__main__':
    names = sys.argv[1:] or [n for n in globals() if n.startswith('t_')]; bad = 0
    for n in names:
        t0 = time.time()
        try: info = globals()[n](); print('PASS', n, '%.0fs' % (time.time() - t0), info, flush=True)
        except Exception as e:
            import traceback; traceback.print_exc(); bad += 1; print('FAIL', n, repr(e), flush=True)
    print('ALL PASSED' if not bad else '%d FAILED' % bad); sys.exit(1 if bad else 0)
