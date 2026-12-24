# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Emulation tests for the J26 status line (tools/uartstat.py) in the V8.11.dev build.

python test_uartstat.py [test names]      Needs DFK_FACTORY (see README.txt).
t_lines and t_heat_same run the emulator (a few minutes each).
"""
import os, sys, struct, tempfile, shutil, io, contextlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import mkimg, setmax, percal, aotimer, oscal, steadyheat, uartstat
import uartstat_build as ub
import check_backup as cb
from harness import Board
from plant import Plant, RealChamber
from test_smoothhold import MidChamber
import test_cc2 as tc

def kit_img(maxc=100, steady=True, uart=True, record=None):
    img = bytearray(mkimg.oscal(mkimg.base_from_percal(percal.read_values())))
    if record: img[oscal.REC_OFF:oscal.REC_OFF + oscal.REC_PAGE] = record
    if uart: uartstat.apply(img)            # same order as step 4: make_oscal, uartstat, steadyheat
    if maxc != 90: setmax.apply(img, maxc)
    if steady: steadyheat.apply(img)
    return bytes(img)

def record(left, right):
    page = bytearray(b"\xff" * oscal.REC_PAGE)
    page[:oscal.REC_LEN] = bytes(oscal.REC_LEN)
    page[0:4] = struct.pack('<I', oscal.REC_MAGIC); page[4], page[5] = len(left), len(right)
    for c, pts in enumerate((left, right)):
        for i, (s, d) in enumerate(pts):
            o = 8 + c * oscal.MAXPTS * 8 + 8 * i; page[o:o + 8] = struct.pack('<2f', s, d)
    page[oscal.REC_LEN - 4:oscal.REC_LEN] = struct.pack('<I', oscal._crc(page[:oscal.REC_LEN - 4]))
    assert oscal.read_points(page) is not None
    return bytes(page)

def t_layout():
    img = bytearray(kit_img(100, True, False))
    assert uartstat.is_ready(img), "on-screen build: hook site or status-line area not as expected"
    o, e = uartstat.CODE_OFF, uartstat.CODE_OFF + uartstat.CODE_AREA
    assert e <= steadyheat.CODE_OFF and o >= oscal.ANN_OFF + len(oscal.ANN), "status-line area overlaps"
    assert all(b == 0xFF for b in mkimg.FAC[o:e]), "factory dump not blank there"
    assert ub.U + 8 + 0x60 <= 0x20001C00 and ub.U >= 0x20001A00 + 0x80, "status-line RAM overlaps"
    pc = bytearray(mkimg.kit_percal()); aotimer.apply(pc)
    try: uartstat.apply(pc); raise AssertionError("applied to a per-chamber image")
    except SystemExit: pass
    return f"code 0x{0x08000000 + o:08X} ({len(uartstat.CODE)} of {uartstat.CODE_AREA} bytes), clear of annealing and Convection Cooking; refuses non on-screen images"

def t_apply_strip():
    a = bytearray(kit_img(100, True, False)); before = bytes(a)
    uartstat.apply(a); x = bytes(a); uartstat.apply(a); assert bytes(a) == x, "apply twice changed it"
    assert bytes(a) == kit_img(100, True, True), "order with Convection Cooking matters"
    assert uartstat.is_patched(a) and steadyheat.is_patched(a)
    assert not oscal.is_patched(a) and oscal.is_patched(uartstat.without(a)), "without() doesn't restore the on-screen code"
    uartstat.strip(a); assert bytes(a) == before, "strip didn't restore"
    return "apply / again / strip round-trip; same bytes in either order with Convection Cooking; without() gives the on-screen code back"

def t_step3():
    base = bytes(cb.build_mod_from(mkimg.FAC)[2])
    for maxc in setmax.CHOICES:
        r = cb.build_mod_from(kit_img(maxc))
        assert r is not None and r[0] and r[2] == base, f"{maxc} C with status line: not recognized"
    # Whole step 3 on a dryer dump with on-screen points: must say ALREADY_MOD and keep the points.
    rec = record([(60.0, 1.5), (90.0, 2.0)], [(75.0, -1.0)])
    tmp = tempfile.mkdtemp()
    try:
        dump = os.path.join(tmp, 'dump.bin'); open(dump, 'wb').write(kit_img(100, record=rec))
        out = io.StringIO(); argv = sys.argv
        sys.argv = ['check_backup.py', dump, tmp]
        try:
            with contextlib.redirect_stdout(out): cb.main()
        except SystemExit: pass
        finally: sys.argv = argv
        txt = out.getvalue()
        st = open(os.path.join(tmp, 'backup_status.txt')).read()
        assert 'ALREADY_MOD' in st, st + txt
        assert 'J26 status line' in txt and '2 left / 1 right' in txt, txt
        assert open(os.path.join(tmp, 'ONSCREEN_POINTS.bin'), 'rb').read() == rec, "points not saved"
        assert open(os.path.join(tmp, 'MY_MOD_90C.bin'), 'rb').read() == base
    finally:
        shutil.rmtree(tmp)
    return "every heat level recognized; step 3 on a dump with points: ALREADY_MOD, 2 left / 1 right points saved"

def t_step3_old_line():
    """The dryer as flashed 2026-12-15 has the FIRST short status line (+ commands): step 3 must still
    recognize it, keep the points, and step 4 must swap in the full one."""
    import j26cmd
    def old(img):
        b = bytearray(j26cmd.without(img) if j26cmd.is_patched(img) else img)
        b[uartstat.CODE_OFF:uartstat.CODE_OFF + uartstat.CODE_AREA] = uartstat.OLD_CODE + b"\xff" * (uartstat.CODE_AREA - len(uartstat.OLD_CODE))
        return b
    base = bytes(cb.build_mod_from(mkimg.FAC)[2])
    rec = record([(60.0, 1.5), (90.0, 2.0)], [(75.0, -1.0)])
    full = bytearray(mkimg.oscal(mkimg.base_from_percal(percal.read_values())))
    full[oscal.REC_OFF:oscal.REC_OFF + oscal.REC_PAGE] = rec
    uartstat.apply(full); j26cmd.apply(full); setmax.apply(full, 100); steadyheat.apply(full)
    o = bytearray(full); steadyheat.strip(o); o = old(o); j26cmd.apply(o); steadyheat.apply(o)   # dryer today
    w = j26cmd.without(o)
    assert uartstat.is_patched(w) and not uartstat.is_full(w) and j26cmd.is_patched(o)
    assert oscal.is_patched(uartstat.without(j26cmd.without(o))), "on-screen code not found under the old line"
    r = cb.build_mod_from(bytes(o)); assert r is not None and r[0] and r[2] == base, "old line not recognized"
    tmp = tempfile.mkdtemp()
    try:
        dump = os.path.join(tmp, 'dump.bin'); open(dump, 'wb').write(bytes(o))
        out = io.StringIO(); argv = sys.argv; sys.argv = ['check_backup.py', dump, tmp]
        try:
            with contextlib.redirect_stdout(out): cb.main()
        except SystemExit: pass
        finally: sys.argv = argv
        st = open(os.path.join(tmp, 'backup_status.txt')).read()
        assert 'ALREADY_MOD' in st, st + out.getvalue()
        assert open(os.path.join(tmp, 'ONSCREEN_POINTS.bin'), 'rb').read() == rec, "points not saved"
    finally:
        shutil.rmtree(tmp)
    # step 4 order on top of the old line: strip commands, apply (replaces the old line), commands back
    x = bytearray(j26cmd.without(steadyheat.without(o) if hasattr(steadyheat, 'without') else o))
    uartstat.apply(x); assert uartstat.is_full(x)
    return "dryer's current first status line: recognized, ALREADY_MOD, points kept; apply() swaps in the full line"

def _emu(img, seconds, start=True, tx_ok=True):
    # real-time chamber model (Convection Cooking 2 is built for real dryer timing; MidChamber runs ~5x fast)
    b = Board(img, 24, 24); p = Plant(b); p.L = RealChamber(24.0); p.R = RealChamber(24.0); d = b.d
    buf, lines = bytearray(), []
    def snap():
        m = d.mu; r = []
        for c in (0, 1):
            r += [struct.unpack('<h', m.mem_read(0x200001C0 + 2 * c, 2))[0], struct.unpack('<h', m.mem_read(0x200001CE + 2 * c, 2))[0],
                  m.mem_read(0x20000550 + c, 1)[0], min(100, d.regs.get(0x40012C38 + 4 * c, 0) * 100 // (d.regs.get(0x40012C2C, 0) + 1)),
                  m.mem_read((0x200000AC, 0x2000012C)[c], 1)[0], struct.unpack('<I', m.mem_read(0x20000540 + 4 * c, 4))[0],
                  m.mem_read(0x20001A20 + 0x20 * c, 1)[0]]
        r += [struct.unpack('<h', m.mem_read(a, 2))[0] for a in (0x2000008C, 0x20000114)]   # sensor blocks' newest air x10
        return r
    def w(v):
        buf.append(v & 0xFF)
        if buf.endswith(b'\n'):
            lines.append((d.ms, bytes(buf).decode('ascii', 'replace'), snap())); buf.clear()
    d.periph_write[0x40013804] = w
    if not tx_ok:   # port stops answering after boot (the factory's own boot print has no time limit)
        d.periph_read[0x40013800] = lambda v: v & ~0xC0 if d.ms > 3000 else v
    b.run(4000)
    SET = 0x20000748 + 3
    if start:
        b.press('set', hold=100, gap=300)
        for i in range(80):
            if d.u8(SET) >= 100: break
            b.press('up', hold=60, gap=200)
        b.run(6000)
        d.keys.held = {'chamber'}; b.run(1200); d.keys.held = set(); b.run(500)
    T = []
    for s in range(seconds):
        b.run(1000); T.append(struct.unpack('<h', d.mu.mem_read(0x200001C0, 2))[0])
    return lines, T, b

def t_lines():
    lines, T, b = _emu(kit_img(100), 240)
    fp = [(ms, l, s) for ms, l, s in lines if l.startswith('$FP1')]
    det = [(ms, l, s) for ms, l, s in lines if l[:4] in ('$FP2', '$FP3', '$FP4')]
    raw = [l.strip() for ms, l, s in lines if l.startswith('$FPR')]
    other = sorted({l.strip() for ms, l, s in lines if not l.startswith('$FP')})
    assert all(l.startswith('Software version') or (l.startswith('BOX') and l.endswith('now!!')) for l in other), other
    bad = 0
    for ms, l, s in fp:
        q = uartstat.parse(l)
        got = []
        for side in ('left', 'right'):
            z = q[side]; got += [round(z['temp'] * 10), round(z['heater'] * 10), z['target'], z['power'], z['rh'], z['time_left_s'], z['anneal_phase']]
        bad += got != s[:14]
    # detail lines: every one parses, and the per-chamber values match the dryer's memory at that moment
    kinds, dbad = {}, 0
    for ms, l, s in det:
        k, ch, v = uartstat.parse_detail(l)
        kinds[(k, ch)] = kinds.get((k, ch), 0) + 1
        if k == 'FP2':
            o = 7 * ch
            # 'air' is the sensor block's newest reading ($FP1 carries the one the regulation used, updated later)
            dbad += [v['air'], v['heater'], v['setting C'], v['time left s']] != [s[14 + ch], s[o + 1], s[o + 2], s[o + 5]]
            assert 0 <= v['heater output /800'] <= 800 and v['fan'] in (0, 1) and v['running'] in (0, 1), l
        if k == 'FP3':
            assert v['anneal phase'] == s[7 * ch + 6], l
    seen = {}
    for r in raw:
        h, a, d = r.split(',')
        assert h == '$FPR' and len(d) == 64 and int(d, 16) >= 0, r
        seen[int(a, 16)] = 1
    want = set(ub.RAW_CHUNKS)
    gaps = [b2 - a2 for (a2, _, _), (b2, _, _) in zip(fp, fp[1:])]
    ups = [uartstat.parse(l)['uptime_s'] for _, l, _ in fp]
    assert len(fp) >= 230 and bad == 0, f"{len(fp)} lines, {bad} mismatches"
    assert dbad == 0, f"{dbad} detail lines differ from memory"
    for key in (('FP2', 0), ('FP2', 1), ('FP3', 0), ('FP3', 1), ('FP4', None)):
        assert kinds.get(key, 0) >= 220, (key, kinds)
    assert want <= set(seen), sorted(hex(x) for x in want - set(seen))
    assert min(gaps) >= 950 and max(gaps) <= 1100, (min(gaps), max(gaps))
    assert ups[0] < 10 and all(1 <= y - x <= 2 for x, y in zip(ups, ups[1:])), "uptime not counting from power-up"
    heat = [uartstat.parse(l)['left']['target'] for _, l, _ in fp]
    assert 100 in heat, "never saw the 100 C target"
    longest = max(len(l.strip()) for _, l, _ in lines if l.startswith('$FP'))
    return (f"{len(fp)} $FP1 lines {min(gaps)}-{max(gaps)} ms apart, all match the dryer's memory; "
            f"detail lines {sorted((k, c, n) for (k, c), n in kinds.items())} all match; raw memory {len(seen)} chunks, full cycle covered; "
            f"uptime starts at {ups[0]} s; longest line {longest} chars; factory lines kept whole: {other}")

def t_heat_same():
    _, A, _ = _emu(kit_img(100, uart=True), 300)
    _, B, _ = _emu(kit_img(100, uart=False), 300)
    diff = max(abs(a - b) for a, b in zip(A, B))
    assert diff <= 6, f"heating differs by {diff / 10} C"
    return f"Convection Cooking 2 100 C warm-up with and without the status line: max difference {diff / 10} C (emulator timing), final {A[-1] / 10} / {B[-1] / 10} C"

def t_steady_match():
    """Convection Cooking 2's power choice still equals its PC reference with the status line and J26 commands in."""
    return tc.t_match(full=True)

def t_dead_port():
    lines, T, b = _emu(kit_img(100), 60, tx_ok=False)
    _, T2, _ = _emu(kit_img(100), 60)
    assert not any(l.startswith('$FP1') and ms > 3200 for ms, l, _ in lines), "a line got out after the port died"
    assert T[-1] > T[0] + 50 and abs(T[-1] - T2[-1]) <= 6, f"dead port changed the run: {T[-1]} vs {T2[-1]}"
    return f"port stops answering after boot: no lines, dryer runs the same ({T[0] / 10} -> {T[-1] / 10} C in 60 s, {T2[-1] / 10} with a good port)"

TESTS = [t_layout, t_apply_strip, t_step3, t_step3_old_line, t_lines, t_dead_port, t_heat_same, t_steady_match]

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
