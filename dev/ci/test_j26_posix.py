# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""The J26 log window on macOS and Linux: fauxpi.sh log, map, graphs and ports against a simulated serial port (a pty)
with a small made-up dryer behind it. Needs no dryer, adapter, firmware file or setup; about a minute.
  python3 test_j26_posix.py
Updates over the cable are in test_j26_bat.py and test_j26_loop.py, which need the emulator."""
import os, pty, re, select, shutil, signal, socket, subprocess, sys, tempfile, threading, time, tty, urllib.error, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); KIT = os.path.dirname(os.path.dirname(HERE)); MAC = sys.platform == 'darwin'
BASH = '/bin/bash' if MAC else 'bash'; LAP = os.path.join(KIT, 'J26 USB logger', 'laptop'); SH = os.path.join(KIT, 'fauxpi.sh')
TMP = tempfile.mkdtemp(prefix='j26posix-'); OUT = os.path.join(TMP, 'logs'); BIN = os.path.join(TMP, 'bin'); os.mkdir(OUT); os.mkdir(BIN); bad = []
sys.path[:0] = [LAP, os.path.join(KIT, 'tools')]
import fauxpi_bridge as fb, j26host, j26flash

def check(name, good, detail=''):
    print(('PASS  ' if good else 'FAIL  ') + name + ('' if good else '\n' + str(detail)[-3000:]), flush=True)
    if not good: bad.append(name)

class Dryer:
    """Sends status lines once a second and answers commands. Behind a link, like an adapter's name."""
    def __init__(self):
        self.link = os.path.join(TMP, 'adapter'); self.got = []; self.target = [0, 0]; self.power = [0, 0]; self.up = 100; self.on = True
        self.plug(); threading.Thread(target=self.talk, daemon=True).start(); threading.Thread(target=self.hear, daemon=True).start()
    def plug(self):
        self.m, self.s = pty.openpty(); tty.setraw(self.s); self.name = os.ttyname(self.s)
        if os.path.lexists(self.link): os.remove(self.link)
        os.symlink(self.name, self.link)
    def unplug(self):
        os.remove(self.link); m, s, self.m = self.m, self.s, None; time.sleep(0.5); os.close(s); os.close(m)
    def put(self, t):
        try: os.write(self.m, (t + '\r\n').encode())
        except (OSError, TypeError): pass
    def talk(self):
        while self.on:
            self.up += 1; ch = lambda c: '%d,%d,%d,%d,30,600,0' % (300 + c, 350, self.target[c], self.power[c])
            for c in (0, 1): self.put('$FP2,%d,%s' % (c, ','.join(['0', '300', '300', '300', '0', '350', '350', '1', '1', '50', str(self.target[c]), '50', '0', '0', '0', str(self.power[c] * 8), '1', '0', '600'])))
            self.put('$FP1,%d,0,%s,%s' % (self.up, ch(0), ch(1))); time.sleep(1)
    def hear(self):
        buf = b''
        while self.on:
            m = self.m                          # never blocked in a read: that would keep a pulled port open
            try: buf += os.read(m, 200) if select.select([m], [], [], 0.1)[0] else b''
            except (OSError, TypeError, ValueError): time.sleep(0.1); continue
            while b'\n' in buf:
                l, buf = buf.split(b'\n', 1); t = l.decode('ascii', 'replace').strip(); self.got.append(t); w = t.split('*')[0].split(',')
                if w[0] != '$FPC': continue
                op, c, v = w[2], int(w[3]), int(w[4])
                if op == 'S': self.target[c] = v
                if op == 'X': self.target[c] = 0
                if op == 'W': self.power[c] = v
                self.put('$FPA,%s,0' % w[1] + (',5' if op == 'P' else ''))

# stand-ins for the browser and the sleep helper: they write down how they were called
def tool(name, body):
    p = os.path.join(BIN, name); open(p, 'w').write('#!/bin/sh\n' + body); os.chmod(p, 0o755)
for n in ('open', 'xdg-open'): tool(n, 'echo "$@" >> "%s/opened"\n' % TMP)
for n, runs in (('caffeinate', 'sleep 300'), ('systemd-inhibit', 'cat')):      # (the real one runs cat too)
    tool(n, 'echo "$@" >> "%s/awake"\necho $$ >> "%s/awake.pid"\nexec %s\n' % (TMP, TMP, runs))
def free():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); n = s.getsockname()[1]; s.close(); return n
PHONE, PANEL = free(), free()
env = dict(os.environ, PATH=BIN + os.pathsep + os.environ['PATH'], FAUXPI_BRIDGE_SETTINGS=os.path.join(TMP, 'settings.ini'), FAUXPI_LOGS=OUT, DISPLAY=':9', PYTHONUNBUFFERED='1')
env.pop('FAUXPI_NO_BROWSER', None)
def read(p):
    try: return open(p, encoding='utf-8', errors='replace').read()
    except OSError: return ''
def log(): return ''.join(read(os.path.join(OUT, f)) for f in sorted(os.listdir(OUT)) if f.startswith('J26 LOG'))
def wait(words, seconds, where=log):
    end = time.time() + seconds
    while time.time() < end:
        if re.search(words, where()): return True
        time.sleep(0.2)
    return False
def alive(pid):
    try: os.kill(pid, 0); return 'Z' not in subprocess.run(['ps', '-o', 'stat=', '-p', str(pid)], capture_output=True, text=True).stdout
    except OSError: return False

def gone(pids, seconds=8):
    end = time.time() + seconds
    while any(map(alive, pids)) and time.time() < end: time.sleep(0.3)
    return not any(map(alive, pids))

class Window:
    """A terminal window with the log in it. close() is a click on its X."""
    def __init__(self, *args):
        self.text = b''; self.open = True; self.pid, self.fd = pty.fork()
        if not self.pid:
            for x in (signal.SIGINT, signal.SIGHUP, signal.SIGTERM): signal.signal(x, signal.SIG_DFL)      # also when this test runs in the background
            os.execvpe(BASH, [BASH, SH, *args], env)
        threading.Thread(target=self.read, daemon=True).start()
    def read(self):
        while self.open:
            try: self.text += os.read(self.fd, 4096) if select.select([self.fd], [], [], 0.1)[0] else b''
            except (OSError, ValueError): return
    def show(self): return self.text.decode('utf-8', 'replace')
    def type(self, t): os.write(self.fd, (t + '\n').encode())
    def ended(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            p, st = os.waitpid(self.pid, os.WNOHANG)
            if p: return st
            time.sleep(0.2)
        return None
    def close(self): self.open = False; time.sleep(0.5); os.close(self.fd)
LOG = ['log', '--out', OUT, '--port', os.path.join(TMP, 'adapter'), '--phone-port', str(PHONE), '--panel-port', str(PANEL)]
def web(port, path, data=None, head={}):
    r = urllib.request.Request('http://127.0.0.1:%d%s' % (port, path), data=data, headers=head)
    try:
        with urllib.request.urlopen(r, timeout=5) as a: return a.status, a.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e: return e.code, ''

d = Dryer()
# ---- the log window
w = Window(*LOG)
check('the log runs from fauxpi.sh', wait(r'\$FP1,', 20), w.show())
check('sleep is held off, and the lid is mentioned', ('caffeinate' if MAC else 'idle:sleep') in ('caffeinate ' if MAC else '') + read(TMP + '/awake') and 'lid' in w.show(), read(TMP + '/awake') + w.show())
w.type('probe says 61.5'); w.type('/ping'); check('typed note and command', wait(r'\[NOTE\] probe says 61\.5', 5) and wait(r'ANSWER ping: OK', 5), log())
w.type('/help'); check('help names the Mac and Linux command', wait(r'bash fauxpi\.sh map', 5, w.show) and 'limit map.bat' not in w.show(), w.show())
w.type('/panel'); check('the remote panel opens in the browser', wait(r'http://127\.0\.0\.1:%d/' % PANEL, 5, lambda: read(TMP + '/opened')), read(TMP + '/opened') + w.show())
check('the panel page answers', web(PANEL, '/')[0] == 200)
KEY = b'{"key":"none","down":true}'; J = {'Content-Type': 'application/json'}; OWN = 'http://127.0.0.1:%d' % PANEL
check("the panel's own page may press buttons", web(PANEL, '/api/key', KEY, dict(J, Origin=OWN))[0] == 200)
for n, h in (('a type that only mentions JSON', {'Content-Type': 'text/plain; application/json'}), ('another page', dict(J, Origin='http://example.com')),
             ('a page on another port', dict(J, Origin='http://127.0.0.1:1')), ('another host name', dict(J, Host='example.com'))):
    check('the panel refuses ' + n, web(PANEL, '/api/key', KEY, h)[0] == 403)
check('the panel state is not for other pages', web(PANEL, '/api/state', head={'Sec-Fetch-Site': 'cross-site'})[0] == 403)
code = re.search(r'access code (\d{6})', w.show()); check('the phone page answers', bool(code) and web(PHONE, '/')[0] == 200, w.show())
check('the access code is not in the log', not code or code.group(1) not in log(), log())
# ---- one program at a time on the cable
try: fb._serial().serial_for_url(d.name, exclusive=True).close(); e = None
except Exception as x: e = x
check('a second program is told the cable is in use', j26host.why(e) == 'in use', repr(e))
asked = []
def ask(t): asked.append(t); raise KeyboardInterrupt
try: j26flash.open_link(d.name, ask)
except KeyboardInterrupt: pass
check('an update started by hand asks to close the log window', asked and 'Close that window' in asked[0], asked)
# ---- the adapter is pulled and put back under another name
d.unplug(); check('adapter pulled: noticed', wait(r'lost the USB adapter', 10), log()); d.plug()
n = len(log()); check('adapter back: the log goes on', wait(r'is back', 15) and wait(r'\$FP1,', 10, lambda: log()[n:]), log()[n:])
# ---- the heater limit map in a second terminal
w.type('/allow heat'); m = Window('map', 'left', 'steps'); check('map: commands reach the dryer through the log window', wait(r'\$FPC,\d+,S,0,75,', 25, lambda: '\n'.join(d.got)), m.show() + '\n'.join(d.got))
m.close(); check('map: closing its window stops the chamber', wait(r'\$FPC,\d+,X,0,', 15, lambda: '\n'.join(d.got)) and m.ended(10) is not None, '\n'.join(d.got))
# ---- closing the window
helper = [int(x) for x in read(TMP + '/awake.pid').split()]
w.close(); st = w.ended(20); check('window closed: the program ends', st is not None, st)
def graphs(): g = os.path.join(OUT, 'graphs'); return os.listdir(g) if os.path.isdir(g) else []
def made(): return any(x.startswith('SESSION') for x in graphs()) and 'session-open.json' not in graphs() and 'SESSION' in read(TMP + '/opened')
end = time.time() + 20                      # the shell is gone at once; the log program behind it still makes its graphs
while not made() and time.time() < end: time.sleep(0.2)
names = graphs()
check('window closed: totals are in the log, graphs are made', 'USB log stopped. Totals' in log() and any(x.startswith('SESSION') for x in names) and 'session-open.json' not in names, str(names) + log()[-800:])
check('the graph opens in the browser', 'SESSION' in read(TMP + '/opened'), read(TMP + '/opened'))
if MAC:                                     # the real caffeinate ends by itself (-w); this stand-in only sleeps
    for p in helper: os.kill(p, signal.SIGTERM)
else: check('window closed: the sleep helper is gone too', helper and gone(helper), helper)
# ---- Ctrl+C
w = Window(*LOG); n = len(log()); wait(r'\$FP1,', 20, lambda: log()[n:]); os.write(w.fd, b'\x03'); st = w.ended(20)
check('Ctrl+C: ends normally', st == 0 and 'Traceback' not in w.show(), str(st) + w.show()[-1500:])
r = subprocess.run([BASH, SH, 'graphs', time.strftime('%Y-%m-%d'), '--out', OUT], capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL); check("graphs from a day's log", r.returncode == 0 and 'Graphs written' in r.stdout, r.stdout + r.stderr)
r = subprocess.run([BASH, SH, 'ports'], capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL); check('list of ports runs', r.returncode == 0 and 'Traceback' not in r.stderr, r.stdout + r.stderr)
d.on = False
# ---- a line printed after the window is gone, but before its signal arrives
code = """import os, pty, signal, sys
sys.path.insert(0, sys.argv[1]); import j26host
m, s = pty.openpty(); os.dup2(s, 1); os.close(m); os.close(s); j26host.close_is_ctrl_c()
try: print('a status line', flush=True); os.kill(os.getpid(), signal.SIGHUP); signal.pause()
except KeyboardInterrupt: sys.exit(7)"""
p = subprocess.run([sys.executable, '-c', code, LAP], capture_output=True, text=True, timeout=20)
check('window closed while a line is printed: still ends normally', p.returncode == 7, (p.returncode, p.stderr))
# ---- the real sleep helper goes away with the program, even a killed one
code = "import sys, time; sys.path.insert(0, sys.argv[1]); import j26host; print(j26host.keep_awake(), j26host._awake.pid if j26host._awake else 0, flush=True); time.sleep(60)"
p = subprocess.Popen([sys.executable, '-c', code, LAP], stdout=subprocess.PIPE, text=True); ok, pid = p.stdout.readline().split(); p.kill(); p.wait()
if ok == 'True': check('real sleep helper: gone after the program was killed', gone([int(pid)]), pid)
else: print('skip  real sleep helper: this computer refuses it (no desktop session)')
shutil.rmtree(TMP, ignore_errors=True)
print('ALL PASS' if not bad else f'{len(bad)} FAILED: ' + '; '.join(bad)); sys.exit(bool(bad))
