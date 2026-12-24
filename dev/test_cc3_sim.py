# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Convection Cooking 3 over long runs on the PC (Linux, gcc): the dryer's own control source (firmware/cc2)
against plant.FittedChamber, which is fitted to the developer's real logs and swings with the older
control (t_old_control_swings checks that, so a pass here means something).

Pass or fail for every run: the power never goes to 0 % unless the reading is 1 C or more over the
target (a stop), and it doesn't swing (fall 15 points and climb back 15 points) while it isn't
answering a new target or an open lid.          python test_cc3_sim.py [test names]"""
import ctypes, itertools, multiprocessing, os, random, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import cc2_build as nb
from plant import FittedChamber

LIB = nb.host_lib()

class OldRef:
    """V8.13.dev's control (dev/old/V8.13.dev), same calls as cc2_build.Ref."""
    lib = None
    def __init__(s):
        if OldRef.lib is None:
            so = os.path.join(tempfile.mkdtemp(prefix='fp-old-'), 'old.so'); src = os.path.join(HERE, 'old', 'V8.13.dev')
            subprocess.run(['gcc', '-O2', '-w', '-ffp-contract=off', '-fPIC', '-shared', '-fsingle-precision-constant', 'cc2_host.c', '-o', so], cwd=src, check=True)
            OldRef.lib = ctypes.CDLL(so); OldRef.lib.cc2_host_duty.argtypes = [ctypes.c_void_p, ctypes.c_int32, ctypes.c_int16, ctypes.c_uint8, ctypes.c_int]
        s.st = ctypes.create_string_buffer(64); s.mine = None
    def update(s, ts, tn, tr, ms=None, duty50=None, lim=0):
        s.mine = OldRef.lib.cc2_host_duty(s.st, int(ts), int(tn), int(tr), int(s.mine is None or duty50 != s.mine)); return s.mine

def run(ch, target, secs, ctl=None, each=None, lim=0, noise=0.03, seed=1):
    """target: number or function of time (s), regulation target in C (setting - 2). Factory start: full
    power until the heater is 20-25 C over the target, then the control every 2 s. Returns rows
    (time, reading, heater, target, duty)."""
    ctl = ctl or nb.Ref(LIB); rng = random.Random(seed); warm, duty, rows = True, 0, []
    tgt = target if callable(target) else (lambda t: target)
    for i in range(secs * 10):
        t = i / 10
        if i % 20 == 0:
            tr = int(tgt(t)); s, n = ch.sens + rng.gauss(0, noise), ch.heater + rng.gauss(0, noise)
            if warm and i and (n >= tr + (25 if tr > 68 else 20) or s > tr - 8): warm = False
            duty = 800 if warm else ctl.update(int(s * 10), int(round(n * 10)), tr, i * 100, duty, lim)
            rows.append((t, ch.sens, ch.heater, tr, duty))
        if each: each(t, ch)
        ch.duty = duty / 800; ch.step(0.1)
    return rows

def cuts(rows):
    """Times the power went to 0 with the reading less than 1 C over the target."""
    return [b[0] for a, b in zip(rows, rows[1:]) if b[4] == 0 < a[4] and b[1] < b[3] + 0.9]

def swings(rows, t0=0):
    out, d, ref = [], 0, 0
    for t, _, _, _, u in rows:
        u /= 8
        if t < t0: continue
        if d == 0:
            ref = max(ref, u)
            if ref - u >= 15: d, ref = 1, u
        else:
            ref = min(ref, u)
            if u - ref >= 15: d, ref = 0, u; out.append(t)
    return out

def check(rows, info, hold=0.3, over=0.7, reach=True, swing_from=0, end=600, hot=134.0):
    assert not cuts(rows), (info, 'power cut to 0 % at', cuts(rows)[:5])
    assert not swings(rows, swing_from), (info, 'power swings at', swings(rows, swing_from)[:5])
    assert max(r[2] for r in rows) < hot, (info, 'heater', max(r[2] for r in rows))
    tail = [r[1] - r[3] for r in rows if r[0] >= rows[-1][0] - end]
    if reach: assert max(abs(x) for x in tail) <= hold, (info, 'hold', min(tail), max(tail))
    assert max(r[1] - r[3] for r in rows) <= over, (info, 'over', max(r[1] - r[3] for r in rows))
    return rows

def _pool(f, jobs):
    with multiprocessing.get_context('fork').Pool(min(4, os.cpu_count())) as p: return p.map(f, jobs, chunksize=1)

def t_old_control_swings():
    """The test chamber must show the fault: V8.13.dev's control swings on it, as on the real dryer."""
    n = [len(cuts(run(FittedChamber(s, 18.0), t, 2400, OldRef()))) for s in 'LR' for t in (58, 73)]
    assert min(n) >= 5, n
    return f'V8.13.dev control: {n} cuts to 0 % in 40 min (left 60, left 75, right 60, right 75)'

def _setting(a):
    s, t = a; r = check(run(FittedChamber(s, 20.0), t - 2, 3000 if t < 95 else 4500), a, reach=t < 100)
    return next((x[0] for x in r if x[1] >= x[3] - 1), None)
def t_every_setting():
    J = list(itertools.product('LR', range(45, 101, 5))); R = _pool(_setting, J)
    return f'{len(J)} runs, no cut, no swing; minutes to 1 C under the target: ' + ', '.join(f'{s}{t} {r / 60:.1f}' if r else f'{s}{t} at the heater limit' for (s, t), r in zip(J, R))

OTHER = [dict(g=.75), dict(g=1.25), dict(tauN=2.0), dict(tau=2.0), dict(w=1.4), dict(w=.7), dict(Ka=1.25), dict(Kw=1.3, Lm=1.5), dict(d=2.0),
         dict(Bc=.75), dict(Kc=1.25), dict(Be=1.25), dict(g=1.2, Bc=.85, tauN=1.3), dict(g=.8, tau=1.5, Kw=1.2)]
def _other(a):
    s, k, t = a; r = run(FittedChamber(s, 20.0, **k), t - 2, 2700)
    check(r, a, reach=False, over=1.2); return len(r)
def t_other_dryers():
    J = list(itertools.product('LR', OTHER, (45, 60, 75, 90))); _pool(_other, J)
    return f'{len(J)} runs with heater, sensors and heat loss 20-100 % off, no cut, no swing'

def _room(a):
    s, amb, t = a; check(run(FittedChamber(s, amb), t - 2, 2700), a, reach=False, over=1.0)
def t_rooms():
    J = list(itertools.product('LR', (3.0, 12.0, 28.0, 34.0), (45, 60, 90))); _pool(_room, J); return f'{len(J)} runs, room 3 to 34 C'

def _lid(a):
    s, t, secs = a
    def each(x, ch): ch.lid = .02 if 2400 <= x < 2400 + secs else 0.0
    check(run(FittedChamber(s, 20.0), t - 2, 4800, each=each), a, reach=False, over=1.3, swing_from=1e9)
def t_lid():
    J = list(itertools.product('LR', (60, 75, 90), (20, 60, 300))); _pool(_lid, J); return f'{len(J)} lid openings of 20 s to 5 min, no cut, at most 1.3 C over after it'

def _steps(a):
    s, nm = a
    f = {'up': lambda t: 58 if t < 2000 else 88, 'nudge': lambda t: 58 if t < 2000 else 60, 'ramp': lambda t: min(78, 43 + int(t // 120)),
         'down': lambda t: 88 if t < 2400 else 43, 'anneal down': lambda t: 43 if t < 2400 else max(33, 42 - int((t - 2400) // 300))}[nm]
    r = run(FittedChamber(s, 20.0), f, 6000)
    assert not cuts(r), (a, cuts(r)[:4]); assert max(x[2] for x in r) < 134, a
    if nm in ('nudge', 'ramp'): assert not swings(r), (a, swings(r)[:4])
    assert abs(r[-1][1] - r[-1][3]) <= .4, (a, r[-1])
def t_new_targets():
    J = list(itertools.product('LR', ('up', 'nudge', 'ramp', 'down', 'anneal down'))); _pool(_steps, J); return f'{len(J)} runs with the target changed or ramped'

def _limit(a):
    s, l, k = a; r = run(FittedChamber(s, 22.0, **k), 98, 3600, lim=l)
    pk = max(x[2] for x in r); assert not cuts(r) and not swings(r) and pk < min(l + 1.5, 137), (a, pk, cuts(r)[:3], swings(r)[:3]); return pk
def t_limit_test():
    J = list(itertools.product('LR', (130, 132, 134, 136), ({}, dict(g=1.2), dict(g=.85)))); pk = _pool(_limit, J)
    return f'{len(J)} runs with /elemlimit 130-136: heater peak {max(p - j[1] for p, j in zip(pk, J)):+.1f} C against the limit, no cut'

def _bad(a):
    """Broken sensors: the power must stay a number, 0 at a hot heater reading, and inside 0..800."""
    nm, seed = a; rng = random.Random(seed); c = nb.Ref(LIB); d = 800
    for i in range(3000):
        ts, tn = 580, 700
        if nm == 'heater stuck hot': tn = 1360
        if nm == 'random': ts, tn = rng.randrange(-32768, 32767), rng.randrange(-32768, 32767)
        if nm == 'air stuck hot': ts = 1500
        d = c.update(ts, tn, rng.choice((38, 58, 98)) if nm == 'random' else 58, i * 2000, d)
        assert 0 <= d <= 800, (a, i, d)
        if tn >= 1350 or nm == 'air stuck hot' and i > 200: assert d == 0, (a, i, d)
def t_broken_sensors():
    J = [(n, s) for n in ('heater stuck hot', 'air stuck hot', 'random') for s in range(4)]; _pool(_bad, J); return f'{len(J)} runs of 3000 calls'

TESTS = [t_old_control_swings, t_every_setting, t_other_dryers, t_rooms, t_lid, t_new_targets, t_limit_test, t_broken_sensors]
if __name__ == '__main__':
    want = [a for a in sys.argv[1:] if a.startswith('t_')]; fails = 0
    for t in TESTS:
        if want and t.__name__ not in want: continue
        try: print('PASS ', t.__name__, '->', t(), flush=True)
        except Exception as e: fails += 1; print('FAIL ', t.__name__, '->', repr(e)[:600], flush=True)
    print('ALL PASSED' if not fails else f'{fails} FAILED'); sys.exit(fails > 0)
