# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Heater watch and heater test over hundreds of dryers, on the PC (Linux, gcc): the dryer's own C source with chambers
fitted to the developer's real runs, and heaters that switch themselves off. Heaters, heat loss, sensors and rooms are
spread 25 to 100 % around the developer's dryer.   python test_heat_sim.py [test names]
test_heat.py runs the whole firmware in the emulator."""
import ctypes, os, random, shutil, statistics, struct, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
from plant import FittedChamber
D = ctypes.c_double
JOB = dict(ch=0, start=20, set=100, hours=3, test=0, kind=0, trip=0, back=15, jit=1.5, seed=1, level=100, scale=1, noise=.15, lid_at=0, lid_len=300, lid_rate=.02, load_at=0,
           load_c=20, fan_off_at=0, fan_len=9e9, stuck_at=0, stuck_c=0, practice_at=0, cut_at=0, other_at=0, temp_at=0, key_at=0, writes=-1, erase_at=0)
PK = ['g1', 'g2', 'g3', 'g4', 'g5', 'g6', 'pt', 'Bc', 'Kc', 'Be', 'Bb', 'Kb', 'tauN', 'Ka', 'Kw', 'Km', 'Lm', 'tau', 'w', 'd']
class Result(ctypes.Structure):
    _fields_ = [(n, D) for n in ('maxair', 'maxtn', 'maxcore', 'endair', 'endt')] + [(n, ctypes.c_int) for n in ('cutouts', 'found', 'a', 'b', 'stop', 'word', 'answer', 'heating')]
L = None
def load():
    global L
    if L: return
    so = os.path.join(tempfile.mkdtemp(prefix='fp-heat-'), 'sim.so')
    subprocess.run(['gcc', '-O2', '-w', '-ffp-contract=off', '-fsingle-precision-constant', '-fPIC', '-shared', 'heat_sim.c', '-o', so, '-lm'], cwd=os.path.join(HERE, '..', 'firmware', 'guard'), check=True)
    L = ctypes.CDLL(so); shutil.rmtree(os.path.dirname(so)); assert L.sim_init() == 0, 'address in use'
def page(b=None):
    load(); x = ctypes.create_string_buffer(bytes(b) if b is not None else bytes(2048), 2048); L.sim_page(x, int(b is not None)); return x.raw
def forget(): page(b'\xff' * 2048)
def records():
    p = page(); return [tuple(p[a + 4:a + 12]) for a in range(0x400, 0x800, 16) if p[a:a + 4] == b'HTL1' and crc(p[a:a + 12]) == struct.unpack_from('<I', p, a + 12)[0]]
def crc(d):
    import oscal; return oscal._crc(d)
def run(side='L', room=20.0, f={}, trace=False, **kw):
    load(); assert set(kw) <= set(JOB), kw; j = dict(JOB, ch='LR'.index(side), start=room); j.update(kw)
    p = dict(FittedChamber.FIT[side])
    for n, v in f.items():
        for q in (['g%d' % i for i in range(1, 7)] if n == 'g' else [n]): p[q] *= v
    r = Result(); n = int(j['hours'] * 1800) + 5; t = (D * (4 * n))() if trace else None
    k = L.sim_run((D * 21)(*[p[x] for x in PK], room), (D * len(JOB))(*[j[x] for x in JOB]), ctypes.byref(r), t, n if trace else 0); assert k >= 0
    b = ctypes.create_string_buffer(32000); tt = (D * 400)(); m = L.sim_log(b, tt)
    r.log = [(tt[i], [int(x) for x in b.raw[80 * i:80 * i + 80].split(b'\r')[0].decode()[5:].split(',')]) for i in range(m)]
    r.ev = [l[2] for _, l in r.log]
    if trace: r.t = [tuple(t[4 * i:4 * i + 4]) for i in range(k)]
    return r
def end(r): return next((l[6] for _, l in r.log if l[2] == 14), None)
def odd(q): return dict(g=q.uniform(.75, 1.3), Lm=q.uniform(.5, 1.3), Kw=q.uniform(.6, 1.3), tauN=q.uniform(.5, 2), tau=q.uniform(.6, 1.8), w=q.uniform(.6, 1.4))

def even(s, k):
    """Heat curve of a heater that follows the power evenly (k = 1) instead of giving nearly all its heat from 45 % power up (k = 0)."""
    p = FittedChamber.FIT[s]; U = FittedChamber.UK; top = sum(p['g%d' % (i + 1)] * (U[i + 1] - U[i]) for i in range(6))
    return {'g%d' % i: 1 + k * (top / p['g%d' % i] - 1) for i in range(1, 7)}

def t_no_false_alarm_even_heater():
    """The same with heaters that follow the power more evenly than the developer's: less power really is less heat there."""
    q = random.Random(21); n = 0
    for i in range(3000):
        at = q.uniform(120, 7000); s = q.choice('LR'); f = even(s, q.choice((.3, .6, 1))); g = q.uniform(.8, 1.3); f = {k: v * g for k, v in f.items()}; f.update({k: v for k, v in odd(q).items() if k != 'g'}); forget()
        r = run(s, q.uniform(5, 70), f=f, hours=2.5, set=q.choice((60, 75, 90, 100)), seed=i, noise=q.choice((0, .15, .4)), lid_at=at, lid_len=q.uniform(10, 600),
                lid_rate=q.choice((.002, .005, .01, .02, .05)), load_at=q.choice((0, at + 5)), load_c=q.uniform(5, 25))
        assert not r.found and not records(), (i, s, r.log); n += 1
    return f'{n} runs, none taken for a cutout'

def t_developers_dryer():
    out = []
    for s in 'LR':
        for lv in (90, 95, 100):
            forget(); r = run(s, test=1, level=lv); c = 'LR'.index(s)
            assert end(r) == 1 and r.word == 1 and not r.found and not r.stop and records()[-1][4 + c] == 1 and records()[-1][6 + c] >= lv - 1, (s, lv, r.log)
            assert (r.a, r.b) == (130, 130); out.append(f'{s}{lv} {r.endt / 60:.0f} min')
    return 'passes: ' + ', '.join(out)

def _dryers(kind, test, n=250):
    q = random.Random(5); T = []; first = []; later = []; held = 0; slow = 0; stops = 0; hit = 0
    for i in range(n):
        s = q.choice('LR'); f = odd(q); room = q.uniform(10, 32); forget()
        a = dict(kind=kind, noise=.15 * (i % 2), f=f)
        if kind == 1: a.update(trip=q.uniform(134, 150), back=q.uniform(20, 50))
        if kind == 2: a.update(trip=q.uniform(112, 130), back=q.uniform(8, 25))
        r = run(s, room, test=test, hours=3 if test else 4, seed=i, **a); assert r.found == r.cutouts and r.maxtn < 133, (i, r.found, r.cutouts, r.maxtn, r.log); assert r.cutouts <= 4, (i, r.cutouts)
        if test: T.append(r.endt / 60); slow += end(r) == 4
        k = 0; stop = r.stop
        for n2, t in enumerate((100, 90, 100)):
            z = run(s, q.uniform(10, 32), set=t, seed=7 * i + n2, **a); assert z.found == z.cutouts and z.cutouts <= 2, (i, z.found, z.cutouts); k += z.cutouts; stop = stop or z.stop
        assert kind or not stop, (i, r.log); stops += bool(stop)
        if r.cutouts or k: hit += 1; first.append(r.cutouts); later.append(k); held += z.endair > 97
    T.sort(); w = f"{hit} of {n} heaters cut out; " + (f"first run {statistics.median(first):.0f} cutouts (most {max(first)}), three later runs together: {sum(x > 0 for x in later)} dryers with one (most {max(later)}), {held} hold 100 C within 1 C, {stops} stopped by a safety stop (heater stays off for minutes)" if hit else 'no false alarm, no stop')
    return w + (f"; test takes {statistics.median(T):.0f} min, 9 of 10 under {T[int(.9 * n)]:.0f}, not finished in 2.5 h: {slow}" if test else '')
def t_test_no_cutouts(): return _dryers(0, 1)
def t_test_cutout_inside(): return _dryers(1, 1)
def t_test_cutout_reading(): return _dryers(2, 1)
def t_run_no_cutouts(): return _dryers(0, 0)
def t_run_cutout_inside(): return _dryers(1, 0)
def t_run_cutout_reading(): return _dryers(2, 0)

def t_no_false_alarm_lids_and_loads():
    """Healthy heaters: lid opened for 10 s to 10 min at any time, cold spools put in, settings 45 to 100 C."""
    q = random.Random(9); n = 0
    for i in range(4000):
        at = q.uniform(120, 7000); forget()
        r = run(q.choice('LR'), q.uniform(5, 32), f=odd(q), hours=2.5, set=q.choice((45, 60, 75, 90, 100)), seed=i, noise=q.choice((0, .15, .4)), lid_at=at, lid_len=q.uniform(10, 600),
                lid_rate=q.choice((.002, .005, .01, .02, .05)), load_at=q.choice((0, at + 5)), load_c=q.uniform(5, 25))
        assert not r.found and not records(), (i, r.log); n += 1
    return f'{n} runs, none taken for a cutout'

def t_no_false_alarm_fan():
    """The fan stops for 1 to 28 s and comes back (from 30 s on the dryer stops the chamber): not a cutout."""
    q = random.Random(11); n = 0
    for i in range(1000):
        at = q.uniform(60, 6000); forget()
        r = run(q.choice('LR'), q.uniform(5, 32), f=odd(q), hours=2.2, set=q.choice((45, 60, 75, 90, 100)), seed=i, noise=q.choice((0, .15, .4)), fan_off_at=at, fan_len=q.uniform(1, 28))
        assert not r.found and not records() and not r.stop, (i, at, r.log); n += 1
    return f'{n} runs, none taken for a cutout'

def t_interrupted():
    """Power cut, key, other chamber started, target changed, timer: the chamber ends up off and what was found is kept."""
    q = random.Random(4); n = 0
    for i in range(300):
        s = q.choice('LR'); c = 'LR'.index(s); forget(); a = dict(kind=1, trip=140, back=30, seed=i)
        if i % 3: run(s, hours=1, **a)                       # limits known from an earlier run
        old = records()[-1][2 * c:2 * c + 2] if records() else (130, 130)
        how = q.choice(('cut_at', 'key_at', 'other_at', 'temp_at')); t = q.uniform(5, 3500); r = run(s, test=1, **{how: t}, **a)
        new = records()[-1] if records() else (130,) * 4 + (0,) * 4
        assert all(x <= y for x, y in zip(new[2 * c:2 * c + 2], old)) and new[2 * c] <= new[2 * c + 1] and not new[4 + c], (how, old, new)
        if how != 'cut_at':
            assert not r.heating and end(r) == {'key_at': 3, 'temp_at': 3, 'other_at': 6}[how] and r.endt <= t + .3, (how, r.log, r.endt, t)
            assert (r.a, r.b) == tuple(new[2 * c:2 * c + 2]), (r.a, r.b, new)
        z = run(s, hours=.002); assert (z.a, z.b) == tuple(new[2 * c:2 * c + 2]); n += 1       # after the next power-up
    return f'{n} interrupted tests, limits never lost and never raised'

def t_faults_during_the_test():
    out = []
    for s in 'LR':
        for trip in (0, 140):
            a = dict(test=1, kind=int(trip > 0), trip=trip, back=35)
            for name, kw, stops, latest in (('fan off', dict(fan_off_at=1200), (4,), 35), ('lid open', dict(lid_at=1200, lid_len=5000), (1,), 300),
                                            ('sensor stuck at 60', dict(stuck_at=1200, stuck_c=60), (2,), 700), ('stuck at 100', dict(stuck_at=1200, stuck_c=100), (2,), 700),
                                            ('stuck at 118', dict(stuck_at=1500, stuck_c=118), (2,), 700), ('stuck at 125', dict(stuck_at=2100, stuck_c=125), (2,), 700)):
                for noise in (0, .15):
                    forget(); r = run(s, noise=noise, **kw, **a); t = r.endt - next(v for k, v in kw.items() if k.endswith('_at'))
                    if name == 'stuck at 125' and r.stop == 0: assert not r.heating and r.maxtn < 133, r.log; out.append(f'{s} {name}, cutouts {bool(trip)}: ends unfinished'); continue
                    assert r.stop in stops and t <= latest and r.maxtn < 136 and end(r) == 5, (s, trip, name, r.stop, t, r.maxtn, r.log)
                    if noise: out.append(f'{s} {name}{" + cutouts" if trip else ""}: {t:.0f} s, heater {r.maxtn:.0f} C')
    return '; '.join(out)

def t_too_warm(): 
    for st, ok in ((49, 0), (51, 17), (80, 17)): forget(); r = run(start=st, test=1, hours=.01); assert r.answer == ok and bool(r.heating) == (ok == 0), (st, r.answer)
    return 'starts under 50 C only'

def t_practice():
    for s in 'LR':
        c = 'LR'.index(s); forget(); r = run(s, hours=1.5, practice_at=2400); assert r.found == 1 and records()[-1][2 * c + 1] < 130, r.log
        r = run(s, test=1); assert end(r) == 1 and records()[-1][2 * c:2 * c + 2] == (130, 130), 'the next test finds the full limit again'
    return 'found, saved, and a test afterwards sets the normal limit again'

def t_flash():
    """The record: calibration points on the same page, full page, power lost at every single write, rubbish on the page."""
    q = random.Random(2); pts = bytes(q.getrandbits(8) for _ in range(204)); a = dict(kind=2, trip=112, back=12, hours=.6)
    def fill(n, last=(120, 125, 110, 115, 1, 0, 100, 0)):
        p = bytearray(pts + b'\xff' * (2048 - 204))
        for k in range(n):
            r = b'HTL1' + bytes(last if k == n - 1 else (130, 130, 130, 130, 0, 0, 0, 0)); p[0x400 + 16 * k:0x410 + 16 * k] = r + struct.pack('<I', crc(r))
        return bytes(p)
    n = 0           # a full page (after 64 saves) is erased and written again: power lost in those few ms loses points or limits, as during a calibration save
    for have in (0, 1, 5, 63, 64):
        page(fill(have)); r = run('L', **a); assert r.found >= 1 and page()[:204] == pts, have          # points kept, also when the page is rewritten
        assert records()[-1][0] < 120 and (not have or records()[-1][2:4] == (110, 115)), records()[-1:]
        ok = {(120, 125) if have else (130, 130)} | {divmod(l[6], 1000) for _, l in r.log if l[2] == 12}; full = run('L', hours=.002); assert (full.a, full.b) == records()[-1][:2]
        for w in range(0, 80 if have > 62 else 6):                 # power lost after w writes
            page(fill(have)); run('L', writes=w, **a); p = page(); z = run('L', hours=.002); n += 1
            assert OWN(z), (z.a, z.b)
            if have < 63: assert p[:204] == pts and (z.a, z.b) in ok, (have, w, z.a, z.b, ok)
    for k in range(400):                                                # rubbish: never a limit out of range, never a crash
        p = bytearray(fill(q.randrange(1, 65)))
        for _ in range(q.choice((1, 3, 200))): p[q.randrange(0x400, 0x800)] = q.getrandbits(8)
        page(p); z = run('L', hours=.002); assert OWN(z), (z.a, z.b)
    for lim in ((90, 95), (131, 131), (120, 110), (0, 0), (255, 255)):  # a valid checksum over impossible limits
        page(fill(1, lim + (130, 130, 0, 0, 0, 0))); z = run('L', hours=.002); assert (z.a, z.b) == (130, 130), (lim, z.a, z.b)
    page(fill(3)); r = run('L', hours=.05, erase_at=60); assert records()[-1][:4] == (120, 125, 110, 115), records()      # a calibration save erases the page
    page(b'\0' * 2048); run('L', **a); assert records(), 'page of zeros'
    return f'{n} power cuts while saving, 400 damaged pages'
def OWN(z): return 100 <= z.a <= z.b <= 130

TESTS = [k for k in list(globals()) if k.startswith('t_')]
if __name__ == '__main__':
    import traceback; bad = 0
    for k in sys.argv[1:] or TESTS:
        t = time.time()
        try: m = globals()[k](); print('PASS', k, '%.0fs' % (time.time() - t), m, flush=True)
        except Exception: bad += 1; print('FAIL', k); traceback.print_exc()
    sys.exit(bad)
