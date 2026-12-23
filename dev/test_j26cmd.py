# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Emulation tests for J26 commands (tools/j26cmd.py) in the V8.11.dev build.

python test_j26cmd.py [test names]      Needs DFK_FACTORY (see README.txt).
t_start_heat_stop and t_heating_same_as_without run the emulator for several minutes."""
import os, sys, struct, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import mkimg, percal, setmax, steadyheat, uartstat, j26cmd, oscal, safetystops
import check_backup as cb
from harness import Board
from plant import Plant, RealChamber
from j26emu import J26Port

TGT, CNT, FAULT, PAGE = 0x20000550, 0x20000540, 0x20000168, 0x20000534

def image(cmds=True, maxc=100):
    img = bytearray(mkimg.oscal(mkimg.base_from_percal(percal.read_values())))
    uartstat.apply(img)                     # same order as step 4: make_oscal, uartstat, j26cmd, steadyheat, safetystops
    if cmds: j26cmd.apply(img)
    if maxc != 90: setmax.apply(img, maxc)
    steadyheat.apply(img)
    if cmds: safetystops.apply(img)
    return img

class Rig:
    def __init__(s, img=None, plant=True):
        s.b = Board(bytes(img if img is not None else image())); s.d = s.b.d; s.p = J26Port(s.d)
        if plant:   # real-time chamber model (Convection Cooking 2 is built for real dryer timing)
            s.pl = Plant(s.b); s.pl.L = RealChamber(25.0); s.pl.R = RealChamber(25.0)
        s.b.run(3000); s.seen = []; s.seq = 0
    def run(s, ms):
        s.b.run(ms); s.seen += s.p.lines()
    def cmd(s, op, ch=0, temp=0, minutes=0, wait=300):
        s.seq += 1; s.p.send(j26cmd.line(s.seq, op, ch, temp, minutes)); s.run(wait)
        acks = [l for l in s.seen if l.startswith('$FPA,%d,' % s.seq)]
        assert len(acks) == 1, (op, acks, s.seen[-5:])
        return int(acks[0].split(',')[2])
    def raw(s, data, wait=300):
        n = len(s.seen); s.p.send(data); s.run(wait); return [l for l in s.seen[n:] if l.startswith('$FPA')]
    def tgt(s, ch=0): return s.d.u8(TGT + ch)
    def left(s, ch=0): return s.d.u32(CNT + 4 * ch)
    def status(s): return [uartstat.parse(l) for l in s.seen if l.startswith('$FP1')]

def t_ping_and_stock_silent():
    r = Rig(plant=False)
    assert r.cmd('P') == 0
    q = Rig(image(cmds=False), plant=False)
    q.p.send(j26cmd.line(1, 'P')); q.run(500)
    assert not [l for l in q.seen if l.startswith('$FPA')], 'status-line-only build must not answer'

def t_start_heat_stop():
    r = Rig()
    assert r.cmd('S', 0, 100, 90) == 0
    assert r.tgt() == 100 and 90 * 60 - 1 <= r.left() <= 90 * 60, (r.tgt(), r.left())
    r.run(240000)
    st = r.status()[-1]['left']
    assert st['target'] == 100 and st['temp'] > 40, st      # real-time model: ~45 C after 4 min
    assert r.cmd('S', 0, 90, 60) == 5                     # already running
    assert r.cmd('T', 0, 80) == 0 and r.tgt() == 80
    assert r.cmd('M', 0, 0, 30) == 0 and 1795 <= r.left() <= 1800
    assert r.cmd('X', 0) == 0 and r.tgt() == 0
    saved = r.d.u8(0x20000748 + 5) * 1800
    assert r.left() == saved, (r.left(), saved)            # factory stop: time back to the saved setting
    r.run(5000)
    assert r.status()[-1]['left']['power'] == 0
    assert r.cmd('X', 0) == 0                             # stop an idle chamber: OK, nothing done
    assert r.cmd('T', 0, 80) == 6 and r.cmd('M', 0, 0, 30) == 6
    assert not r.d.faults

def t_right_chamber_independent():
    r = Rig()
    assert r.cmd('S', 1, 60, 120) == 0
    assert r.tgt(1) == 60 and r.tgt(0) == 0
    r.run(60000)
    s = r.status()[-1]
    assert s['right']['target'] == 60 and s['left']['target'] == 0 and s['left']['power'] == 0
    assert r.cmd('X', 1) == 0 and r.tgt(1) == 0

def t_limits():
    r = Rig(plant=False)
    assert r.cmd('S', 0, 44, 60) == 3
    assert r.cmd('S', 0, 101, 60) == 3
    assert r.cmd('S', 0, 100, 0) == 4
    assert r.cmd('S', 0, 100, 2881) == 4
    assert r.cmd('S', 2, 60, 60) == 2
    assert r.cmd('W', 0) == 9                             # not a command (Z is now clear points)
    assert r.tgt(0) == 0 and r.tgt(1) == 0
    assert r.cmd('S', 0, 45, 1) == 0 and r.tgt() == 45
    assert r.cmd('T', 0, 101) == 3 and r.tgt() == 45
    assert r.cmd('M', 0, 0, 2881) == 4
    r.cmd('X', 0)
    q = Rig(image(maxc=90), plant=False)                  # heat level 90 build
    assert q.cmd('S', 0, 95, 60) == 3 and q.cmd('S', 0, 90, 60) == 0

def t_bad_lines():
    r = Rig(plant=False)
    good = j26cmd.line(99, 'S', 0, 100, 60)
    bad = good.replace(b'100,60', b'100,61')               # checksum no longer matches
    assert r.raw(bad) == ['$FPA,0,1'] and r.tgt() == 0
    assert r.raw(b'$FPC,5,S,0,100*00\n') == ['$FPA,0,1']
    assert r.raw(b'$XYZ,1,P,0,0,0*00\n') == ['$FPA,0,1']
    assert r.raw(b'$FPC,123456,P,0,0,0*' + b'%02X' % 0 + b'\n') == ['$FPA,0,1']
    assert r.raw(b'$' + b'9' * 200 + b'\n') == []          # too long: ignored
    assert r.raw(b'random noise without a dollar\r\n\x00\xff\xfe') == []
    assert r.raw(b'BOX0: rise now!!\r\n') == []
    assert r.cmd('P') == 0                               # still alive
    assert r.raw(j26cmd.line(42, 'P').lower().replace(b'fpc', b'FPC').replace(b'p,', b'P,')) == ['$FPA,42,0,4']  # lower-case hex ok (ping answers command set 4)

def t_split_and_burst():
    r = Rig(plant=False)
    l = j26cmd.line(500, 'P')
    r.p.send(l[:7]); r.run(150); r.p.send(l[7:]); r.run(300)
    assert '$FPA,500,0,4' in r.seen
    burst = b''.join(j26cmd.line(600 + i, 'P') for i in range(10))   # ~200 bytes at once
    assert len(burst) < 256
    acks = r.raw(burst)
    assert acks == ['$FPA,%d,0,4' % (600 + i) for i in range(10)], acks
    r.p.send(b'x' * 1000); r.run(300)                      # flood: overruns the ring, must not hang
    assert r.cmd('P') == 0

def t_fault_blocks_start():
    r = Rig(plant=False)
    r.b.heatL = 150; r.run(6000)                            # left heater NTC over 140 C -> factory E1
    f = r.d.u16(FAULT); print('   factory fault flags after 150 C heater:', f)
    assert f != 0, 'factory did not flag E1'
    assert r.cmd('S', 1, 60, 60) == 7 and r.tgt(1) == 0
    assert r.cmd('X', 1) == 0                              # stop always works

def t_menu_blocks_start():
    r = Rig(plant=False)
    r.b.press('set', hold=100, gap=200)
    assert r.d.u8(PAGE) != 6
    assert r.cmd('S', 0, 60, 60) == 8 and r.tgt() == 0
    r.run(16000)
    assert r.d.u8(PAGE) == 6
    assert r.cmd('S', 0, 60, 60) == 0

def _anneal(b, preset=0):
    b.press('up', 'down', hold=2000, gap=300); b.press('up', hold=100, gap=300)
    b.press('set', hold=100, gap=300); b.press('set', hold=100, gap=300)
    for _ in range(preset): b.press('up', hold=80, gap=200)
    for _ in range(3): b.press('set', hold=100, gap=300)

def t_anneal_guard():
    r = Rig()
    _anneal(r.b); r.run(2000)
    ph = r.d.u8(0x20001A20)
    assert ph == 2 and r.tgt() != 0, (ph, r.tgt())
    assert r.cmd('T', 0, 60) == 10 and r.cmd('M', 0, 0, 10) == 10 and r.cmd('S', 0, 60, 10) == 5
    assert r.cmd('X', 0) == 0 and r.tgt() == 0
    r.run(500)
    assert r.d.u8(0x20001A20) == 0

def t_panel_still_works():
    r = Rig(plant=False)
    assert r.cmd('S', 0, 70, 60) == 0
    r.b.press('chamber', hold=1600, gap=1500)              # panel long press stops it
    assert r.tgt() == 0
    r.b.press('chamber', hold=1600, gap=1500)              # panel long press starts at the saved setting
    assert r.tgt() == r.d.u8(0x2000055E)
    assert r.cmd('X', 0) == 0 and r.tgt() == 0

def t_self_heal():
    r = Rig(plant=False)
    r.d.regs[0x40020058] = 0                               # something turned the DMA channel off
    r.run(200)
    assert r.cmd('P') == 0

def t_status_line_unchanged():
    r = Rig(plant=False)
    r.run(10000)
    ups = [s['uptime_s'] for s in r.status()]
    assert len(ups) >= 9 and ups[0] < 5 and all(1 <= b - a <= 2 for a, b in zip(ups, ups[1:])), ups   # seconds since power-up (factory ms clock)

def t_layout_and_strip():
    full = image(cmds=True); a = safetystops.without(full); b = image(cmds=False)     # safety stops go on last, come off first
    assert safetystops.is_patched(full) and not safetystops.is_patched(a) and not safetystops.is_patched(b)
    n = bytearray(full); assert cb.normalize(n) and not safetystops.is_patched(n) and not j26cmd.is_patched(n) and not uartstat.is_patched(n)
    assert j26cmd.is_patched(a) and not j26cmd.is_patched(b) and j26cmd.is_ready(b)
    assert bytes(j26cmd.without(a)) == bytes(b)
    o, e = j26cmd.CODE_OFF, j26cmd.CODE_OFF + j26cmd.CODE_AREA
    import steadyheat
    areas = sorted([(oscal.CODE_OFF, 0x880), (oscal.ANN_OFF, len(oscal.ANN)), (uartstat.CODE_OFF, uartstat.CODE_AREA),
                    (j26cmd.OLD_CODE_OFF, j26cmd.OLD_CODE_AREA), (steadyheat.CODE_OFF, steadyheat.CODE_AREA),
                    (o, j26cmd.CODE_AREA), (j26cmd.EXT_OFF, j26cmd.EXT_AREA), (0x1F000, 0x1000)])
    assert all(p + n <= q for (p, n), (q, _) in zip(areas, areas[1:])), [hex(p) for p, _ in areas]
    assert all(x == 0xFF for x in b[o:e])
    assert all(x == 0xFF for x in a[j26cmd.OLD_CODE_OFF:j26cmd.OLD_CODE_OFF + j26cmd.OLD_CODE_AREA]), "old place not blank"
    x = bytearray(a); j26cmd.apply(x); assert bytes(x) == bytes(a), 'apply twice changed it'
    j26cmd.strip(x); assert bytes(x) == bytes(b), "strip didn't restore"
    assert oscal.is_patched(uartstat.without(j26cmd.without(a))), "on-screen code not restored by without()"
    plain = bytearray(mkimg.oscal(mkimg.base_from_percal(percal.read_values())))
    try: j26cmd.apply(plain); raise AssertionError('applied without the status line')
    except SystemExit: pass
    n = bytearray(a); assert cb.normalize(n) and not j26cmd.is_patched(n) and not uartstat.is_patched(n)

def t_heating_same_as_without():
    """A command start heats like a panel start at the same setting and time. The command start's
    burst begins ~2 s sooner (the firmware's own target call runs at once instead of at its next
    update), so compare the hold and the peak, and how far ahead the warm-up runs."""
    def run(remote):
        r = Rig(image(cmds=True))
        if remote:
            r.p.send(j26cmd.line(1, 'S', 0, r.d.u8(0x2000055E), r.d.u8(0x20000748 + 5) * 30))
        else:
            r.d.keys.held = {'chamber'}
        while r.tgt() == 0: r.b.run(10)                     # line both runs up on the moment the run starts
        r.d.keys.held = set()
        T = []
        for _ in range(2400): r.b.run(100); T.append(r.pl.L.air)
        return T, r.tgt(), r.pl.L.max_air
    a, ta, pa = run(True); b, tb, pb = run(False)
    assert ta == tb
    hold = max(abs(x - y) for x, y in zip(a[1200:], b[1200:]))
    first = lambda T, v: next(i for i, x in enumerate(T) if x >= v)
    lead = [(first(b, v) - first(a, v)) / 10 for v in (30, 35, 40)]
    print('   hold difference %.2f C, peak %.2f vs %.2f C, command start ahead by %s s' % (hold, pa, pb, lead))
    assert hold < 0.3 and abs(pa - pb) < 0.3 and all(0 <= x <= 3 for x in lead)


# ---------------- test controls (command set 2) ----------------
import oscal_build as ob
from tools_t import cs, ram_rec, flash_rec, flash_rec_valid, fwT

def ack(r, seq=None):
    seq = r.seq if seq is None else seq
    a = [l for l in r.seen if l.startswith('$FPA,%d,' % seq)]
    assert len(a) == 1, a
    return [int(x) for x in a[0].split(',')[2:]]

def cal_writes(d):
    return [w for w in d.flash_writes if w[0] == 'erase']

def shown(d, ch):          # what the dryer's screen shows for a chamber: reading + 2
    return fwT(d, ch) + 2.0

def calrig(tL=45.0, tR=72.0):
    r = Rig(plant=False)
    r.d.sensL.temp_c, r.d.sensR.temp_c = tL, tR
    r.run(4000)
    return r

def t_ping_says_set4_and_query():
    r = Rig(plant=False)
    assert r.cmd('P') == 0 and ack(r) == [0, 4]
    assert r.cmd('Q') == 0
    assert ack(r) == [0, 4, 100, 0, 6, 0, 0, 0, 0, 0, 0, 0], ack(r)    # set 4, heat level 100, no faults, normal screen, no points, no safety stops, no test limits
    r.d.mu.mem_write(FAULT, struct.pack('<H', 32))          # the E3 lid fault's bit
    assert r.cmd('Q') == 0 and ack(r)[3] == 32

def t_cal_point_matches_probe():
    r = calrig()
    before = shown(r.d, 1)
    assert r.cmd('C', 1, 744, wait=600) == 0                 # probe says 74.4 C
    assert len(cal_writes(r.d)) == 1 and cal_writes(r.d)[0][1] == ob.REC_FL
    r.run(2500)
    assert abs(shown(r.d, 1) - 74.4) < 0.02, (before, shown(r.d, 1))
    rec = ram_rec(r.d)
    assert rec['n'] == (0, 1) and abs(rec['pts'][1][0][0] - 72.0) < 0.01, rec
    img = r.d.flash_image()
    assert flash_rec_valid(img) and flash_rec(img) == rec
    assert r.cmd('K', 1) == 0
    pts = [l for l in r.seen if l.startswith('$FPK,%d,' % r.seq)]
    assert ack(r) == [0, 1] and len(pts) == 1, (pts, ack(r))
    f = [int(x) for x in pts[0].split(',')[2:]]
    assert f[:3] == [1, 0, 720] and abs(f[3] - round(rec['pts'][1][0][1] * 10)) <= 1, f
    assert ram_rec(r.d)['n'][0] == 0                         # left untouched
    b2 = Board(img, 45.0, 72.0); b2.run(6000)                # power cycle: point kept
    assert ram_rec(b2.d)['n'] == (0, 1) and abs(fwT(b2.d, 1) + 2 - 74.4) < 0.02
    assert not r.d.flash_errors and not r.d.faults
    print('   right shown %.2f -> %.2f C (probe 74.4), point %s' % (before, shown(r.d, 1), f))

def t_cal_same_as_onscreen():
    """/cal with the probe at a whole degree = the CAL menu with UP/DOWN to that number: same record."""
    from test_oscal import enter_cal
    a = calrig()
    enter_cal(a.b, 'R')
    for _ in range(3): a.b.press('up', hold=100, gap=300)
    a.b.press('set', hold=100, gap=300); a.run(2500)
    # the menu adds a whole number (3 presses of UP = +3 C); /cal adds probe - shown, to 0.1 C
    c = calrig(); k = 3.0
    probe10 = round((shown(c.d, 1) + k) * 10)
    assert c.cmd('C', 1, probe10, wait=600) == 0
    ra, rc = ram_rec(a.d), ram_rec(c.d)
    assert ra['n'] == rc['n'] == (0, 1)
    (xa, ya), (xc, yc) = ra['pts'][1][0], rc['pts'][1][0]
    assert abs(xa - xc) < 1e-4 and abs(ya - yc) < 0.051, (ra, rc)      # /cal works to 0.1 C
    print('   menu point %.3f/%.3f, /cal point %.3f/%.3f' % (xa, ya, xc, yc))

def t_cal_twice_is_idempotent():
    r = calrig()
    assert r.cmd('C', 1, 744, wait=600) == 0
    p1 = ram_rec(r.d)['pts'][1]
    assert r.cmd('C', 1, 744, wait=600) == 0                 # a resent line changes nothing
    p2 = ram_rec(r.d)['pts'][1]
    assert len(p2) == 1 and abs(p1[0][1] - p2[0][1]) < 0.02, (p1, p2)
    r.d.sensR.temp_c = 90.0; r.run(4000)                     # second point at another temperature
    assert r.cmd('C', 1, 935, wait=600) == 0
    r.run(2500)
    assert ram_rec(r.d)['n'] == (0, 2) and abs(shown(r.d, 1) - 93.5) < 0.02
    r.d.sensR.temp_c = 72.0; r.run(4000)
    assert abs(shown(r.d, 1) - 74.4) < 0.02, shown(r.d, 1)   # first point still holds

def t_cal_refused():
    r = calrig()
    for probe, code in ((150, 3), (1200, 3), (1000, 14), (500, 14)):   # out of range; change > +15 / < -8 C
        assert r.cmd('C', 1, probe) == code, probe
    assert r.cmd('C', 2, 744) == 2
    r.b.press('set', hold=100, gap=300)                      # SET page open
    assert r.d.u8(PAGE) != 6 and r.cmd('C', 1, 744) == 8
    r.run(20000)                                             # page times out
    from test_oscal import enter_cal
    enter_cal(r.b, 'L')                                      # CAL menu open on the panel
    assert r.cmd('C', 1, 744) == 8 and r.cmd('Z', 1, 0, 4321) == 8
    assert not cal_writes(r.d) and ram_rec(r.d)['n'] == (0, 0)

def t_clear_points():
    r = calrig()
    assert r.cmd('C', 0, 480, wait=600) == 0 and r.cmd('C', 1, 744, wait=600) == 0
    assert r.cmd('Z', 1) == 13 and r.cmd('Z', 1, 0, 1234) == 13          # confirm number needed
    assert ram_rec(r.d)['n'] == (1, 1)
    assert r.cmd('Z', 1, 0, 4321, wait=600) == 0
    assert ram_rec(r.d)['n'] == (1, 0)
    b2 = Board(r.d.flash_image(), 45.0, 72.0); b2.run(6000)
    assert ram_rec(b2.d)['n'] == (1, 0)
    assert r.cmd('K', 1) == 0 and ack(r) == [0, 0]

def t_power_lost_during_cal_write():
    """Power cut while the record page is being written: the dryer starts with no points, runs normally."""
    r = calrig()
    assert r.cmd('C', 1, 744, wait=600) == 0
    img = bytearray(r.d.flash_image()); o = ob.REC_FL - 0x08000000
    clean = bytearray(img); clean[o:o + 0x800] = b'\xff' * 0x800
    ref = Board(bytes(clean), 45.0, 72.0); ref.run(6000); want = fwT(ref.d, 1)
    for cut in (0, 4, 8, 60, ob.REC_LEN - 4):                # erased only / part written / crc missing
        bad = bytearray(img); bad[o + cut:o + 0x800] = b'\xff' * (0x800 - cut)
        b = Board(bytes(bad), 45.0, 72.0); p = J26Port(b.d); b.run(6000)
        assert ram_rec(b.d)['n'] == (0, 0) and abs(fwT(b.d, 1) - want) < 1e-4, (cut, ram_rec(b.d), fwT(b.d, 1), want)
        assert not b.d.faults

def t_restart():
    r = calrig()
    assert r.cmd('S', 1, 80, 60) == 0
    assert r.cmd('B') == 13 and r.d.regs.get(0xE000ED0C, 0) == 0
    r.d.mu.mem_write(FAULT, struct.pack('<H', 32))
    assert r.cmd('B', 0, 0, 4321) == 0                       # answers first, then restarts
    assert r.d.regs.get(0xE000ED0C) == 0x05FA0004
    b = Board(r.d.flash_image(), 45.0, 72.0); q = Rig.__new__(Rig)   # the chip starts again from flash
    q.b, q.d, q.p, q.seen, q.seq = b, b.d, J26Port(b.d), [], 100
    q.run(3000)
    assert q.cmd('Q') == 0 and ack(q)[3] == 0 and q.tgt(1) == 0      # fault gone, nothing heating
    assert q.cmd('S', 1, 60, 10) == 0

def t_heating_continues_through_cal():
    r = Rig()
    assert r.cmd('S', 1, 60, 120) == 0
    r.run(120000)
    t0 = r.status()[-1]['right']
    assert r.cmd('C', 1, int(round(shown(r.d, 1) * 10)) + 5, wait=600) == 0   # half a degree up
    r.run(30000)
    t1 = r.status()[-1]['right']
    assert t1['target'] == 60 and t1['power'] >= 0 and not r.d.faults and not r.d.flash_errors
    assert r.left(1) > 0
    print('   right before %s after %s' % (t0, t1))

# ---- command set 3: remote panel (Y keys, L screen) ----
import j26cmd_build as jb
KEYBIT = {'chamber': 1, 'down': 2, 'up': 4, 'set': 8}

def fpl(r):
    return [bytes.fromhex(l.split(',')[1]) for l in r.seen if l.startswith('$FPL,')]

def t_remote_limits():
    r = Rig(plant=False)
    assert r.cmd('Y', 0, 9) == 3 and r.cmd('Y', 0, 15) == 3        # L/R + SET stalls the factory loop
    assert r.cmd('Y', 0, 16) == 3 and r.cmd('L', 0, 0, 61) == 4 and r.cmd('W') == 9
    assert r.cmd('Y', 0, 0) == 0 and r.cmd('L', 0, 0, 0) == 0
    r.run(2000)
    assert not fpl(r), 'screen lines without L'
    return "Y mask over 15 or with L/R + SET together -> 3, L over 60 min -> 4, unknown op still 9; no $FPL lines unless asked"

def t_remote_screen_matches_lcd():
    r = Rig(plant=False)
    assert r.cmd('L', 0, 0, 5) == 0
    n = 0
    for i in range(40):
        r.run(100)
        got = fpl(r)
        if got:
            assert got[-1] == bytes(r.d.lcd.ram), (got[-1].hex(), r.d.lcd.ram.hex())
            n += 1
            r.seen = [l for l in r.seen if not l.startswith('$FPL')]
    assert n >= 4, n
    # a screen that changes (blinking CAL menu) is sent as it changes
    r.d.keys.held = {'up', 'down'}; r.run(2300); r.d.keys.held = set(); r.seen = []
    shown = set()
    for i in range(30):
        r.run(100); got = fpl(r)
        if got: assert got[-1] == bytes(r.d.lcd.ram); shown.add(got[-1][14:20]); r.seen = []
    assert len(shown) >= 2, shown        # CAL and the material name both seen while it blinks
    assert r.cmd('L', 0, 0, 0) == 0; r.run(300); r.seen = []; r.run(3000)
    assert not fpl(r), 'still sending after L 0'
    return f"{n} lines in 4 s on a still screen, each = the LCD chip's frame; blinking menu sent as it changes; L 0 stops"

def _script(rig, remote):
    """The same key script by finger or by J26; returns the frames and settings seen."""
    out = []
    for keys, ms in ((('set',), 150), ((), 400), (('up',), 150), ((), 400), (('up',), 150), ((), 400),
                     (('chamber',), 150), ((), 600), (('set',), 150), ((), 300), (('set',), 150), ((), 400),
                     (('down',), 150), ((), 8000), (('up', 'down'), 2300), ((), 600), (('up',), 150), ((), 800)):
        if remote:
            m = sum(KEYBIT[k] for k in keys)
            rig.p.send(j26cmd.line(900 + len(out), 'Y', 0, m, 0)); rig.run(ms)
        else:
            rig.d.keys.held = set(keys); rig.run(ms)
        out.append((rig.lcd_name(), bytes(rig.d.mu.mem_read(0x20000748, 12)).hex()))
    return out

def t_remote_keys_same_as_finger():
    res = []
    for remote in (False, True):
        r = Rig(plant=False)
        r.lcd_name = lambda r=r: bytes(r.d.lcd.ram[14:20]).hex()
        res.append(_script(r, remote))
    # J26 commands are read every 100 ms, so a remote press can land up to one tick later: compare
    # what each step ends on.
    diffs = [i for i, (a, b) in enumerate(zip(*res)) if a != b]
    assert not diffs, [(i, res[0][i], res[1][i]) for i in diffs]
    return f"{len(res[0])} steps (SET, UP, chamber, SET-SET, DOWN, UP+DOWN hold, UP): same screen and settings"

def t_remote_chord_opens_menu_and_anneal():
    r = Rig(plant=False)
    assert r.cmd('Y', 0, 6, 25) == 0          # UP+DOWN, let go by itself after 2.5 s
    r.run(3000)
    import oscal_build as ob
    from tools_t import cs
    assert cs(r.d)['state'] == ob.ST_ARMED, cs(r.d)
    assert r.cmd('Y', 0, 4, 2) == 0; r.run(500)  # UP: CAL -> AnnEAL
    names = set()
    for i in range(10): r.run(100); names.add(bytes(r.d.lcd.ram[14:20]))
    assert any(bytes(b & 0xFE for b in n[:3]) == bytes([0xEE, 0x26, 0x26]) for n in names), [n.hex() for n in names]
    return "UP+DOWN by J26 for 2.5 s arms the Faux Pi menu; UP moves CAL -> AnnEAL"

def t_remote_keys_let_go():
    r = Rig(plant=False)
    assert r.cmd('Y', 0, 4, 5) == 0
    t0 = r.d.ms
    while r.d.mu.mem_read(jb.RP + jb.RP_KEYS, 1)[0]:
        r.run(50); assert r.d.ms - t0 < 1200, 'keys not let go'
    held = r.d.ms - t0
    assert r.cmd('Y', 0, 8, 0) == 0
    t0 = r.d.ms
    while r.d.mu.mem_read(jb.RP + jb.RP_KEYS, 1)[0]:
        r.run(100); assert r.d.ms - t0 < 4000
    dflt = r.d.ms - t0
    assert 2300 <= dflt <= 3300, dflt
    return f"5-tick hold let go after {held} ms; default {dflt} ms (3 s) if the laptop goes quiet"

def t_remote_garbage_ram_presses_nothing():
    """Power-up RAM is random: without the magic word nothing is pressed."""
    import random
    random.seed(3)
    img = bytes(image())
    from harness import Board
    b = Board(img)
    b.d.mu.mem_write(jb.RP, bytes(random.randrange(256) for _ in range(0x80)))
    b.d.mu.mem_write(jb.RP + jb.RP_KEYS, b'\x0f')
    b.run(3000)
    page = b.d.u8(PAGE)
    assert page == 6, page
    p = J26Port(b.d); b.run(500)
    assert b.d.u32(jb.RP) == jb.RP_MAGIC and b.d.u8(jb.RP + jb.RP_KEYS) == 0
    return "random RAM with all 4 key bits set: no key seen, state reset on the first tick"

TESTS = [k for k in list(globals()) if k.startswith('t_')]
if __name__ == '__main__':
    names = sys.argv[1:] or TESTS
    fails = 0
    for n in names:
        t0 = time.time()
        try: globals()[n](); print('PASS', n, '%.0fs' % (time.time() - t0))
        except Exception as e:
            fails += 1; import traceback; traceback.print_exc(); print('FAIL', n)
    print('%d/%d passed' % (len(names) - fails, len(names)))
    sys.exit(1 if fails else 0)
