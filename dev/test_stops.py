# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Safety stops and heater limit test, whole firmware in the emulator (tools/safetystops.py, source firmware/guard/).

python test_stops.py [test names]        Needs DFK_FACTORY (see README.txt).
Every test also runs test_edge.py's guard. "plain" = the per-chamber fallback build, worked by its keys."""
import os, sys, struct, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import mkimg, safetystops, check_backup as cb, guard_build as gb, test_j26cmd as T, test_edge as E
from harness import Board
from j26emu import J26Port
from plant import Plant, RealChamber

PWM = E.PWM; AIR, SENSOR, HOT, FAN = 1, 2, 3, 4
GL = {0x26: 'n', 0x36: 'o', 0xEE: 'A', 0x20: 'i', 0x06: 'r', 0xBC: 'S', 0x9E: 'E', 0x6E: 'H', 0x1E: 't', 0x8E: 'F', 0: ' '}

class Plain(T.Rig):
    """The per-chamber fallback build: no J26 commands, so everything goes through the keys."""
    def cmd(s, *a, **k): raise AssertionError('no J26 commands in this build')

def rig(kind='oscal', start=25.0, amb=22.0, maxc=100):
    r = (T.Rig if kind == 'oscal' else Plain)(mkimg.step4(kind, maxc))
    for c in (r.pl.L, r.pl.R): E.warm(c, start); c.amb = amb
    r.kind = kind; r.g = E.Guard(r)
    if kind != 'oscal': r.g.check = lambda info='': plain_check(r, info)
    return r

def plain_check(r, info):
    """The plain build sends no status line: see that its clock still runs instead."""
    t = r.d.u32(0x20000020); r.run(2000); assert r.d.u32(0x20000020) > t and not r.d.faults and not r.g.bad, (info, r.d.faults, r.g.bad[:8])
    return info + ' | guard clean'

def ch(r, c): return (r.pl.L, r.pl.R)[c]
def sel(r): return 1 if r.d.u8(0x200004CC) else 0
def key(r, c, hold=1300):
    if sel(r) != c: E.hold(r, ('chamber',), 100, 400)
    E.hold(r, ('chamber',), hold, 300)
def start(r, c, t=60, minutes=120):
    if r.kind == 'oscal': assert r.cmd('S', c, t, minutes) == 0
    else:
        r.d.mu.mem_write(0x20000748 + 3 + 5 * c, bytes([t])); key(r, c)
    assert r.tgt(c), 'no start'
def stop_(r, c):
    if r.kind == 'oscal': assert r.cmd('X', c) == 0
    else: key(r, c)
    assert not r.tgt(c), 'no stop'
def G(r, c, off): return r.d.u8(gb.RAM + gb.C0 + gb.STRIDE * c + off)
def why(r, c): return G(r, c, gb.C_STOP)
def pwm(r, c): return r.d.regs.get(PWM[c], 0)
def lines(r):       # the factory's "end left dry mission" has no line end, so a $FPG line can follow on the same line (the logger splits it too)
    return [[int(x) for x in l[l.index('$FPG,') + 5:].split(',')] for l in r.seen if '$FPG,' in l]
def events(r, c): return [l[2] for l in lines(r) if l[1] == c]
def word(r):
    w = set()
    for _ in range(25): r.run(100); w.add(''.join(GL.get(b & 0xFE, '?') for b in r.b.lcd[14:20]).strip())
    return w
def until_stop(r, c, limit, step=1000):
    t = r.d.ms
    while not why(r, c) and r.d.ms - t < limit: r.run(step)
    return (r.d.ms - t) / 1000 if why(r, c) else None
def break_fan(r, c):
    """The fan output pin is forced off, whatever the firmware writes."""
    f = lambda d: setattr(r.g.gpb, 'octl', r.g.gpb.octl & ~(1 << c)); r.d.on_ms.insert(0, f); return f
def no_airflow(r, c, rate=0.05):
    """As on the developer's dryer 2026-12-21 17:02 (fan off, full power): the air sensor cools about 3 C a minute."""
    x = ch(r, c); s0 = x.sens; t0 = r.d.ms
    r.d.on_ms.append(lambda d: setattr((d.sensL, d.sensR)[c], 'temp_c', max(x.amb, s0 - rate * (d.ms - t0) / 1000)))
def stuck(r, c, t):
    r.d.on_ms.append(lambda d: setattr(r.b, ('heatL', 'heatR')[c], t))
def expect(r, c, reason, secs):
    """Chamber c was stopped for that reason: heat off, fan running on, message on the screen, the other one untouched."""
    assert why(r, c) == reason, (why(r, c), reason, lines(r)[-4:])
    r.run(300)
    assert not pwm(r, c) and not r.tgt(c) and reason in events(r, c), (pwm(r, c), r.tgt(c), lines(r)[-3:])
    if sel(r) != c: E.hold(r, ('chamber',), 100, 400)
    w = word(r); assert gb.STOPS[reason] in w and len(w) == 2, w

# ---------------- in and out of the images ----------------
def t_images():
    for k in ('oscal', 'percal'):
        for m in (90, 95, 100):
            i = mkimg.step4(k, m); a = bytes(i); assert safetystops.is_patched(i)
            safetystops.apply(i); assert bytes(i) == a, 'apply twice changed it'
            assert safetystops.without(i) == mkimg.step4(k, m, False), 'strip'
            r = cb.build_mod_from(a); assert r and r[1] == mkimg.FAC and cb.recognized(a), (k, m)
    bad = bytearray(mkimg.step4()); bad[0xD88] ^= 1
    assert not safetystops.is_patched(bad) and cb.build_mod_from(bytes(bad)) is None, 'a damaged image must not pass step 3'
    try: safetystops.apply(bad); raise AssertionError('applied to a damaged image')
    except SystemExit: pass
    return 'both builds, 90/95/100: applied, stripped, step 3 gets the factory image back'

# ---------------- stop 1: fan output off ----------------
def _fan(kind, c):
    r = rig(kind); start(r, c); start(r, 1 - c); r.run(8000); assert pwm(r, c) and pwm(r, 1 - c)
    f = break_fan(r, c); r.run(400); assert not pwm(r, c), 'heat with the fan output off'
    r.run(10000); assert not pwm(r, c) and not why(r, c) and pwm(r, 1 - c)
    r.d.on_ms.remove(f); r.g.gpb.octl |= 1 << c; r.run(3000); assert pwm(r, c), 'heat must come back with the fan'
    r.d.on_ms.insert(0, f); s = until_stop(r, c, 40000); assert s and 28 <= s <= 33, s
    expect(r, c, FAN, s); assert r.tgt(1 - c) and pwm(r, 1 - c), 'the other chamber must keep running'
    ev = events(r, c); assert ev[:4] == [5, 6, 5, FAN], ev
    return r.g.check(f"{kind} {'LR'[c]}: heat off at once, back with the fan, stopped after {s:.0f} s")
def t_fan_left(): return _fan('oscal', 0)
def t_fan_right(): return _fan('oscal', 1)
def t_fan_plain(): return _fan('percal', 0)

def _plain_restart(c):
    """The quick-restart fan edge case, in the plain per-chamber build: stop, start again within a few seconds."""
    r = rig('percal'); out = []
    for gap in (50, 800, 1700, 2600, 3300, 4500):
        start(r, c); r.run(3000); stop_(r, c); r.run(gap); start(r, c); r.run(9000)
        assert r.tgt(c) and E.fan(r, c) and pwm(r, c), gap; out.append(gap); stop_(r, c); r.run(7000); assert not E.fan(r, c), 'fan must stop after a normal stop'
    assert not lines(r), lines(r)
    return r.g.check(f"plain {'LR'[c]}: restart {out} ms after a stop, fan stays on")
def t_plain_restart_left(): return _plain_restart(0)
def t_plain_restart_right(): return _plain_restart(1)

# ---------------- stop 2: air cooling at full power ----------------
def _air(kind, c):
    r = rig(kind, start=45.0); start(r, c, 100); r.run(20000); no_airflow(r, c)
    s = until_stop(r, c, 260000); assert s and s <= 200, s
    expect(r, c, AIR, s); return r.g.check(f"{kind} {'LR'[c]}: stopped {s:.0f} s after the air began to cool")
def t_air_left(): return _air('oscal', 0)
def t_air_right(): return _air('oscal', 1)
def t_air_plain(): return _air('percal', 0)

def _flat(kind, c):
    """As on the developer's dryer 2026-12-21 20:28 (stock firmware, fan off, cold chamber): air level, heater sensor creeping up 0.15 C a second."""
    r = rig(kind, start=20.0); x = ch(r, c); s0 = x.sens; start(r, c, 45); t0 = r.d.ms
    r.d.on_ms.append(lambda d: (setattr((d.sensL, d.sensR)[c], 'temp_c', s0), setattr(r.b, ('heatL', 'heatR')[c], 20 + .25 * (d.ms - t0) / 1000)))
    s = until_stop(r, c, 200000); assert s and s <= 140, s; assert why(r, c) in (AIR, SENSOR); r.g.bad.clear(); expect(r, c, why(r, c), s)
    return f"{kind} {'LR'[c]}: stopped after {s:.0f} s, reason {why(r, c)}"
def t_flat_left(): return _flat('oscal', 0)
def t_flat_right_plain(): return _flat('percal', 1)

def _stuck(kind, c, t):
    """Heater sensor off its heater: stays at t while the heater really works."""
    r = rig(kind, start=t if t < 45 else 45.0); start(r, c, 100); stuck(r, c, t); s = until_stop(r, c, 150000); real = ch(r, c).e
    assert s and s <= 100, s; r.g.bad.clear()
    expect(r, c, SENSOR, s); assert real < 160, real
    return f"{kind} sensor stuck at {t} C: stopped after {s:.0f} s, heater really at {real:.0f} C"
def t_stuck_25(): return _stuck('oscal', 0, 25.0)
def t_stuck_46(): return _stuck('oscal', 1, 46.0)
def t_stuck_50_plain(): return _stuck('percal', 0, 50.0)
def t_stuck_while_running():
    """The sensor freezes at 60 C with the chamber already warm (the factory's own check never sees this one)."""
    r = rig(start=70.0); start(r, 0, 100); r.run(15000); stuck(r, 0, 60.0); s = until_stop(r, 0, 150000); real = ch(r, 0).e
    assert s and real < 200, (s, real); r.g.bad.clear(); expect(r, 0, SENSOR, s); return f"stopped after {s:.0f} s, heater really at {real:.0f} C"

def saved(img, v, half_hours=4):
    """img with both chambers' saved setting at v C, good checksum."""
    img = bytearray(img); rec = bytes([0] + [0, 50, v, 1, half_hours] * 2 + [0])
    img[0x1F800:0x1F810] = rec + struct.pack('<I', cb.settings_crc(rec)); return img
def _saved(kind, cases):
    """A setting saved above this build's heat level: the chamber runs at the heat level, never above it."""
    out = []
    for m, v in cases:
        r = (T.Rig if kind == 'oscal' else Plain)(saved(mkimg.step4(kind, m), v)); r.kind = kind; r.g = E.Guard(r); hi = [0]
        r.d.on_ms.append(lambda d: hi.__setitem__(0, max(hi[0], r.tgt(0), r.d.u8(0x200001C4))))
        E.hold(r, ('chamber',), 1300, 6000); want = min(m, v)
        assert pwm(r, 0) and r.tgt(0) == want and r.d.u8(0x2000055E) == want and hi[0] == want, (m, v, r.tgt(0), hi, r.d.u8(0x2000055E))
        E.hold(r, ('chamber',), 1300, 1500); r.d.keys.held = {'chamber'}; r.run(100); r.d.keys.held = set(); r.run(1500)     # left off, then the other chamber
        E.hold(r, ('chamber',), 1300, 6000); assert r.tgt(1) == want and r.d.u8(0x20000560) == want and r.d.u8(0x20000750) == want, (m, v, 'right', r.tgt(1), r.d.u8(0x20000560), r.d.u8(0x200004CC))
        out.append(f'level {m}, saved {v} -> {want}')
    return kind + ': ' + ', '.join(out)
def t_saved_setting_above_level(): return _saved('oscal', ((90, 100), (95, 100), (90, 95), (100, 100), (90, 60)))
def t_saved_setting_damaged(): return _saved('oscal', ((90, 250), (100, 101), (100, 250)))
def t_saved_setting_fahrenheit():
    """A record still in Fahrenheit (factory choice; step 4 converts it, this is for one that slipped through)."""
    out = []
    for m, f, want in ((90, 212, 90), (100, 212, 100), (100, 176, 80), (90, 140, 60)):
        img = saved(mkimg.step4('oscal', m), f); rec = bytearray(img[0x1F800:0x1F80C]); rec[0] = 1
        img[0x1F800:0x1F810] = bytes(rec) + struct.pack('<I', cb.settings_crc(bytes(rec)))
        r = T.Rig(img); E.hold(r, ('chamber',), 1300, 4000); got = r.tgt(0); assert got == want and r.d.u8(0x2000074B) == min(f, m * 9 // 5 + 32), (m, f, got, r.d.u8(0x2000074B))
        out.append(f'level {m}, saved {f} F -> {got} C')
    return ', '.join(out)
def t_saved_setting_plain(): return _saved('percal', ((90, 100), (95, 100), (100, 250)))

# ---------------- after a stop ----------------
def _stopped(img_auto=False):
    r = rig() if not img_auto else None
    if img_auto:
        img = E.auto_image(); r = T.Rig(img)
        for c in (r.pl.L, r.pl.R): E.warm(c, 25.0)
        r.kind = 'oscal'; r.g = E.Guard(r)
    start(r, 0, 60); r.run(5000); f = break_fan(r, 0); assert until_stop(r, 0, 40000); r.d.on_ms.remove(f); r.run(500); return r

def t_runon_and_message():
    r = _stopped(); assert E.fan(r, 0); t = r.d.ms
    while E.fan(r, 0) and r.d.ms - t < 130000: r.run(1000)
    on = (r.d.ms - t) / 1000; assert 110 <= on <= 125, on
    assert r.cmd('S', 0, 60, 60) == 15 and not r.tgt(0), 'J26 start must be refused while the message shows'
    assert r.cmd('S', 1, 60, 60) == 0; assert r.cmd('Q') == 0 and T.ack(r)[8:] == [4, 0, 0, 0], T.ack(r)
    key(r, 0, 100); assert not why(r, 0) and not r.tgt(0) and events(r, 0)[-1] == 7
    key(r, 0); assert r.tgt(0), 'a new long press starts it again'; r.run(6000); assert pwm(r, 0)
    return r.g.check(f'fan ran on {on:.0f} s; J26 start refused; a press clears the message, the next one starts')

def t_long_press_only_clears():
    r = _stopped(); assert sel(r) == 0
    E.hold(r, ('chamber',), 1500, 500); assert not why(r, 0), 'not cleared'; a = r.tgt(0)
    assert not a, 'the press that clears the message must not also start the heat'
    return r.g.check('a long press on the message only clears it')

def t_j26_stop_clears():
    r = _stopped(); assert r.cmd('X', 0) == 0 and not why(r, 0); assert r.cmd('S', 0, 60, 60) == 0; r.run(6000); assert pwm(r, 0)
    return r.g.check('J26 stop clears it, then a start works')

def t_anneal_ends_with_stop():
    """A safety stop during an anneal ends the anneal: nothing heats again, not even once the message is cleared."""
    r = rig(start=30.0); E.anneal(r); r.run(6000); f = break_fan(r, 0); assert until_stop(r, 0, 40000); r.d.on_ms.remove(f); r.run(3000)
    ph = E.phase(r); n = r.g.heat_ms[0]; key(r, 0, 100); assert not why(r, 0); r.run(70000)
    assert E.phase(r) == 0 and not r.tgt(0) and r.g.heat_ms[0] == n, (ph, E.phase(r), r.tgt(0), r.g.heat_ms[0] - n)
    start(r, 0, 60); r.run(6000); assert pwm(r, 0); return r.g.check(f'anneal stage right after the stop: {ph}; stayed off; a normal start works')

def t_auto_blocked():
    """AUTO with humid air must not start a chamber again after a safety stop."""
    r = _stopped(True); r.d.sensL.rh = 85; r.d.sensR.rh = 85; r.run(60000)
    assert not r.tgt(0) and why(r, 0), 'AUTO restarted it'; other = r.tgt(1)
    key(r, 0, 100); r.run(75000); assert r.tgt(0), 'AUTO should work again once the message is cleared'
    return r.g.check(f'stopped chamber stayed off for 60 s of 85 % humidity (other chamber on AUTO: {other} C)')

# ---------------- no false stops ----------------
def _clean(kind, t, secs, st=25.0, **kw):
    r = rig(kind, start=st, amb=kw.get('amb', 22.0))
    for c in (0, 1):
        for k in ('Ke', 'La'):
            if k in kw: ch(r, c).p[k] *= kw[k]
    start(r, 0, t); start(r, 1, t); r.run(secs * 1000)
    assert not lines(r) and r.tgt(0) and r.tgt(1), (lines(r), r.tgt(0), r.tgt(1), why(r, 0), why(r, 1))
    return r.g.check(f"{kind} {t} C from {st:.0f} C for {secs} s {kw or ''}: air {ch(r, 0).air:.0f} C, no stop")
def t_clean_45(): return _clean('oscal', 45, 500)
def t_clean_60(): return _clean('oscal', 60, 700)
def t_clean_100(): return _clean('oscal', 100, 900)
def t_clean_100_top(): return _clean('oscal', 100, 700, 88.0)
def t_clean_plain_100(): return _clean('percal', 100, 700)
def t_clean_cold_room(): return _clean('oscal', 100, 700, 5.0, amb=5.0)
def t_clean_weak_heater(): return _clean('oscal', 100, 700, 25.0, Ke=0.75, La=1.5)

def t_lid():
    """Lid opened for 20 s and for 60 s in a 100 C warm-up and closed again: no stop."""
    r = rig(start=70.0); start(r, 0, 100); r.run(30000)
    for secs in (20, 60):
        for _ in range(secs // 10): ch(r, 0).open_lid(4.0, 3.0); r.run(10000)
        r.run(120000)
    assert not lines(r) and r.tgt(0), lines(r); return r.g.check('lid open 20 s, then 60 s: kept running')

def t_setting_down_and_up():
    """Air falls because the setting went down, then full power again: no stop."""
    r = rig(start=90.0); start(r, 0, 100); r.run(20000); r.cmd('T', 0, 60); r.run(150000); r.cmd('T', 0, 100); r.run(150000)
    assert not lines(r) and r.tgt(0), lines(r); return r.g.check('100 -> 60 -> 100 C')

def t_calibration_no_effect():
    """A calibration change moves the shown reading, not the sensor: no stop."""
    r = rig(start=60.0); start(r, 0, 100); r.run(60000)
    for p in (640, 700, 660): r.cmd('C', 0, p); r.run(45000)
    assert not lines(r) and r.tgt(0), lines(r); return r.g.check('/cal moved the reading 3 times')

# ---------------- heater limit test ----------------
def lim(r, c): return G(r, c, gb.C_LIM)
def t_limit_refusals():
    r = rig(start=60.0); assert r.cmd('E', 0, 134) == 7 or not lim(r, 0), 'chamber not running'
    codes = {'off': T.ack(r)[0]}
    start(r, 0, 89); codes['89 C'] = r.cmd('E', 0, 134); assert codes['89 C'] == 16
    assert r.cmd('T', 0, 90) == 0
    for v in (1, 100, 129, 137, 140, 255, 256 + 134, 65536 + 134, 2**32 + 134, -1, -122, 10**12): 
        codes[v] = r.cmd('E', 0, v); assert codes[v] and not lim(r, 0), (v, codes[v])
    for v in range(130, 137): assert r.cmd('E', 0, v) == 0 and lim(r, 0) == v and not lim(r, 1), v
    assert r.cmd('E', 1, 134) and not lim(r, 1), 'other chamber is off'
    assert r.cmd('E', 0, 0) == 0 and not lim(r, 0)
    return r.g.check(f'answers {codes}')

def t_limit_goes_away():
    r = rig(start=80.0); out = []
    def on(): start(r, 0, 100); assert r.cmd('E', 0, 136) == 0; r.run(500); assert lim(r, 0) == 136
    def gone(w): r.run(500); assert not lim(r, 0), w; assert lines(r)[-1][2] == 8 and lines(r)[-1][6] == 0, (w, lines(r)[-1]); out.append(w)
    on(); stop_(r, 0); gone('stop'); on(); r.cmd('T', 0, 89); gone('setting 89'); stop_(r, 0)
    on(); r.d.mu.mem_write(T.CNT, struct.pack('<I', 2)); r.run(4000); assert not r.tgt(0); gone('timer end')
    on(); key(r, 0); assert not r.tgt(0); gone('stop on the panel')
    on(); q = T.Rig(r.d.flash_image()); assert not G(q, 0, gb.C_LIM) and not q.tgt(0); out.append('restart')
    q.kind = 'oscal'; assert q.cmd('S', 0, 100, 60) == 0; q.run(500); assert not G(q, 0, gb.C_LIM)
    return r.g.check('back to normal after: ' + ', '.join(out))

def t_limit_not_in_anneal():
    r = rig(start=40.0); E.anneal(r); a = r.cmd('E', 0, 134); assert a and not lim(r, 0); return r.g.check(f'refused during an anneal (answer {a})')

def _ladder(v, t, st, secs=600):
    r = rig(start=st); start(r, 0, t); assert r.cmd('E', 0, v) == 0; r.g.bad.clear(); pk = 0; ov = 0; hit = None; t0 = r.d.ms
    for _ in range(secs):
        r.run(1000); pk = max(pk, r.b.heatL); rd = r.d.f32(r.d.u32(0x2000013C) + 0x2C) + 2; ov = max(ov, rd - t)
        if hit is None and rd >= t - 2.5: hit = (r.d.ms - t0) / 1000
    r.g.bad = [b for b in r.g.bad if 'heater sensor' not in b[2]]       # up to 136 C is what this test is for
    assert pk < 137 and not why(r, 0) and r.tgt(0) == t, (pk, why(r, 0))
    return r.g.check(f"limit {v}, {st:.0f} -> {t} C: setting-2.5 after {hit} s, over by {ov:.1f} C, heater peak {pk:.1f} C")
def t_ladder_130(): return _ladder(130, 100, 80.0)
def t_ladder_132(): return _ladder(132, 100, 80.0)
def t_ladder_134(): return _ladder(134, 100, 80.0)
def t_ladder_136(): return _ladder(136, 100, 80.0)
def t_ladder_136_90(): return _ladder(136, 90, 70.0)
def t_ladder_136_from_cold(): return _ladder(136, 100, 25.0, 900)

# ---------------- heater limit map: fixed power (/power) ----------------
def fix(r, c): return G(r, c, gb.C_FIX)
def fixend(r, c): return [l[6] for l in lines(r) if l[1] == c and l[2] == 10]
def t_power_refusals():
    r = rig(start=60.0); codes = {'off': r.cmd('W', 0, 40)}; assert codes['off'] == 6 and not fix(r, 0)
    start(r, 0, 89); codes['89 C'] = r.cmd('W', 0, 40); assert codes['89 C'] == 16 and not fix(r, 0)
    assert r.cmd('T', 0, 100) == 0
    for v in (1, 14, 101, 255, 256 + 40, 65536 + 40, 2**32 + 40, -1, -40, 10**12):
        codes[v] = r.cmd('W', 0, v); assert codes[v] and not fix(r, 0), (v, codes[v])
    for v in (15, 40, 100): assert r.cmd('W', 0, v) == 0 and fix(r, 0) == v and not fix(r, 1), v
    assert r.cmd('W', 1, 40) == 6 and not fix(r, 1) and r.cmd('W', 0, 0) == 0
    r.run(500); assert not fix(r, 0) and fixend(r, 0)[-1] == 5
    return r.g.check(f'answers {codes}')

def t_power_is_exact():
    """The heater gets exactly the power asked for, warm-up and control periods included; the other chamber isn't touched."""
    r = rig(start=70.0); start(r, 0, 100); start(r, 1, 60); r.run(3000); out = []       # the fan output comes on within 2 s
    for v in (100, 20, 45, 33, 15):
        assert r.cmd('W', 0, v) == 0; r.run(300); seen = set()
        for _ in range(80): r.run(100); seen.add(pwm(r, 0)); assert fix(r, 1) == 0
        assert seen == {v * 8}, (v, seen); out.append(v)
    u = pwm(r, 0); assert r.cmd('W', 0, 0) == 0; r.run(4500); assert not fix(r, 0) and r.tgt(0) == 100
    return r.g.check(f'exact at {out} %, then back to normal control at {pwm(r, 0) / 8:.0f} %')

def t_power_goes_away():
    r = rig(start=70.0); out = []
    def on(p=40): start(r, 0, 100); r.run(2500); assert r.cmd('W', 0, p) == 0; r.run(500); assert fix(r, 0) == p and pwm(r, 0) == p * 8
    def gone(w, why_): r.run(500); assert not fix(r, 0) and fixend(r, 0)[-1] == why_, (w, fixend(r, 0)); out.append(w)
    on(); stop_(r, 0); gone('stop', 4); on(); r.cmd('T', 0, 89); gone('setting 89', 4); stop_(r, 0)
    on(); r.d.mu.mem_write(T.CNT, struct.pack('<I', 2)); r.run(4000); assert not r.tgt(0); gone('timer end', 4)
    on(); key(r, 0); assert not r.tgt(0); gone('stop on the panel', 4)
    on(); t = r.d.ms
    while fix(r, 0): r.run(100); assert r.d.ms - t < 65000
    gone('laptop quiet for %.0f s' % ((r.d.ms - t) / 1000), 3); assert r.d.ms - t > 55000 and r.tgt(0); stop_(r, 0)
    on(); q = T.Rig(r.d.flash_image()); assert not fix(q, 0) and not q.tgt(0); out.append('restart')
    return r.g.check('back to normal after: ' + ', '.join(out))

def t_power_ends_at_135():
    """Heater pushed past 135 C with the fixed power on: heat off at once, chamber keeps running, no E1."""
    r = rig(start=80.0); start(r, 0, 100); assert r.cmd('W', 0, 45) == 0; r.run(1000); x = ch(r, 0); x.e = x.heater = 134.0
    add = lambda d: (setattr(x, 'e', x.e + 0.0004), setattr(x, 'heater', x.e)); r.d.on_ms.append(add); t = r.d.ms
    while fix(r, 0): r.run(100); assert r.d.ms - t < 8000, 'still on'
    r.d.on_ms.remove(add); h = r.b.heatL; r.run(2500); assert fixend(r, 0) == [1] and h < 136 and r.tgt(0) and not why(r, 0) and pwm(r, 0) < 240, (h, pwm(r, 0))
    r.g.bad = [b for b in r.g.bad if 'heater sensor' not in b[2]]
    return r.g.check(f'fixed power ended at {h:.1f} C')

def t_power_fan_off():
    """Fan output off: no heat although 100 % is asked for, then "no FAn"."""
    r = rig(start=60.0); start(r, 0, 100); assert r.cmd('W', 0, 100) == 0; r.run(1000)
    off = lambda d: setattr(r.g.gpb, 'octl', r.g.gpb.octl & ~1); r.d.on_ms.append(off); r.run(300)
    for _ in range(50): r.run(100); assert not pwm(r, 0)
    r.run(27000); assert why(r, 0) == FAN and not r.tgt(0) and not fix(r, 0); r.d.on_ms.remove(off); r.g.bad.clear()
    assert r.cmd('W', 0, 40) == 6
    return 'heat off at once, chamber stopped after 30 s'

def t_power_not_in_anneal():
    r = rig(start=40.0); E.anneal(r); a = r.cmd('W', 0, 40); assert a and not fix(r, 0); return r.g.check(f'refused during an anneal (answer {a})')

def t_limit_cut_137():
    """Heater forced past 137 C in a limit test: stopped before the factory's 140 C, no E1, the other chamber runs on."""
    r = rig(start=80.0); start(r, 0, 100); start(r, 1, 60); assert r.cmd('E', 0, 136) == 0; r.run(5000)
    x = ch(r, 0); x.e = x.heater = 136.0; add = lambda d: (setattr(x, 'e', x.e + 0.0006), setattr(x, 'heater', x.e)); r.d.on_ms.append(add); pk = 0
    while not why(r, 0): r.run(100); pk = max(pk, r.b.heatL); assert pk < 139.5, 'not stopped'
    r.d.on_ms.remove(add); E.warm(x, 80.0); expect(r, 0, HOT, 0); assert not r.d.u32(T.FAULT) and r.tgt(1), r.d.u32(T.FAULT)
    r.g.bad = [b for b in r.g.bad if 'heater sensor' not in b[2]]
    return r.g.check(f'stopped at {pk:.1f} C, no E1, right chamber kept running')

def t_no_limit_no_137_stop():
    """Without a test limit the factory's own 140 C cutoff is the one that acts, as before."""
    r = rig(start=80.0); start(r, 0, 100); r.run(3000); x = ch(r, 0); f = lambda d: (setattr(x, 'e', 138.0), setattr(x, 'heater', 138.0)); r.d.on_ms.append(f)
    r.run(8000); assert not why(r, 0) and r.tgt(0) and not pwm(r, 0); r.g.bad.clear(); return 'at 138 C: heat off by the normal limit, chamber not stopped'

TESTS = [k for k in list(globals()) if k.startswith('t_')]
if __name__ == '__main__':
    fails = 0
    for n in (sys.argv[1:] or TESTS):
        t0 = time.time()
        try: info = globals()[n](); print('PASS', n, '%.0fs' % (time.time() - t0), info, flush=True)
        except Exception as e:
            fails += 1; import traceback; traceback.print_exc(limit=4); print('FAIL', n, repr(e)[:900], flush=True)
    print('ALL PASSED' if not fails else f'{fails} FAILED'); sys.exit(1 if fails else 0)
