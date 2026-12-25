# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Safety stops and heater limit test over long runs, on the PC (Linux, gcc): the dryer's own C source
(firmware/guard/guard_fw.c and firmware/cc2/) compiled for the PC with the dryer's registers mapped at their real
addresses, driving plant.FittedChamber (or RealChamber: PLANT=real16) in real dryer time. Hours of dryer time take seconds, so slow
cases (warm-ups, holds, lids, weak heaters, other rooms) can be tried by the dozen.
test_stops.py runs the whole firmware in the emulator.   python test_stops_sim.py [test names]"""
import ctypes, itertools, mmap, os, struct, shutil, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import percal, cc2_build as cb2, guard_build as gb
from plant import FittedChamber, RealChamber

def _load():
    so = os.path.join(tempfile.mkdtemp(prefix='fp-guard-'), 'libguard.so')      # its own copy: tests may run side by side
    subprocess.run(['gcc', '-O2', '-w', '-DGUARD_HOST', '-ffp-contract=off', '-fsingle-precision-constant', '-fPIC', '-shared',
                    'guard_fw.c', '-o', so], cwd=os.path.join(HERE, '..', 'firmware', 'guard'), check=True)
    libc = ctypes.CDLL(None, use_errno=True); libc.mmap.restype = ctypes.c_void_p
    libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t] + [ctypes.c_int] * 3 + [ctypes.c_long]
    for a, n in ((0x20000000, 0x3000), (0x40010000, 0x4000), (0x08000000, 0x20000)):
        assert libc.mmap(a, n, 7, mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS | 0x100000, -1, 0) == a, 'address in use'   # MAP_FIXED_NOREPLACE
    ctypes.memmove(0x08001119, b'\xc3', 1)               # the factory's "save settings" call: does nothing here
    lib = ctypes.CDLL(so); shutil.rmtree(os.path.dirname(so)); lib.host_own.restype = ctypes.c_float; return lib

class Mem:
    """The dryer's memory at its real addresses."""
    def w(s, a, fmt, v): ctypes.memmove(a, struct.pack('<' + fmt, v), struct.calcsize(fmt))
    def r(s, a, fmt): return struct.unpack('<' + fmt, ctypes.string_at(a, struct.calcsize(fmt)))[0]

OLD = os.environ.get('PLANT') == 'real16'       # the simpler chamber (one 12-16 run) instead of the one fitted to 7 runs
G = M = CC = None
def setup():
    global G, M, CC
    if G is None: G, M, CC = _load(), Mem(), cb2.host_lib()

def heat(p, X=(0, .1, .2, .25, .3, .37, .45, 1), Y=(0, .05, .14, .28, .48, .70, .88, 1)):
    """Share of full heat at power p, as fitted to the developer's real runs (12-19 to 12-21)."""
    for i in range(1, len(X)):
        if p <= X[i]: return Y[i - 1] + (p - X[i - 1]) * (Y[i] - Y[i - 1]) / (X[i] - X[i - 1])
    return 1.0

class Dryer:
    """Both chambers: fan outputs, heater outputs, sensors, Convection Cooking 2 every 2 s, safety stops every 100 ms."""
    def __init__(s, start=25.0, amb=22.0, cal=True, **kw):
        setup()
        for a, n in ((0x20000000, 0x3000), (0x40010000, 0x4000)): ctypes.memset(a, 0, n)
        ctypes.memset(0x0801F000, 0xFF, 2048)               # no calibration points, no heater limits found yet
        M.w(0x40013800, 'I', 0xC0); M.w(0x080010AC, 'B', 100); M.w(0x20000534, 'B', 6)
        s.ms = 3000; s.log = []; s.tx = b''; s.t = [0, 0]; s.pk = [0.0, 0.0]; s.air_f = [None, None]; s.ntc_f = [None, None]; s.fan_dead = [False, False]
        v = percal.read_values(); s.cal = [(v['left_scale'], v['left_offset']), (v['right_scale'], v['right_offset'])]
        s.ch = []; s.cc = []
        for c in (0, 1):
            if OLD: x = RealChamber(amb, **{k: RealChamber.FIT[k] * f for k, f in kw.items()}); x.air = x.sens = x.heater = x.e = start
            else: x = FittedChamber('LR'[c], amb, start, **{{'Ke': 'g', 'La': 'Lm', 'delay': 'd'}.get(k, k): f for k, f in kw.items()}).calibrated(*s.cal[c])
            s.ch.append(x); s.cc.append(cb2.Ref(CC))
            M.w(0x20000748 + 5 + 5 * c, 'B', 4); M.w(0x20000174 + 4 * c, 'I', 0x20002800 + 0x80 * c)      # where the calibrated reading is
    def reading(s, c): k, o = s.cal[c]; return k * (s.raw(c) + 50) - o
    def raw(s, c): return s.air_f[c]() if s.air_f[c] else s.ch[c].reading()
    def ntc(s, c): return s.ntc_f[c]() if s.ntc_f[c] else s.ch[c].heater
    def g(s, c, off, fmt='B'): return M.r(gb.RAM + gb.C0 + gb.STRIDE * c + off, fmt)
    def why(s, c): return s.g(c, gb.C_STOP)
    def tgt(s, c): return M.r(0x20000550 + c, 'B')
    def start(s, c, t):
        s.t[c] = t; M.w(0x20000550 + c, 'B', t); M.w(0x40010C0C, 'I', M.r(0x40010C0C, 'I') | 1 << c); M.w(0x20000562 + c, 'B', 0)
    def stop(s, c): M.w(0x20000550 + c, 'B', 0); s.set_pwm(c, 0)
    def limit(s, c, v):
        s.run(1); s._limit(c, v); s.run(1); assert s.lim(c) == v, 'limit not taken'
    def _limit(s, c, v): M.w(gb.RAM + gb.C0 + gb.STRIDE * c + gb.C_LIM, 'B', v)
    def set_pwm(s, c, d): G.guard_pwm(c, d)
    def run(s, secs, each=None):
        for _ in range(int(secs * 10)):
            s.ms += 100; M.w(0x20000020, 'I', s.ms)
            for c in (0, 1):
                x = s.ch[c]; u = M.r(0x40012C38 + 4 * c, 'I') / 800; x.duty = heat(u) if OLD else u; x.step(0.1); s.pk[c] = max(s.pk[c], x.heater)
                M.w(0x200001CE + 2 * c, 'h', int(round(s.ntc(c) * 10)))
                r = min(0xFFFFF, max(0, int((s.raw(c) + 50) / 200 * (1 << 20)))); a = 0x200000CE if c else 0x20000046
                M.w(a, 'B', r >> 16); M.w(a + 1, 'B', r >> 8 & 255); M.w(a + 2, 'B', r & 255)
                M.w(0x20002860 + 0x80 * c, 'i', int(s.reading(c) * 10))
                if s.fan_dead[c]: M.w(0x40010C0C, 'I', M.r(0x40010C0C, 'I') & ~(1 << c))
                if s.ms % 2000 == 100 * c and s.tgt(c):
                    if M.r(0x40010C0C, 'I') >> c & 1:
                        s.set_pwm(c, s.cc[c].update(int(s.reading(c) * 10), int(round(s.ntc(c) * 10)), s.tgt(c) - 2, s.ms, M.r(0x200005BC + 4 * c, 'I'), s.lim(c), G.host_own(c)))
                    else: s.set_pwm(c, 0); s.cc[c].mine = 0xFFFFFFFF
            G.guard_tick()
            b = M.r(0x40010C10, 'I'); M.w(0x40010C0C, 'I', M.r(0x40010C0C, 'I') | b & 3); M.w(0x40010C10, 'I', 0)
            t = ctypes.string_at(gb.RAM + 16 + 2 * gb.STRIDE + 20, 72).split(b'\r')[0]
            if t != s.tx and t[:1] == b'$': s.tx = t; s.log.append(t.decode())
            if each: each(s)
    def lim(s, c): v = s.g(c, gb.C_LIM); return v if gb.LIM_LO <= v <= gb.LIM_HI else 0
    def stops(s): return [s.why(0), s.why(1)]

def clean(d, info):
    assert d.stops() == [0, 0] and not d.log, (info, d.stops(), d.log); return info

ROOMS = [(22.0, 25.0), (5.0, 5.0), (35.0, 35.0)]
def t_no_false_stop_warmup_and_hold():
    """45 to 100 C, three rooms, 2 hours each, both chambers together."""
    n = 0
    for (amb, st), t in itertools.product(ROOMS, (45, 60, 75, 90, 100)):
        d = Dryer(st, amb); d.start(0, t); d.start(1, t); d.run(7200); clean(d, (amb, t)); n += 1
    return f'{n} two-hour runs, no stop'

def t_no_false_stop_other_dryers():
    """Heaters, heat loss and sensors 25-40 % away from the developer's dryer."""
    n = 0
    for kw in (dict(Ke=.75), dict(Ke=1.2), dict(La=1.6), dict(La=.6), dict(Be=1.4), dict(Be=.7), dict(Ka=.7), dict(Ka=1.4),
               dict(tau=2.0), dict(tauN=3.0), dict(w=.3), dict(Ke=.7, La=1.6, Be=1.3), dict(Ke=.8, tauN=3.0, Be=1.4)):
        for t, st in ((60, 25.0), (100, 25.0), (100, 85.0)):
            d = Dryer(st, 22.0, **kw); d.start(0, t); d.start(1, t); d.run(2700); clean(d, (kw, t, st)); n += 1
    return f'{n} runs of 45 min, no stop'

def t_restarts_and_setting_changes():
    import random
    n = 0
    for seed in range(12):
        r = random.Random(seed); d = Dryer(r.choice((22.0, 60.0, 85.0)))
        for _ in range(40):
            c = r.randrange(2); k = r.random()
            if k < .3: d.stop(c)
            else: d.start(c, r.choice((45, 50, 60, 80, 90, 100)))
            d.run(r.choice((2, 5, 20, 60, 180, 400)))
        clean(d, seed); n += 40
    return f'{n} random starts, stops and setting changes, no stop'

def _lid(secs, t, rate):
    """Lid open: the air sensor loses rate x (sensor - room) every second on top of the normal loss."""
    d = Dryer(70.0 if t > 80 else 45.0); d.start(0, t); d.run(60)
    x = d.ch[0]
    def leak(s): x.air -= .1 * rate * (x.air - x.amb); x.sens -= .1 * rate * (x.sens - x.amb)
    d.run(secs, leak); first = d.why(0); d.run(600); assert not [l for l in d.log if l.split(',')[3] == '11'], d.log; return d.why(0), first
def t_lid_open():
    """Reported, not a pass mark, for how long a lid can stay open; a quick look must never stop it."""
    out = []
    for t in (60, 100):
        for rate in (.002, .01, .03):
            row = [secs for secs in (10, 30, 60, 90, 120, 180, 300) if _lid(secs, t, rate)[0]]
            assert not [s for s in row if s < 90], (t, rate, row); out.append(f"{t} C, loss {rate}: {'stops from %d s' % row[0] if row else 'never stops'}")
    return '; '.join(out)

def t_air_falling():
    """Fan stopped at full power, air sensor cooling as in the 2026-12-21 fan-off run and slower/faster."""
    out = []
    for rate in (.02, .035, .055, .1):
        for c, st in ((0, 35.0), (1, 60.0)):
            d = Dryer(st); d.start(c, 100); d.run(40); s0 = d.raw(c); t0 = d.ms; d.air_f[c] = lambda: max(22.0, s0 - rate * (d.ms - t0) / 1000)
            d.run(300, lambda s: None); x = [l.split(',') for l in d.log]
            if not d.why(c) and 125 < d.pk[c]:       # the heater reached its limit first, so the power is no longer near full
                assert d.pk[c] < 135, d.pk; out.append(f'{rate * 60:.1f} C/min: heater at its limit, {d.pk[c]:.0f} C'); continue
            assert d.why(c) == 1, (rate, c, d.stops(), d.log); out.append(f"{rate * 60:.1f} C/min: {(int(x[0][1]) - t0) / 1000:.0f} s")
            assert not d.why(1 - c)
    return ', '.join(out)

def t_air_flat():
    """Fan stopped at full power, air sensor staying level as in the 2026-12-21 stock-firmware test (0.1 C of noise).
    creep: the heater sensor climbs that many C a second (0.15 in that test); None = it follows the heater, and
    then the heat control may bring the heater to its own limit first, so the power is no longer near full."""
    out = []
    for c, st, t, creep in ((0, 19.6, 45, .15), (1, 19.6, 45, .25), (0, 19.6, 100, .5), (0, 5.0, 60, .25), (0, 45.0, 100, .4),
                            (1, 19.6, 45, None), (1, 19.6, 100, None), (0, 45.0, 100, None)):
        d = Dryer(st); s0 = d.raw(c); t0 = d.ms; d.air_f[c] = lambda: s0 + (.1 if d.ms // 7000 % 3 == 0 else 0)
        if creep: d.ntc_f[c] = lambda: s0 + creep * (d.ms - t0) / 1000
        d.start(c, t); d.run(400); x = [l.split(',') for l in d.log]; at = (int(x[0][1]) - t0) / 1000 if x else None
        assert not d.why(1 - c)
        if creep is None and not x: assert d.pk[c] < min(135, t + 45), (t, d.pk); out.append(f"{st:.0f}->{t} C: heater held at its limit, {d.pk[c]:.0f} C"); continue
        assert d.why(c) in (1, 2) and at <= 140, (st, t, creep, d.stops(), d.log); out.append(f"{st:.0f}->{t} C, sensor {creep}: {gb.STOPS[d.why(c)]} after {at:.0f} s")
    return ', '.join(out)

def t_no_false_stop_slow_warmup():
    """Cold rooms and dryers 25-40 % weaker, set low: the air must never look level while it is under 50 C."""
    n = 0
    for st in (-5.0, 5.0, 20.0):
        for kw in (dict(Ke=.7), dict(La=1.6), dict(Be=.7), dict(Ke=.7, La=1.6, Be=1.3), dict(Ke=.75, tau=2.0, tauN=3.0), dict(w=.3, tau=2.0)):
            for t in (45, 60, 100):
                d = Dryer(st, st, **kw); d.start(0, t); d.start(1, t); d.run(1500); clean(d, (st, kw, t)); n += 1
    return f'{n} runs of 25 min, no stop'

def t_sensor_stuck():
    """Heater sensor loose or frozen at many temperatures, chamber cold or hot: when is it caught, how hot is the heater really?"""
    out = []; worst = 0
    for t, st in ((60, 25.0), (100, 25.0), (60, 45.0), (100, 60.0), (100, 85.0)):
        for v in (15.0, 25.0, 40.0, 46.0, 55.0, 65.0, 80.0, 95.0):
            d = Dryer(st); d.start(0, t); d.run(5); d.ntc_f[0] = lambda v=v: v; d.pk = [0, 0]; t0 = d.ms; peak = [0]
            def each(s): peak[0] = max(peak[0], s.ch[0].e) if not s.why(0) else peak[0]
            d.run(1800, each); s = d.why(0); worst = max(worst, peak[0])
            at = (int(d.log[0].split(',')[1]) - t0) / 1000 if d.log else None
            out.append((t, st, v, s, at, round(peak[0])))
    miss = [o for o in out if not o[3] and o[5] > 150]
    for o in out: print('   set %d from %.0f C, sensor stuck at %.0f: stop %s after %s s, heater really up to %d C' % o)
    assert not miss, miss
    return f'hottest heater before a stop or hold: {worst:.0f} C'

def _ladder(k):
    """The limit test at 90 and 100 C: time to setting-2.5, overshoot, heater peak (simulated, heater k times as strong)."""
    top = 0
    for t in (90, 100):
        for v in (0, 130, 132, 134, 136):
            d = Dryer(25.0, 22.0, Ke=k); d.start(0, t); d.limit(0, v); s = dict(hit=None, over=-99.0)
            def each(x):
                r = x.reading(0) + 2; s['over'] = max(s['over'], r - t)
                if s['hit'] is None and r >= t - 2.5: s['hit'] = x.ms / 1000
            d.run(3600, each); assert d.why(0) in ((0, 3) if v else (0,)) and (s['hit'] or d.why(0)) and s['over'] < 1 and d.pk[0] < (138.5 if v else 135), (t, v, s, d.stops(), d.pk)
            print(f"   heater x{k}, 25 -> {t} C, limit {v or 'normal'}: {(s['hit'] or 0) / 60:.1f} min, over by {s['over']:.2f} C, heater peak {d.pk[0]:.1f} C{', STOPPED at 137 C' if d.why(0) else ''}"); top = max(top, d.pk[0])
    return f'highest heater peak {top:.1f} C'
def t_ladder(): return _ladder(1.0)
def t_ladder_strong_heater(): return _ladder(1.35)

def t_ladder_other_dryers():
    """Limit 136 on dryers unlike the developer's: a 137 C stop is allowed, 140 C (factory E1) is not."""
    n = cut = 0; pk = 0
    for kw in (dict(Ke=1.25), dict(Ke=1.4, Be=.8), dict(tauN=2.0), dict(tauN=3.0, Ke=1.3), dict(delay=2.5), dict(Ka=.6)):
        for t in (90, 100):
            d = Dryer(60.0, 22.0, **kw); d.start(0, t); d.limit(0, 136); d.run(3600); n += 1; cut += d.why(0) == 3; pk = max(pk, d.pk[0])
            assert d.why(0) in (0, 3) and d.pk[0] < 140, (kw, t, d.stops(), d.pk[0])
    return f'{n} runs, {cut} stopped at 137 C, highest heater reading {pk:.1f} C'

TESTS = [k for k in list(globals()) if k.startswith('t_')]
if __name__ == '__main__':
    fails = 0
    for n in (sys.argv[1:] or TESTS):
        t0 = time.time()
        try: info = globals()[n](); print('PASS', n, '%.0fs' % (time.time() - t0), info, flush=True)
        except Exception as e:
            fails += 1; import traceback; traceback.print_exc(limit=3); print('FAIL', n, repr(e)[:700], flush=True)
    print('ALL PASSED' if not fails else f'{fails} FAILED'); sys.exit(1 if fails else 0)
