# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""The command file (send-to-dryer.txt) and the heater limit map, on Windows, macOS and Linux: what a file may do before
and after /allow, and that the heat goes off when the map's window is closed, killed or loses the log.
Uses the real log window and map against a small simulated dryer on a local network socket. Needs no dryer, adapter,
firmware file or setup; about five minutes. It opens no visible window.
  python test_j26_file.py            (map = only the part about the map)"""
import os, re, shutil, signal, socket, subprocess, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); KIT = os.path.dirname(os.path.dirname(HERE)); WIN = os.name == 'nt'
LAP = os.path.join(KIT, 'J26 USB logger', 'laptop'); TMP = tempfile.mkdtemp(prefix='j26file-'); bad = []
QUIET = {'creationflags': 0x08000000} if WIN else {}      # Windows: no window for the programs this test starts

def check(name, good, detail=''):
    print(('PASS  ' if good else 'FAIL  ') + name + ('' if good else '\n' + str(detail)[-3000:]), flush=True)
    if not good: bad.append(name)

class Dryer:
    """Status lines once a second, answers to commands, and its own run timer. Listens on this computer only."""
    def __init__(self):
        self.srv = socket.create_server(('127.0.0.1', 0)); self.port = self.srv.getsockname()[1]; self.s = None
        self.got = []; self.target = [0, 0]; self.power = [0, 0]; self.left = [0, 0]; self.up = 100; self.deaf = False; self.fault = 0
        for f in (self.talk, self.hear): threading.Thread(target=f, daemon=True).start()
    def put(self, t):
        try: self.s.sendall((t + '\r\n').encode())
        except (OSError, AttributeError): pass
    def talk(self):
        while True:
            self.up += 1
            for c in (0, 1):
                self.left[c] = max(0, self.left[c] - 1)
                if not self.left[c]: self.target[c] = 0
                self.put('$FP2,%d,%s' % (c, ','.join(['0', '300', '300', '300', '0', '350', '350', '1', '1', '50', str(self.target[c]), '50', '0', '0', '0', str(self.power[c] * 8), '1', '0', '600'])))
            ch = lambda c: '%d,%d,%d,%d,30,%d,0' % (300 + c, 350, self.target[c], self.power[c], self.left[c])
            self.put('$FP1,%d,%d,%s,%s' % (self.up, self.fault, ch(0), ch(1))); time.sleep(1)
    def hear(self):
        while True:
            s, _ = self.srv.accept(); self.s = s; buf = b''
            while True:
                try: d = s.recv(200)
                except OSError: d = b''
                if not d: break
                buf += d
                while b'\n' in buf:
                    l, buf = buf.split(b'\n', 1); t = l.decode('ascii', 'replace').strip(); self.got.append(t); w = t.split('*')[0].split(',')
                    if w[0] != '$FPC': continue
                    op, c, v, m = w[2], int(w[3]), int(w[4]), int(w[5])
                    if op == 'S': self.target[c], self.left[c] = v, m * 60
                    if op == 'M': self.left[c] = m * 60
                    if op == 'X' and not self.deaf: self.target[c] = self.left[c] = 0
                    if op == 'W': self.power[c] = v
                    self.put('$FPA,%s,0' % w[1] + (',5' if op == 'P' else ''))
    def sent(self, op): return [x for x in self.got if x.split(',')[2:3] == [op]]

def wait(f, seconds):
    end = time.time() + seconds
    while time.time() < end:
        if f(): return True
        time.sleep(0.1)
    return bool(f())

class Log:
    """The J26 log window, with a keyboard."""
    def __init__(self, d, out, settings):
        self.out, self.show = out, os.path.join(TMP, 'window%d.txt' % time.time_ns()); os.makedirs(out, exist_ok=True)
        env = dict(os.environ, FAUXPI_BRIDGE_SETTINGS=settings, FAUXPI_NO_BROWSER='1', PYTHONUNBUFFERED='1')
        run = "import sys; sys.path.insert(0, sys.argv[1]); import fauxpi_bridge as fb; g = fb.SerialLogger(sys.argv[2], sys.argv[3]); g.open_pages = False; sys.exit(g.run(fb.settings()) or 0)"
        with open(self.show, 'wb') as f:
            self.p = subprocess.Popen([sys.executable, '-c', run, LAP, 'socket://127.0.0.1:%d' % d.port, out], stdin=subprocess.PIPE, stdout=f, stderr=subprocess.STDOUT, env=env, **QUIET)
        assert wait(lambda: '$FP1,' in self.text(), 30), self.text()
    def text(self): return ''.join(read(os.path.join(self.out, f)) for f in sorted(os.listdir(self.out)) if f.startswith('J26 LOG'))
    def type(self, t): self.p.stdin.write((t + '\n').encode()); self.p.stdin.flush()
    def file(self, *lines, age=0):
        p = os.path.join(self.out, 'send-to-dryer.txt')
        with open(p + '.tmp', 'w') as f: f.write('\n'.join(lines) + '\n')
        os.utime(p + '.tmp', (time.time() - age,) * 2); os.replace(p + '.tmp', p)
        ok = wait(lambda: not os.path.exists(p) and not os.path.exists(p + '.taken'), 10); time.sleep(1.5); return ok
    def end(self): self.p.kill(); self.p.wait()

def read(p):
    try:
        with open(p, encoding='utf-8', errors='replace') as f: return f.read()
    except OSError: return ''

SAID = os.path.join(TMP, 'map.txt')
def start_map(out, *args, console=False):
    env = dict(os.environ, FAUXPI_LOGS=out, PYTHONUNBUFFERED='1'); tool = [sys.executable, '-I', os.path.join(LAP, 'j26map.py'), *args]
    if WIN and console:                 # a window of its own, through a .bat file like the kit's; what it says goes into a file
        bat = os.path.join(TMP, 'map.bat')
        with open(bat, 'w') as f: f.write('@"%s" -I "%s" %s > "%s" 2>&1\n' % (tool[0], tool[2], ' '.join(args), SAID))
        si = subprocess.STARTUPINFO(); si.dwFlags = subprocess.STARTF_USESHOWWINDOW; si.wShowWindow = 0       # hidden: someone may be working here
        p = subprocess.Popen(['cmd', '/d', '/c', bat], env=env, creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=si); time.sleep(1)
        if console_window(p.pid, 'sys.exit(3 if u.IsWindowVisible(ctypes.c_void_p(h)) else 0)'): p.kill(); sys.exit('The test window can be seen on the screen. Test stopped.')
        return p
    return subprocess.Popen(tool, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **QUIET)

def console_window(pid, do):
    """Windows: runs a line of Python with h = the console window of that program. Returns its exit code."""
    code = ("import ctypes, sys; k, u = ctypes.windll.kernel32, ctypes.windll.user32; k.FreeConsole(); assert k.AttachConsole(int(sys.argv[1])); "
            "k.GetConsoleWindow.restype = ctypes.c_void_p; h = k.GetConsoleWindow(); assert h; k.FreeConsole(); " + do)
    r = subprocess.run([sys.executable, '-c', code, str(pid)], capture_output=True, text=True, creationflags=0x08000000); assert r.returncode in (0, 3), r.stderr
    return r.returncode

def close_window(p):
    """A click on the window's X. Windows: a close message to the console window; macOS and Linux: its hang-up signal."""
    if not WIN: p.send_signal(signal.SIGHUP); return
    console_window(p.pid, 'assert u.PostMessageW(ctypes.c_void_p(h), 0x10, 0, 0)')

def file_part():
    global lg
    refused = ['/start left 60 30', '/temp left 70', '/time left 10', '/power left 40', '/elemlimit left 134', '/cal left 74.4', '/clearcal left confirm', '/restart confirm',
               '/heatertest left start confirm', '/heatertest left practice', '/heatertest left forget confirm', '/heatertest left fault confirm', '/update 100 confirm', '/undoupdate confirm',
               '/panel', '/allow all', '/ALLOW heat always', '/START right 60 30', '/ start right 60 30']
    lg.file(*refused); r = read(os.path.join(out, 'send-to-dryer.refused.txt')).split('\n')[:-1]
    check('before /allow: nothing that heats, sets, updates or allows gets through', not d.got and r == refused, (d.got, r, lg.text()))
    check('the log says what was refused and what to type', 'NOT ALLOWED, not sent: "/start left 60 30"' in lg.text() and '/allow heat  here first' in lg.text() and 'J26 UPDATE RESULT: NOT STARTED' in lg.text(), lg.text())
    lg.file('/stop left', '/status', '/power left normal', '/heatertest left', '/caltable right', '/ping', 'a note from a program'); time.sleep(3)
    check('stops, questions and notes always go through', [x.split(',')[2] for x in d.got] == list('XQWHKP') and '[NOTE] a note from a program' in lg.text(), (d.got, lg.text()))
    check('nothing refused: the list of refused lines is gone', not os.path.exists(os.path.join(out, 'send-to-dryer.refused.txt')))
    # ---- /allow heat, in the window
    n = len(d.got); lg.type('/allow heat'); time.sleep(1); lg.file('/start left 60 30', '/restart confirm', '/cal left 74.4', '/update 100 confirm'); time.sleep(1)
    check('/allow heat: a start goes through, restart, calibration and update do not', [x.split(',')[2] for x in d.got[n:]] == ['S'] and lg.text().count('NOT ALLOWED') == len(refused) - 2 + 3, (d.got[n:], lg.text()))
    n = len(d.got); lg.file('/start right 60 30', age=300); lg.file('/start right 60 30', age=-300)
    check('an old file, or one dated in the future, is not sent', len(d.got) == n, d.got[n:])
    lg.type('/allow off'); time.sleep(1); lg.file('/start right 60 30'); check('/allow off: refused again', len(d.got) == n, d.got[n:])
    check('"for this window" is not remembered', 'command_file' not in read(ini), read(ini))
    lg.type('/allow all always'); time.sleep(1); lg.end(); lg = Log(d, out, ini); lg.file('/restart confirm'); check('"always" is remembered by the next window', len(d.sent('B')) == 1, (d.got, read(ini)))
    lg.type('/allow off'); time.sleep(1); check('/allow off forgets it', 'command_file' not in read(ini), read(ini))
    # ---- an update brought new logger files and the window started again by itself
    for age, ok in ((5, True), (300, False)):
        lg.end()
        with open(ini, 'a') as f: f.write('command_file_once = heat %d\n' % (time.time() - age))
        lg = Log(d, out, ini); n = len(d.got); lg.file('/start right 60 30')
        check('started again after an update: /allow heat still counts' if ok else 'that permission is only good right after an update', (len(d.got) > n) == ok and 'command_file' not in read(ini), (d.got[n:], read(ini)))
        lg.file('/stop right')
    lg.file('/stop left'); time.sleep(2)

d = Dryer(); out = os.path.join(TMP, 'logs'); ini = os.path.join(TMP, 'settings.ini'); lg = Log(d, out, ini)
try:
    # ---- the command file before /allow
    if sys.argv[1:] != ['map']: file_part()
    # ---- the heater limit map
    n = len(d.got); m = start_map(out, 'left', 'steps', console=True); time.sleep(8)
    check('map: waits for your OK, sends nothing', len(d.got) == n and m.poll() is None and 'type  /allow heat  here' in lg.text(), (d.got[n:], lg.text()))
    lg.type('/allow heat'); check('map: goes on after /allow heat, with 10 minutes on the dryer\'s timer', wait(lambda: d.target[0] == 75, 30) and d.sent('S')[-1].split('*')[0].endswith(',0,75,10'), (d.got[n:], read(SAID), lg.text()[-1500:]))
    check('map: gives it new time every minute', wait(lambda: d.sent('M')[-1:] and d.sent('M')[-1].split('*')[0].endswith(',0,0,10'), 75), (d.got[n:], read(SAID)))
    close_window(m); t = time.time(); check('map: closing its window switches the heat off', wait(lambda: d.target[0] == 0, 8), d.got[n:]); print('      off after %.1f s' % (time.time() - t))
    try: m.wait(40); gone = True
    except subprocess.TimeoutExpired: gone = False; m.kill()
    check('map: its program is gone, and nothing was sent after the stop', gone and d.got[-1].split(',')[2] == 'X', d.got[-4:])
    # the log window is gone: the map must not say the chamber was told to stop
    m = start_map(out, 'left', 'steps'); check('map: runs again', wait(lambda: d.target[0] == 75, 20), d.got[-3:]); lg.end()
    said = m.communicate(timeout=120)[0]; check('log window gone: the map says the stop is NOT confirmed', 'NOT CONFIRMED' in said and 'within 10 minutes' in said and 'was told to stop' not in said, said)
    check('log window gone: the dryer still has its own short timer', 0 < d.left[0] <= 600, d.left)
    p = os.path.join(out, 'send-to-dryer.txt'); check('what waits for the next log window is only the stop', '/start' not in read(p) and '/stop left' in read(p), read(p))
    lg = Log(d, out, ini); check('and the next log window sends it', wait(lambda: d.target[0] == 0, 10), d.got[-3:]); lg.type('/allow heat'); time.sleep(1)
    # the dryer doesn't obey the stop
    m = start_map(out, 'left', 'steps'); wait(lambda: d.target[0] == 75, 20); d.deaf = True; time.sleep(1); d.fault = 1; said = m.communicate(timeout=120)[0]
    check('a stop that doesn\'t work is said, and was tried twice', 'NOT CONFIRMED' in said and len(d.sent('X')) >= 2, said); d.deaf = False; d.fault = 0; lg.file('/stop left')
    # the dryer stopped by itself: its message stays
    m = start_map(out, 'left', 'steps'); wait(lambda: d.target[0] == 75, 20); time.sleep(17); n = len(d.sent('X')); d.target[0] = d.left[0] = 0; said = m.communicate(timeout=60)[0]
    check('a chamber the dryer stopped itself: no /stop, so its message stays on the screen', len(d.sent('X')) == n and 'off already' in said, said)
    # somebody else's run is left alone
    d.target[0], d.left[0] = 60, 1800; n = len(d.got); said = start_map(out, 'left', 'steps').communicate(timeout=60)[0]
    check('a chamber you started yourself is left alone', d.target[0] == 60 and len(d.got) == n and 'already running' in said, (said, d.got[n:]))
    d.target[0] = d.left[0] = 0; time.sleep(2)
    # the map is killed outright: nobody sends a stop, the timer has to do it
    m = start_map(out, 'left', 'steps'); wait(lambda: d.target[0] == 75, 20); m.kill(); m.wait(); check('map killed: at most 10 minutes are left on the dryer\'s timer', 0 < d.left[0] <= 600, d.left)
finally: lg.end()
check('no program error in the log window', not any('Traceback' in read(os.path.join(TMP, f)) for f in os.listdir(TMP) if f.startswith('window')), [read(os.path.join(TMP, f))[-1500:] for f in os.listdir(TMP) if f.startswith('window')])
if not bad: shutil.rmtree(TMP, ignore_errors=True)
print('ALL PASS' if not bad else f'{len(bad)} FAILED: ' + '; '.join(bad)); sys.exit(bool(bad))
