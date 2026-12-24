# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""J26 updater, end to end (Linux, emulator): the real tools/j26flash.py talking over a serial port (pty) to
the real updater and the whole dryer firmware in updchip.py.   python test_updater.py [test names]
Needs DFK_FACTORY (see README.txt). The flash-step-by-flash-step power cut test is firmware/updater/test_cuts.c.
A test fails if a heater output is ever on while the updater runs, if anything outside pages 1..58 is
written, or if a program that doesn't match its record is started."""
import os, pty, random, re, shutil, struct, subprocess, sys, tempfile, termios, threading, time, tty
HERE = os.path.dirname(os.path.abspath(__file__)); TOOLS = os.path.join(HERE, '..', 'tools')
sys.path.insert(0, HERE); sys.path.insert(0, TOOLS)
import mkimg, j26updater as upd, j26cmd, oscal, setmax, check_backup as cb
from updchip import Chip
BOARD = 'B-' + bytes(range(1, 13)).hex().upper()
BASE = mkimg.step4()

def build(name, stops=True, maxc=100):
    img = bytearray(BASE if stops and maxc == 100 else mkimg.step4(maxc=maxc, stops=stops)); return upd.apply(img, name)
def with_data(img, sets=(60, 55)):
    """The same image with calibration points and settings on it, as on a used dryer."""
    img = bytearray(img); own = os.environ.get('FAUXPI_POINTS')
    rec = bytearray(img[cb.SETTINGS_REC:cb.SETTINGS_REC + 12]); rec[0] = 0; rec[3], rec[8] = sets
    img[0x1F800:0x1F810] = bytes(rec) + struct.pack('<I', cb.settings_crc(bytes(rec)))
    if own: img[0x1F000:0x1F800] = open(own, 'rb').read()
    return img
A = with_data(build('BUILD A')); B = build('BUILD B', stops=False)

ALL = []
class Dryer:
    """The emulated dryer on a pty, in its own thread, not faster than real time."""
    def __init__(self, image, noise=0, seed=1):
        self.c = Chip(image, seed); self.m, self.s = pty.openpty(); tty.setraw(self.m); tty.setraw(self.s); self.port = os.ttyname(self.s)
        os.set_blocking(self.m, False); self.noise = noise; self.r = random.Random(seed); self.stop = False; self.err = None; self.todo = []; self.when = []
        ALL.append(self); self.seen = bytearray(); self.t = threading.Thread(target=self._go, daemon=True); self.t.start()
    def _dirt(self, b):
        b = bytearray(b)
        for i in range(len(b)):
            if self.r.random() < self.noise: b[i] ^= 1 << self.r.randrange(8)
        return bytes(b)
    def _go(self):
        try:
            t0 = time.monotonic() - self.c.us / 1e6
            while not self.stop:
                while self.todo: self.todo.pop(0)(self.c)
                for w in list(self.when):
                    if w[0](self.c): self.when.remove(w); w[1](self.c)
                try: d = os.read(self.m, 4096)
                except BlockingIOError: d = b''
                if d: self.c.feed(self._dirt(d) if self.noise else d)
                self.c.run(5000)
                if self.c.out:
                    o = bytes(self.c.out); self.c.out.clear(); self.seen += o
                    try: os.write(self.m, self._dirt(o) if self.noise else o)
                    except BlockingIOError: termios.tcflush(self.m, termios.TCOFLUSH)
                ahead = self.c.us / 1e6 - (time.monotonic() - t0)
                if ahead > 0: time.sleep(ahead)
                else: t0 -= ahead
        except BaseException as e:
            self.err = e; raise
    def wait(self, cond, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            assert not self.err, self.err
            if cond(): return True
            time.sleep(0.05)
        return False
    def program(self): return bytes((self.c.app.d if self.c.app else self.c.d).flash_image())[0x800:0xE800]
    def running(self): return self.c.app is not None
    def done(self):
        self.stop = True; self.t.join(20); assert not self.err, self.err; assert not self.c.bad, self.c.bad[:5]
        f = self.flash()
        assert f[0x1F000:] == bytes(A[0x1F000:]), 'points or settings changed'
        assert f[0x1D800:0x1F000] == bytes(A[0x1D800:0x1F000]), 'the updater changed'
    def flash(self): return bytes(self.c.flash if not self.c.app else self.c._app_flash()) if self.stop else None

class Folder:
    def __init__(self): self.d = tempfile.mkdtemp(prefix='j26upd-'); self.b = os.path.join(self.d, 'backups'); os.mkdir(self.b)
    def file(self, name, data): p = os.path.join(self.d, name); open(p, 'wb').write(bytes(data)); return p
    def backups(self): return sorted(f for f in os.listdir(self.b) if f.startswith('backup_'))

def tool(dr, fo, job, *a, board=BOARD, yes=True, stdin='', wait=True, slow='3'):
    cmd = [sys.executable, os.path.join(TOOLS, 'j26flash.py'), job, *a, '--board', board, '--backups', fo.b, '--port', dr.port] + (['--yes'] if yes else [])
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=dict(os.environ, FAUXPI_J26_SLOW=slow))
    if not wait: return p
    out, _ = p.communicate(stdin, timeout=700); return p.returncode, re.sub(r'\x1b\[\d+m', '', out)

def ready(dr): assert dr.wait(lambda: b'$FP1' in dr.seen, 60), dr.c.log
def expect(res, rc, *words):
    assert res[0] == rc and all(w in res[1] for w in words), f'exit {res[0]}\n{res[1]}'

def t_update():
    """A normal update from a running dryer, then the same build again."""
    dr = Dryer(A); fo = Folder(); ready(dr); f = fo.file('b.bin', B); t = dr.c.us
    r = tool(dr, fo, 'write', f, yes=False, stdin='update\n'); expect(r, 0, 'Verified', 'running BUILD B'); s = (dr.c.us - t) / 1e6
    assert dr.running() and dr.program() == bytes(B[0x800:0xE800]) and len(fo.backups()) == 1
    assert open(os.path.join(fo.b, fo.backups()[0]), 'rb').read() == bytes(A), 'the backup is not what was on the dryer'
    n = dr.c.ops; r = tool(dr, fo, 'write', f); expect(r, 4, 'already on the dryer'); assert dr.c.ops == n; dr.done()
    return f'updated in {s:.0f} s of dryer time'

def t_undo():
    """Back to the build before the last update, also when the newest backup is of the build that's on now
    (that's what an interrupted undo leaves behind)."""
    dr = Dryer(with_data(B)); fo = Folder(); ready(dr)
    fo.file('backups/backup_20260101-000000.bin', A); fo.file('backups/backup_20260102-000000.bin', with_data(B)); fo.file('backups/backup_20260103-000000.bin', b'x' * 99)
    r = tool(dr, fo, 'undo'); expect(r, 0, 'from backup_20260101', 'running BUILD A'); assert dr.program() == bytes(A[0x800:0xE800]); dr.done(); return 'old build back'

def t_refusals():
    """Bad files, the wrong dryer, a running chamber, no answer to the question: nothing changes."""
    dr = Dryer(A); fo = Folder(); ready(dr); n = 0
    bad = bytearray(B); bad[0x5000] ^= 1; rot = upd.apply(upd.without(bad), 'X'); blank = bytearray(b'\xff' * 0x20000); other = bytearray(B); other[0x300] ^= 1
    x = upd.make_record(1, upd.app_crc(other), upd.page0_crc(other), 'O'); other[0x1C800:0x1C800 + 52] = x
    noj = upd.apply(cb.build_mod_from(bytes(BASE))[2] and bytearray(mkimg.step4('percal')), 'P')
    for name, data, word in (('short', B[:99999], 'bytes'), ('damaged', bad, 'damaged'), ('damaged, new checksum', rot, "isn't a complete build"), ('blank', blank, 'no J26 updater'),
                             ('no updater', BASE, 'no J26 updater'), ('other firmware', other, ''), ('no J26 commands', noj, "doesn't listen")):
        expect(tool(dr, fo, 'write', fo.file('x.bin', data)), 1, word); n += 1
    assert dr.c.resets == 2, 'a bad file must be refused before the dryer is even restarted'
    f = fo.file('b.bin', B); expect(tool(dr, fo, 'write', f, yes=False, stdin='yes\n'), 3, 'Canceled')
    expect(tool(dr, fo, 'write', f, board='B-' + '00' * 12), 1, 'different dryer', 'gone back'); assert not fo.backups()
    ready(dr); dr.seen.clear(); ready(dr)
    dr.todo.append(lambda c: c.feed(j26cmd.line(7, 'S', 1, 60, 30))); assert dr.wait(lambda: b'$FPA,7,0' in dr.seen, 30)
    k = dr.c.resets; expect(tool(dr, fo, 'write', f), 1, 'right chamber is running'); assert dr.c.resets == k
    assert dr.program() == bytes(A[0x800:0xE800]); dr.done(); return f'{n} bad files, wrong dryer, canceled, chamber running'

def _cut(at, seed):
    """Power off at flash step `at` of the update, laptop gone; then the same update again."""
    dr = Dryer(A, seed=seed); fo = Folder(); ready(dr); f = fo.file('b.bin', B)
    dr.c.cut_at = at
    p = tool(dr, fo, 'write', f, wait=False); assert dr.wait(lambda: any(l[1] == 'POWER CUT' for l in dr.c.log), 200), dr.c.log
    p.kill(); p.wait(); n = dr.c.starts
    assert dr.wait(lambda: dr.c.starts > n and dr.running(), 120), dr.c.log
    got = 'old' if dr.program() == bytes(A[0x800:0xE800]) else 'new' if dr.program() == bytes(B[0x800:0xE800]) else 'MIXED'; assert got != 'MIXED'
    dr.seen.clear(); ready(dr); r = tool(dr, fo, 'write', f); expect(r, 4 if got == 'new' else 0); assert dr.program() == bytes(B[0x800:0xE800]); dr.done(); return got
def t_power_cut_storing():  return 'cut while the build was arriving: ' + _cut(4000, 2)
def t_power_cut_record():   return 'cut while the record was written: ' + _cut(_record_step(), 3)
def t_power_cut_copying():  return 'cut while the program was replaced: ' + _cut(_record_step() + 40, 4)
def _record_step():
    """Flash steps before the record page is complete: 28 page erases, every word that isn't blank, then the record."""
    w = struct.unpack('<%dI' % (0xE000 // 4), bytes(B[0x800:0xE800])); return 28 + sum(x != 0xFFFFFFFF for x in w) + 5

def t_cable_pull():
    """The cable comes out while the build is arriving: the dryer goes back to its program by itself."""
    dr = Dryer(A); fo = Folder(); ready(dr); f = fo.file('b.bin', B); dr.when.append((lambda c: c.ops > 6000, lambda c: setattr(c, 'cable', False)))
    r = tool(dr, fo, 'write', f, slow='1.5'); expect(r, 1, 'stopped answering'); n = dr.c.starts; u = dr.c.us
    assert dr.wait(lambda: dr.c.starts > n and dr.running(), 150), dr.c.log; s = (dr.c.us - u) / 1e6; assert dr.program() == bytes(A[0x800:0xE800])
    dr.c.cable = True; dr.seen.clear(); ready(dr); r = tool(dr, fo, 'write', f); expect(r, 0); assert dr.program() == bytes(B[0x800:0xE800]); dr.done()
    return f'old program back {s:.0f} s after the tool gave up, next update fine'

def t_laptop_dies_while_replacing():
    dr = Dryer(A); fo = Folder(); ready(dr); p = tool(dr, fo, 'write', fo.file('b.bin', B), wait=False)
    assert dr.wait(lambda: dr.c.ops > _record_step() + 300, 200); p.kill(); p.wait(); n = dr.c.starts
    assert dr.wait(lambda: dr.c.starts > n and dr.running(), 150), dr.c.log; assert dr.program() == bytes(B[0x800:0xE800]); dr.done(); return 'the dryer finished on its own'

def t_noisy_cable():
    """About one damaged byte in 12,000, both ways."""
    dr = Dryer(A, noise=8e-5, seed=5); fo = Folder(); ready(dr); r = tool(dr, fo, 'write', fo.file('b.bin', B)); expect(r, 0, 'Verified'); assert dr.program() == bytes(B[0x800:0xE800]); dr.done(); return 'updated and verified'

def t_broken_program():
    """The program on the dryer is damaged: it must not start, and an update must fix it."""
    x = bytearray(A); x[0x4000:0x4010] = bytes(16); dr = Dryer(x); fo = Folder(); assert dr.wait(lambda: b'no valid program' in dr.seen, 30)
    dr.wait(lambda: False, 5); assert not dr.running() and not dr.c.starts
    r = tool(dr, fo, 'write', fo.file('b.bin', B)); expect(r, 0, 'Verified', 'may still be hot'); assert 'Unplug' not in r[1], r[1]; assert dr.running(); dr.done(); return 'not started; repaired over J26'

def t_hung_program():
    """The program hangs (nothing on J26): unplug and plug in with the tool waiting."""
    dr = Dryer(A); fo = Folder(); ready(dr); c = dr.c
    dr.todo.append(lambda c: setattr(c, 'port_send', c.port.__class__.send) or setattr(c.port.__class__, 'send', lambda s, d: None))
    p = tool(dr, fo, 'write', fo.file('b.bin', B), wait=False)
    time.sleep(45); dr.todo.append(lambda c: c.power_cut()); out, _ = p.communicate(timeout=300)
    assert p.returncode == 0 and 'Unplug the dryer' in out, out; assert dr.program() == bytes(B[0x800:0xE800]); dr.done(); return 'updated after a power cycle'

def t_noise_at_start():
    """Garbage on the cable at power-up (random bytes, endless F's, half knocks) must not hold or open the updater."""
    from updchip import Chip as C
    out = []
    for name, gen in (('random', lambda r: bytes(r.getrandbits(8) for _ in range(60))), ('F', lambda r: b'F' * 60), ('headers', lambda r: b'FPU\x01K\x01\xff\x07' * 8),
                      ('knock, wrong checksum', lambda r: b'FPU\x01K\x01\x11\x00UPDATE-FAUXPI-J26\0\0\0\0')):
        c = C(A); r = random.Random(3)
        while not c.app and c.us < 8e6: c.feed(gen(r)); c.run(5000); c.out.clear()
        assert c.app and not c.ops and not c.bad, (name, c.log, c.bad); out.append(f'{name} {c.us / 1e6:.1f} s')
    return 'program started after: ' + ', '.join(out)

def t_saved_setting_above_level():
    """A dryer with 100 C saved must not get a 90 C build that would still run at 100 C."""
    global A
    keep = A; A = with_data(build('BUILD A'), (100, 60))
    try:
        dr = Dryer(A); fo = Folder(); ready(dr); r = tool(dr, fo, 'write', fo.file('c.bin', build('C', stops=False, maxc=90))); expect(r, 1, 'setting of 100 C saved', 'gone back'); dr.done()
    finally: A = keep
    return 'refused'

def _bad_build(when):
    """Unattended update to a build that hangs `when` ms after its start: the old one must come back by itself."""
    dr = Dryer(A); fo = Folder(); ready(dr); c = dr.c; at = [None]
    def plant(app): at[0] = c.us + when * 1000 if bytes(c.flash[0x800:0xE800]) == bytes(B[0x800:0xE800]) else None
    def hang(c):
        if c.app and at[0] is not None and c.us >= at[0]: c.hung = True
        return False
    c.plant = plant; dr.when.append((hang, None))
    r = tool(dr, fo, 'write', fo.file('b.bin', B), '--unattended', yes=False, slow='2'); expect(r, 5, 'Putting the old build back', 'The old build is back'); assert 'Unplug' not in r[1], r[1]
    assert dr.running() and dr.program() == bytes(A[0x800:0xE800]); n = sum(l[1] == 'WATCHDOG (program)' for l in c.log); assert n
    r = tool(dr, fo, 'undo', '--unattended', yes=False, slow='2'); assert 'Skipping BUILD B' in r[1] and dr.program() == bytes(A[0x800:0xE800]), r[1]      # an undo now must not bring the bad build back
    dr.done(); return f'old build back by itself; the bad one restarted {n} times'
def t_new_build_hangs():       return _bad_build(0)
def t_new_build_crashes():     return _bad_build(4000)

def t_unattended():
    """No questions: works like a normal update, and stops at once when the dryer doesn't answer at all."""
    dr = Dryer(A); fo = Folder(); ready(dr); f = fo.file('b.bin', B); r = tool(dr, fo, 'write', f, '--unattended', yes=False); expect(r, 0, 'running BUILD B'); assert dr.program() == bytes(B[0x800:0xE800]); dr.c.cable = False
    r = tool(dr, fo, 'write', fo.file('a.bin', A), '--unattended', yes=False, slow='1'); expect(r, 1, 'needs a person'); dr.c.cable = True; dr.done(); return 'updated; no answer = stopped, nothing asked'

def _watch_fans(dr):
    """Both fan outputs, seen every 5 ms while an update is going on: [ms on, ms off, ms on before the first off]."""
    n = [0, 0, 0]
    def look(c):
        if c.d and not c.app and c.wdg: n[0 if c.d.gpb.octl & 3 == 3 and c.d.regs.get(0x40010C00, 0) & 0xFF == 0x22 else 1] += 5; n[2] = n[2] if n[1] else n[0]
        return False
    dr.when.append((look, None)); return n

def t_hot_start():
    """Started in the fan run-on of a hot run (heater 110 C): heaters off, both fans on for the same 2 minutes.
    The laptop's times are doubled here: on a fast computer the updater's own 3 minute limit for the fans ends first, that's right too."""
    dr = Dryer(A); fo = Folder(); ready(dr); dr.todo.append(lambda c: setattr(c.app, 'heatR', 110)); dr.wait(lambda: False, 3); n = _watch_fans(dr)
    r = tool(dr, fo, 'write', fo.file('b.bin', B), slow='2'); expect(r, 0, 'A heater was at 1', 'running BUILD B'); assert dr.program() == bytes(B[0x800:0xE800])
    assert n[0] >= 119000 and (n[1] <= 200 or n[2] >= 179000), n; dr.done(); return f'fans on {n[0] / 1000:.0f} s, off {n[1]} ms'

def t_chamber_started_meanwhile():
    """Someone presses start after the check that both chambers are off, just before the restart."""
    dr = Dryer(A); fo = Folder(); ready(dr); n = _watch_fans(dr); feed = dr.c.feed; duty = []
    def late(data):
        if b',B,' in data and not duty:
            dr.c.app.heatR = 80; feed(j26cmd.line(7, 'S', 1, 60, 30))
            for _ in range(500): dr.c.run(5000)                 # 2.5 seconds later the restart arrives
            duty.append(struct.unpack('<II', dr.c.app.d.mu.mem_read(0x20000550, 8)))
            try:
                while os.read(dr.m, 4096): pass                 # the knocks sent meanwhile
            except BlockingIOError: pass
        feed(data)
    dr.c.feed = late; r = tool(dr, fo, 'write', fo.file('b.bin', B), slow='4')
    assert duty and any(duty[0]), 'the chamber never started'; expect(r, 0, 'running BUILD B'); assert n[0] > 20000 and n[1] <= 200, n; dr.done()
    return f'heater off at the restart, update went through (fans on {n[0] / 1000:.0f} s)'

if __name__ == '__main__':
    names = sys.argv[1:] or [n for n in globals() if n.startswith('t_')]; bad = 0
    for n in names:
        t = time.time()
        try: print(f'PASS {n}: {globals()[n]()}  ({time.time() - t:.0f} s)', flush=True)
        except Exception as e:
            bad += 1; print(f'FAIL {n}: {type(e).__name__} {str(e)[:1500]}', flush=True)
        for d in ALL: d.stop = True; d.t.join(20)
        ALL.clear()
    sys.exit(bad)
