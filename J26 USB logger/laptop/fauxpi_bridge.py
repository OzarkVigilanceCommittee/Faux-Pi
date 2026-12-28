# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Faux Pi bridge tool for the laptop. Talks to the ESP32 J26 bridge over Wi-Fi.

  python fauxpi_bridge.py log                    keep a log of every line the dryer sends (runs until closed)
  python fauxpi_bridge.py status                 what the dryer is doing right now
  python fauxpi_bridge.py start left 100 480     start a chamber: temperature C, minutes
  python fauxpi_bridge.py stop left
  python fauxpi_bridge.py temp right 90          change the running temperature
  python fauxpi_bridge.py time right 120         change the minutes left
  python fauxpi_bridge.py ping                   does the dryer take commands?
  python fauxpi_bridge.py usb-log                keep a log through a 3.3 V USB-TTL adapter on J26 (no ESP32);
                                                 type /help in its window for dryer commands over the same cable
  python fauxpi_bridge.py ports                  list the USB serial ports (COM ports) this computer sees
  python fauxpi_bridge.py graphs [YYYY-MM-DD [YYYY-MM-DD]]   graph pages for a day (or a range) from the J26 logs
On macOS and Linux:  bash fauxpi.sh log | graphs | ports  in the kit folder starts this for you.
Options: --host fauxpi-bridge.local   --out <log folder>   --key <control password>
         --port COM5 (usb-log; otherwise picked by itself and remembered)
Logs go to Desktop\\FauxPi\\J26 logs unless bridge-settings.ini or --out says otherwise.

The control password never goes over the Wi-Fi: each command is signed with it (HMAC-SHA256 over a
one-time number the bridge hands out). It is remembered in bridge-settings.ini in your own settings
folder (Windows: %APPDATA%\\FauxPi; Mac/Linux: ~/.config/fauxpi), never inside the FauxPi folder,
so it can't end up in a zip, a shared folder or GitHub.

Logs (one file per day, in the log folder):
  J26 LOG <date>.txt       every line, with the time it reached the bridge, plus bridge events
  J26 STATUS <date>.csv    the status lines as a table (temperatures in C)
The logger asks the bridge for everything after the last line it has, so a Wi-Fi drop or closing
the logger for a while loses nothing as long as the bridge's memory hasn't wrapped (hours).
Standard library only, plus pyserial 3.5 (BSD license, kept in third_party\\ next to this file) for usb-log.

usb-log: listens, and sends nothing unless you type a command that starts with "/" (see USB_HELP):
the same J26 commands as the bridge ($FPC ... -> $FPA answer), one at a time, resent once if the answer
doesn't come, never a blind second start. Needs the adapter's TXD wired to J26 RX. Anything else typed
into its window and ended with Enter goes into the J26 LOG as a [NOTE] line with the time. Same log files as the bridge logger, plus
[LOGGER] notes for cable drops, silence, garbled lines, missed status lines and a 15-minute summary.
Phone page (j26phone.py next to this file): watch the live log and add notes from a phone on the same home Wi-Fi.
The window shows the address and a 6-digit access code. Home network only, notes only (never dryer commands).
Turn it off with --no-phone; another port with --phone-port 8767.
Command file: another program (the heater limit map, for example) can leave commands in send-to-dryer.txt in the log
folder. Until you type /allow in the window, only stops and questions are taken from it: nothing in a file, a synced
folder or a script can start heat, change a setting or start an update without that.
Remote panel (j26panel.py + panel.html next to this file): the dryer's screen and buttons in a browser window on
this laptop, over the same cable. Type /panel to open it. This laptop only (127.0.0.1:8768). Needs dryer firmware
with J26 command set 3. Turn it off with --no-panel.
It keeps the computer from going to sleep by itself while it runs (the screen may still turn off).
"""
import argparse, configparser, queue, threading, datetime, hashlib, hmac, json, os, shutil, sys, time, urllib.error, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
WIN = os.name == 'nt'
if not WIN:                # macOS and Linux: sleep, browser, port names, closing the window
    if HERE not in sys.path: sys.path.insert(0, HERE)
    import j26host
OLD_SETTINGS = os.path.join(HERE, 'bridge-settings.ini')      # where 0.1.dev kept it (inside the kit folder)

def settings_path():
    """bridge-settings.ini in the user's own settings folder, outside the FauxPi folder."""
    if os.environ.get('FAUXPI_BRIDGE_SETTINGS'): return os.environ['FAUXPI_BRIDGE_SETTINGS']
    base = os.environ.get('APPDATA') if os.name == 'nt' else None
    d = os.path.join(base, 'FauxPi') if base else os.path.join(os.path.expanduser('~'), '.config', 'fauxpi')
    return os.path.join(d, 'bridge-settings.ini')
SETTINGS = settings_path()
CH = {'left': 0, 'l': 0, '0': 0, 'right': 1, 'r': 1, '1': 1}
CSV_HEAD = ('time,dryer uptime s,faults,L chamber C,L heater C,L target C,L power %,L humidity %,L time left s,'
            'L anneal stage,R chamber C,R heater C,R target C,R power %,R humidity %,R time left s,R anneal stage\n')

# Full status line (dryer firmware with $FP2/$FP3/$FP4): every value the dryer keeps, one row per second in
# "J26 FULL <day>.csv". (line field, column name, divide by). Field names match tools\uartstat.py.
FP2_NAMES = ['ms', 'air', 'air factory', 'rh x10', 'aht status', 'heater', 'heater filtered', 'ntc adc',
             'ntc ohms', 'setting C', 'target C', 'regulate to C', 'warm-up', 'trend', 'factory power /800',
             'heater output /800', 'fan', 'running', 'time left s']
FP3_NAMES = ['ms', 'cc element C', 'cc air C', 'cc sensor C', 'cc room C', 'cc peak ahead C',
             'cc power x1000', 'cc mode', 'anneal phase', 'anneal target C', 'anneal goal C',
             'anneal soak half-hours', 'anneal step ticks', 'anneal hold s', 'anneal soak s']
FP4_NAMES = ['ms', 'faults', 'selected chamber', 'screen page', 'keys', 'settings', 'port B', 'j26 commands']
DETAIL_NAMES = {'FP2': FP2_NAMES, 'FP3': FP3_NAMES, 'FP4': FP4_NAMES}
HEX_FIELDS = ('keys', 'settings', 'j26 commands')
CHAMBER_COLS = [   # per chamber, written as "L ..." then "R ..."
    ('FP2', 'air', 'air C', 10), ('FP2', 'air factory', 'air C factory formula', 10),
    ('FP2', 'rh x10', 'humidity %', 10), ('FP2', 'aht status', 'air sensor status', 1),
    ('FP2', 'heater', 'heater C', 10), ('FP2', 'heater filtered', 'heater C filtered', 10),
    ('FP2', 'ntc adc', 'heater sensor ADC', 1), ('FP2', 'ntc ohms', 'heater sensor ohms', 1),
    ('FP2', 'setting C', 'setting C', 1), ('FP2', 'target C', 'target C', 1),
    ('FP2', 'regulate to C', 'regulates to C', 1), ('FP2', 'warm-up', 'warm-up flag', 1),
    ('FP2', 'trend', 'trend code', 1), ('FP2', 'factory power /800', 'factory power %', 8),
    ('FP2', 'heater output /800', 'heater output %', 8), ('FP2', 'fan', 'fan', 1),
    ('FP2', 'running', 'run flag', 1), ('FP2', 'time left s', 'time left s', 1),
    ('FP3', 'cc element C', 'CC model element C', 10), ('FP3', 'cc air C', 'CC model air C', 10),
    ('FP3', 'cc sensor C', 'CC model reading C', 10), ('FP3', 'cc room C', 'CC learned room C', 10),
    ('FP3', 'cc peak ahead C', 'CC peak ahead C', 10), ('FP3', 'cc power x1000', 'CC power %', 10),
    ('FP3', 'cc mode', 'CC mode', 1), ('FP3', 'anneal phase', 'anneal stage', 1),
    ('FP3', 'anneal target C', 'anneal target C', 1), ('FP3', 'anneal goal C', 'anneal goal C', 1),
    ('FP3', 'anneal soak half-hours', 'anneal soak half-hours', 1), ('FP3', 'anneal step ticks', 'anneal step ticks', 1),
    ('FP3', 'anneal hold s', 'anneal hold s', 1), ('FP3', 'anneal soak s', 'anneal soak s', 1)]
DRYER_COLS = [('faults', 'faults (FP4)'), ('selected chamber', 'selected chamber'), ('screen page', 'screen page'),
              ('keys', 'keys hex'), ('settings', 'saved settings hex'), ('port B', 'port B outputs'),
              ('j26 commands', 'J26 command state hex')]
FULL_HEAD = ('time,dryer uptime s,faults,L chamber C,L heater C,L target C,L power %,L humidity %,L time left s,'
             'L anneal stage,R chamber C,R heater C,R target C,R power %,R humidity %,R time left s,R anneal stage,'
             + ','.join('%s %s' % (side, col) for side in 'LR' for _, _, col, _ in CHAMBER_COLS) + ','
             + ','.join(col for _, col in DRYER_COLS) + '\n')

def parse_detail(text):
    """'$FP2,ch,...' / '$FP3,ch,...' / '$FP4,...' -> (kind, chamber or None, {name: value}), or None."""
    p = text.strip().split(',')
    kind = p[0][1:]
    names = DETAIL_NAMES.get(kind)
    if not names: return None
    ch = None
    try:
        if kind in ('FP2', 'FP3'):
            ch = int(p[1]); p = p[1:]
            if ch not in (0, 1): return None
        vals = p[1:]
        if len(vals) != len(names): return None
        out = {}
        for n, v in zip(names, vals):
            if n in HEX_FIELDS:
                int(v, 16); out[n] = v
            else: out[n] = int(v)
    except ValueError: return None
    return kind, ch, out

def _fmt(v, div):
    if v is None: return ''
    if isinstance(v, str): return "'" + v      # keep hex text as text in spreadsheets
    if div == 1: return str(v)
    if div == 8: return '%.1f' % (v / 8)       # 0..800 steps -> %
    return ('%.3f' if div == 1000 else '%.1f') % (v / div)

def default_logs():
    """FauxPi\\J26 logs: the FauxPi folder this script sits in, else Desktop\\FauxPi (for copies kept
    outside it), else in the J26 USB logger folder."""
    d = HERE
    while True:
        if os.path.basename(d).lower() == 'fauxpi': return os.path.join(d, 'J26 logs')
        up = os.path.dirname(d)
        if up == d: break
        d = up
    home = os.environ.get('USERPROFILE') or os.path.expanduser('~')
    for desk in (os.path.join(home, 'Desktop'), os.path.join(home, 'OneDrive', 'Desktop')):
        if os.path.isdir(os.path.join(desk, 'FauxPi')): return os.path.join(desk, 'FauxPi', 'J26 logs')
    return os.path.join(os.path.dirname(HERE), 'J26 logs')

def settings():
    if os.path.exists(OLD_SETTINGS) and not os.path.exists(SETTINGS):   # move an old one out of the kit folder
        os.makedirs(os.path.dirname(SETTINGS), exist_ok=True); shutil.move(OLD_SETTINGS, SETTINGS)
    c = configparser.ConfigParser(); c.read(SETTINGS)
    if 'bridge' not in c: c['bridge'] = {}
    return c

def save_settings(cfg):
    os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
    with open(SETTINGS, 'w') as f: cfg.write(f)

def http(host, path, data=None, timeout=10):
    url = 'http://%s%s' % (host, path)
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r: return r.status, r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode('utf-8', 'replace')

# ---------------- logger ----------------
class Logger:
    def __init__(self, host, out, poll=2.0, echo=True):
        self.host, self.out, self.poll, self.echo = host, out, poll, echo
        os.makedirs(out, exist_ok=True)
        self.state_file = os.path.join(out, 'logger-state.json')
        try: self.state = json.load(open(self.state_file))
        except Exception: self.state = {'boot': None, 'last': 0}
        self.online = None

    def _save(self):
        tmp = self.state_file + '.tmp'
        json.dump(self.state, open(tmp, 'w')); os.replace(tmp, self.state_file)

    # A log file can be locked for a moment by another program (a Drive/backup copy, antivirus). That never
    # stops the logger: the lines wait in memory and are written, in order, once the file is free again.
    LOCK_TRIES, LOCK_WAIT, LOCK_BACKOFF = 5, 0.04, 5.0    # first try lasts 0.16 s at most, then one try every 5 s
    _io = threading.RLock()                               # one writer at a time (main loop / window closing)

    def _try_write(self, path):
        """Write everything held for one file. False if the file is still locked (nothing is lost)."""
        h = self._held[path]
        try:
            new = not os.path.exists(path)
            with open(path, 'a', encoding='utf-8') as f:
                f.write((h['head'] if new and h['head'] else '') + ''.join(h['lines']))
        except OSError: return False
        del self._held[path]
        if h['locked']: print('[LOGGER] %s is writable again; held lines saved.' % os.path.basename(path), flush=True)
        return True

    def _append(self, path, text, head=None):
        """Add text to a log file, and write whatever other files (any day) still have waiting."""
        with self._io:
            held = self.__dict__.setdefault('_held', {})
            h = held.setdefault(path, {'head': head, 'lines': [], 'locked': False, 'next': 0})
            h['lines'].append(text)
            if not h['locked']:
                for i in range(self.LOCK_TRIES):
                    if i: time.sleep(self.LOCK_WAIT)
                    if self._try_write(path): break
                else:
                    h['locked'] = True; h['next'] = time.monotonic() + self.LOCK_BACKOFF
                    print('[LOGGER] %s is locked by another program; holding lines and retrying.'
                          % os.path.basename(path), flush=True)
            for q in list(held):
                if time.monotonic() >= held[q]['next'] and not self._try_write(q):
                    held[q]['next'] = time.monotonic() + self.LOCK_BACKOFF

    def flush_held(self, wait=5.0):
        """The logger is stopping: write the held lines, trying for up to `wait` seconds. Returns lines not saved."""
        end = time.monotonic() + wait
        while True:
            with self._io:
                held = self.__dict__.get('_held', {})
                for q in list(held): self._try_write(q)
                left = {q: sum(t.count('\n') for t in h['lines']) for q, h in held.items()}
            if not left or time.monotonic() >= end: break
            time.sleep(0.1)
        for q, n in left.items():
            print('[LOGGER] %s is still locked: %d lines LOST.' % (os.path.basename(q), n), flush=True)
        return sum(left.values())

    def _write(self, when, text, fp1=None, detail=None, raw_only=False):
        day = when.strftime('%Y-%m-%d')
        stamp = when.strftime('%Y-%m-%d %H:%M:%S.') + '%03d' % (when.microsecond // 1000)
        if detail is not None or raw_only:
            # $FP2/$FP3/$FP4/$FPR: every line as received in "J26 RAW <day>.txt" (keeps the LOG readable);
            # the values go into the next FULL row
            self._append(os.path.join(self.out, 'J26 RAW %s.txt' % day), '%s  %s\n' % (stamp, text))
            if detail is not None:
                kind, ch, vals = detail
                if not hasattr(self, 'latest'): self.latest = {}
                self.latest[(kind, ch)] = vals
            return
        self._append(os.path.join(self.out, 'J26 LOG %s.txt' % day), '%s  %s\n' % (stamp, text))
        if getattr(self, 'phone', None) is not None: self.phone.add(stamp, text)
        if fp1 is not None:
            cells = [stamp, fp1[0], fp1[1]]
            for c in (0, 1):
                t, h, s, pw, rh, left, ph = fp1[2 + 7 * c: 9 + 7 * c]
                cells += ['%.1f' % (t / 10), '%.1f' % (h / 10), s, pw, rh, left, ph]
            self._append(os.path.join(self.out, 'J26 STATUS %s.csv' % day),
                         ','.join(str(x) for x in cells) + '\n', CSV_HEAD)
            head = CSV_HEAD
            if getattr(self, 'latest', None):
                for c in (0, 1):
                    for kind, name, _, div in CHAMBER_COLS:
                        cells.append(_fmt(self.latest.get((kind, c), {}).get(name), div))
                for name, _ in DRYER_COLS:
                    cells.append(_fmt(self.latest.get(('FP4', None), {}).get(name), 1))
                self._append(os.path.join(self.out, 'J26 FULL %s.csv' % day),
                             ','.join(str(x) for x in cells) + '\n', FULL_HEAD)
                self.latest = {}      # a missing detail line leaves blank cells next second, never old values
                head = FULL_HEAD
            if getattr(self, 'graph', None) is not None:
                self.graph.add(when, head.rstrip('\n').split(','), cells)
        elif getattr(self, 'graph', None) is not None and (text.startswith(('[NOTE] ', '[TYPED] '))
                                                            or 'the dryer restarted' in text):
            self.graph.note(when, text.replace('[LOGGER] ', ''))
        if self.echo: print('%s  %s' % (stamp, text), flush=True)

    def note(self, text): self._write(datetime.datetime.now(), '[LOGGER] ' + text)

    def once(self):
        """One poll. Returns the number of new lines written."""
        try:
            code, body = http(self.host, '/api/lines?since=%d&max=1000' % self.state['last'], timeout=8)
            if code != 200: raise IOError('HTTP %d' % code)
        except Exception as e:
            if self.online is not False: self.note('no connection to the bridge (%s); will keep trying' % (e,))
            self.online = False
            return 0
        got = datetime.datetime.now()
        if self.online is False: self.note('connected to the bridge again')
        self.online = True
        lines = body.split('\n')
        head = dict(kv.split('=') for kv in lines[0][1:].split())
        boot, first, last, now = (int(head[k]) for k in ('boot', 'first', 'last', 'now'))
        if self.state['boot'] != boot:
            if self.state['boot'] is not None: self.note('the bridge restarted (its memory starts fresh)')
            self.state = {'boot': boot, 'last': 0}; self._save()
            return self.once()
        return self._take(lines, got, now, first)

    def _take(self, lines, got, now, first):
        if self.state['last'] and first > self.state['last'] + 1:
            self.note('GAP: %d lines lost (the bridge memory wrapped while the laptop was away)'
                      % (first - self.state['last'] - 1))
        n = 0
        for l in lines[1:]:
            if not l: continue
            p = l.split('\t', 4)
            if len(p) != 5: continue
            seq, ms, ep, d, text = int(p[0]), int(p[1]), int(p[2]), p[3], p[4]
            if seq <= self.state['last']: continue
            when = datetime.datetime.fromtimestamp(ep) if ep else got - datetime.timedelta(milliseconds=now - ms)
            fp1 = None
            if d == 'R' and text.startswith('$FP1,'):
                try:
                    v = [int(x) for x in text[5:].split(',')]
                    if len(v) == 16: fp1 = v
                except ValueError: pass
            tag = {'R': '', 'T': '[SENT] ', 'E': '[BRIDGE] '}.get(d, '')
            det = parse_detail(text) if d == 'R' and text[:4] in ('$FP2', '$FP3', '$FP4') else None
            if det or (d == 'R' and text.startswith('$FPR,')):
                self._write(when, '#%d %s' % (seq, text), detail=det, raw_only=not det)
            else:
                self._write(when, '#%d %s%s' % (seq, tag, text), fp1)
            self.state['last'] = seq; n += 1
        if n: self._save()
        return n

    def run(self):
        self.note('logging %s to %s' % (self.host, self.out))
        try:
            while True:
                n = self.once()
                if n < 1000: time.sleep(self.poll)
        finally: self.flush_held()

# ---------------- graphs (j26graph.py beside this file) ----------------
def _graphs():
    if HERE not in sys.path: sys.path.insert(0, HERE)
    import j26graph
    return j26graph

def open_file(path):
    """Open a graph page in the default browser."""
    if os.environ.get('FAUXPI_NO_BROWSER'): return            # automated tests
    try:
        if WIN: os.startfile(path)          # noqa  (Windows only)
        else: j26host.open_page(os.path.abspath(path))
    except Exception: pass

def make_day_graphs(out, days, show=True):
    """Graph pages for whole days from the CSV files ("Make graphs from a day's log.bat", bash fauxpi.sh graphs)."""
    g = _graphs()
    rec = g.from_logs(out, days[0], days[-1])
    label = 'DAY %s' % days[0].strftime('%Y-%m-%d') + ('' if len(days) == 1 else ' to %s' % days[-1].strftime('%Y-%m-%d'))
    path = g.session_pages(rec, os.path.join(out, 'graphs'), label)
    if not path:
        print('No status lines in the J26 logs for %s (folder: %s).' % (label[4:], out)); return None
    print('Graphs written: %s (and one RUN page per heat run, same folder).' % path)
    if show: open_file(path)
    return path

# ---------------- USB-TTL logger (no bridge: a 3.3 V USB-TTL adapter straight on J26) ----------------
J26_BAUD = 115200     # the speed is set inside the dryer firmware (uartstat); the laptop can't choose another
TTL_VIDS = {0x0403: 'FTDI', 0x10C4: 'Silicon Labs CP210x', 0x1A86: 'WCH CH340', 0x067B: 'Prolific PL2303'}
SUMMARY_S = 15 * 60

def _serial():
    tp = os.path.join(HERE, 'third_party')
    if tp not in sys.path: sys.path.insert(0, tp)
    import serial, serial.tools.list_ports
    return serial

def usb_ports():
    """[(port, description, vid)] for every USB serial port, lowest COM number first."""
    s = _serial()
    def num(n):
        d = ''.join(ch for ch in n if ch.isdigit())
        return (int(d) if d else 0, n)
    found = sorted(((p.device, p.description or '', p.vid) for p in s.tools.list_ports.comports() if p.vid is not None),
                   key=lambda x: num(x[0]))
    return found if WIN else [(j26host.steady_name(d), t, v) for d, t, v in found]

def show_ports():
    ports = usb_ports()
    if not ports: print('No USB serial ports. Is the USB-TTL adapter plugged in (and its driver installed)?' if WIN else '\n'.join(j26host.no_port())); return
    for dev, desc, vid in ports:
        print('%-8s %s%s' % (dev, desc, '  [USB-TTL chip: %s]' % TTL_VIDS[vid] if vid in TTL_VIDS else ''))

def pick_port(cfg):
    """The adapter's COM port: the remembered one if it's plugged in, else the only USB-TTL one, else ask."""
    if 'usb' not in cfg: cfg['usb'] = {}
    ports = usb_ports()
    saved = cfg['usb'].get('port')
    if saved and saved in [p[0] for p in ports]: return saved
    ttl = [p for p in ports if p[2] in TTL_VIDS]
    pool = ttl if len(ttl) == 1 else ports
    if not pool: return None
    if len(pool) == 1: choice = pool[0][0]
    else:
        print('More than one USB serial port. Which one is the USB-TTL adapter on J26?')
        for i, (dev, desc, vid) in enumerate(pool, 1): print('  %d  %s  %s' % (i, dev, desc))
        while True:
            a = input('Type its number and press Enter: ').strip()
            if a.isdigit() and 1 <= int(a) <= len(pool): choice = pool[int(a) - 1][0]; break
    cfg['usb']['port'] = choice; save_settings(cfg)
    return choice

def keep_awake():
    """Ask the computer not to sleep while the log runs (released when this program ends). False if it refused."""
    if not WIN: return j26host.keep_awake()
    import ctypes
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)   # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
    return True

def readout(v, fan=(None, None)):
    """Short plain-text line from one $FP1 status line, for the window."""
    out = []
    for c, name in ((0, 'Left'), (1, 'Right')):
        t, h, s, pw, rh, left, ph = v[2 + 7 * c: 9 + 7 * c]
        f = '' if fan[c] is None else (', fan on' if fan[c] else ', fan off')
        if s: out.append('%s %.1f C (set %d, heater %.1f, power %d%%%s, %dh%02dm left%s)'
                         % (name, t / 10, s, h / 10, pw, f, left // 3600, left % 3600 // 60, ', anneal stage %d' % ph if ph else ''))
        else: out.append('%s off %.1f C' % (name, t / 10))
    return '  |  '.join(out) + ('  |  FAULTS %d' % v[1] if v[1] else '')

USB_HELP = """Commands (type them here and press Enter; the dryer checks every one itself):
  /ping                    does the dryer take commands? (needs the TXD -> J26 RX wire)
  /start left 60 30        start a chamber: temperature C (45-100), minutes (1-2880)
  /temp left 70            change the running temperature
  /time left 10            change the minutes left
  /stop left               stop a chamber (always allowed)
 Test controls (dryer firmware with test controls; older firmware answers "unknown command"):
  /status                  what the dryer reports: heat level, faults, screen, calibration points
  /cal right 74.4          calibrate: the probe reads 74.4 C now (same as CAL on the screen, to 0.1 C)
  /caltable right          list a chamber's calibration points
  /clearcal right confirm  clear a chamber's calibration points
  /restart confirm         restart the dryer, like unplugging it (clears E3; a running chamber stops)
  (left or right; l and r work too)
 Heater limit test (NEVER RUN ON A REAL DRYER. For the developer; leave it alone):
  /elemlimit left 134      let the heater go up to 134 C (130-136) instead of the normal limit. The chamber
                           must be running at 90 C or more: start it first. At 137 C the dryer stops it.
  /elemlimit left normal   back to the normal limit (also happens at every stop and restart)
 Update over this cable (dryer with the J26 updater; both chambers off; about 1 to 4 minutes):
  /update 100 confirm      put this kit's build on the dryer, at that heat level (90, 95 or 100). The old build
                           comes back by itself if the new one doesn't run steadily.
  /undoupdate confirm      back to the build from before the last update
 Heater limit map (dryer firmware with command set 5; the tool "Heater limit map.bat" sends these for you):
  /power left 40           give the heater exactly 40 % (15-100) instead of the normal control. The chamber must
                           be running at 90 C or more. Ends by itself after 60 s without another /power, at a
                           135 C heater, and near the setting. All safety stops stay on.
  /power left normal       back to the normal control
 Heater test (dryer firmware with command set 5; same as tESt on the dryer's screen; about an hour, no filament inside):
  /heatertest left               the limits the dryer found for this chamber's heater, and whether a test is running
  /heatertest left start confirm start it: both chambers off, the chamber under 50 C, lid closed
  /heatertest left stop          end it early (any key on the dryer does the same)
  /heatertest left practice      for testing the kit: switches a running chamber's heat off for 40 s, as a heater
                                 that cuts itself out does. The dryer should notice and lower its limit.
  /heatertest left forget confirm  forget the limits found for this chamber
  /heatertest left fault confirm   for testing the kit: a practice E3 on this chamber. Only this chamber stops.
                                 /restart confirm (or unplugging) clears it
 Remote panel (dryer firmware with command set 3 or later):
  /panel                   open the dryer's screen and buttons in a browser window on this laptop
 Commands from other programs (the file send-to-dryer.txt in the logs folder; the heater limit map uses it):
  /allow                   what that file may do now. At first: only stop a chamber and ask questions
  /allow heat              also start chambers and change a run, until this window closes
  /allow all               also updates, restarts and calibration, until this window closes
  /allow heat always       the same, remembered on this computer (also: /allow all always)
  /allow off               back to only stops and questions, also after "always"
Anything typed without a / at the front is a note in the log."""
if not WIN: USB_HELP = USB_HELP.replace('the tool "Heater limit map.bat"', '"bash fauxpi.sh map" in a second terminal')
GRAPHS_AGAIN = '"Make graphs from a day\'s log.bat"' if WIN else '"bash fauxpi.sh graphs"'
USB_OPS = {'ping': 'P', 'start': 'S', 'stop': 'X', 'temp': 'T', 'time': 'M',
           'status': 'Q', 'cal': 'C', 'caltable': 'K', 'clearcal': 'Z', 'restart': 'B', 'elemlimit': 'E', 'power': 'W', 'heatertest': 'H'}
NO_RESEND = 'CZBH'         # writes flash, restarts or starts a test: never sent twice blindly
HEAT_DO = ('', 'start', 'stop', 'practice', 'forget', 'fault')
OLD_CMD, OLD_FILE = 30, 120  # seconds: a typed command / a send-to-dryer.txt older than this is not sent
MAY = {'off': 0, 'heat': 1, 'all': 2}      # what send-to-dryer.txt may do: stops and questions, heat, everything
MAY_WORDS = ('only stop a chamber and ask questions', 'start chambers and change a run, but not update, restart or calibrate',
             'send every command, updates too')
CONFIRM = 4321             # the dryer wants this number with /clearcal and /restart
CAL_LOW, CAL_HIGH = 20.0, 110.0
USB_MEANING = ("OK", "bad line or checksum", "bad chamber", "temperature out of range", "minutes out of range",
               "chamber already running", "chamber not running", "dryer reports a fault", "panel menu in use",
               "unknown command", "annealing", "remote limit: that would make this run longer than 48 hours",
               "saving to flash failed (the old points are still there; try again)", "needs the word confirm",
               "calibration change too big (more than -8 / +15 C at this point): check the probe",
               "a safety stop is showing on the dryer: read it, then press a key on that chamber or send /stop",
               "the heater limit test and fixed power only work at settings of 90 C and up",
               "the chamber is too warm: the heater test starts under 50 C")
ANSWER_HINT = {('E', 9): ' (the heater limit test needs dryer firmware with command set 4)',
               ('E', 6): ': start it first, then set the limit', ('E', 3): ': 130 to 136 C, or normal',
               ('W', 9): ' (fixed power needs dryer firmware with command set 5)', ('W', 6): ': start it first, then set the power',
               ('W', 3): ': 15 to 100 %, or normal', ('H', 9): ' (the heater test needs dryer firmware that has it)',
               ('H', 5): ': the heater test needs both chambers off', ('H', 6): ': nothing to stop or practice on'}
LOW_T, HIGH_T, MAX_MIN = 45, 100, 2880
ELEM_LOW, ELEM_HIGH, ELEM_SET = 130, 136, 90
POWER_LOW = 15
FIX_OVER = {1: 'the heater reached 135 C', 2: 'the chamber is near its setting', 3: 'no new /power for 60 s',
            4: 'the chamber was stopped or set under 90 C', 5: 'ended by command'}
STOPS = {1: 'near full power but the air didn\'t get warmer (screen: no Air)',
         2: "the heater sensor doesn't follow the heater (screen: SEnSor)",
         3: 'the heater reached 137 C in a limit test (screen: Hot)',
         4: 'the fan output was off for 30 s (screen: no FAn)'}

TEST_END = {1: 'PASSED (screen: PASS)', 2: 'over: this heater holds less than the heat level (screen: HoLd and the temperature)',
            3: 'stopped before the end', 4: 'not finished in 2.5 hours (screen: no End)', 5: 'ended by a safety stop or fault',
            6: 'ended: the other chamber was started (screen: no End)'}

def own_limits(a, b):
    return 'normal (no lower limit needed)' if (a, b) == (130, 130) else '%d C heating up, %d C holding' % (a, b)

def guard_words(text):
    """'$FPG,<ms>,<chamber>,<event>,<air x10>,<heater x10>,<power %>,<value>' in plain words, or None."""
    try: ms, ch, ev, air, heater, power, value = (int(x) for x in text[5:].split(','))
    except ValueError: return None
    if ch not in (0, 1): return None
    side = ('LEFT', 'RIGHT')[ch]
    h = 'heater sensor no reading' if heater == -32768 else 'heater %.1f C' % (heater / 10)
    at = ' (air sensor %.1f C, %s, power asked %d %%)' % (air / 10, h, power)
    if ev == 17: return '%s: E%d IN THIS CHAMBER, it was stopped. The other chamber can go on%s' % (side, value, at)
    if ev == 18: return '%s: THE HEATER STAYS HOT WITHOUT POWER. Both chambers are off. Unplug the dryer%s' % (side, at)
    if ev in STOPS: return 'SAFETY STOP %s: %s%s' % (side, STOPS[ev], at + (', limit test was %d C' % value if value else ''))
    if ev == 5: return '%s: heat held off, the fan output is off%s' % (side, at)
    if ev == 6: return '%s: the fan output is on again, heat allowed%s' % (side, at)
    if ev == 7: return '%s: safety stop message cleared, the chamber can be started again' % side
    if ev == 9: return '%s: FIXED POWER %d %%%s' % (side, value, at)
    if ev == 11: return '%s: THE HEATER SWITCHED ITSELF OFF at %.1f C with the power on%s' % (side, value / 10, at)
    if ev == 12: return '%s: own heater limits now %s' % (side, own_limits(*divmod(value, 1000)))
    if ev == 13: return '%s: HEATER TEST started, to %d C%s' % (side, value, at)
    if ev == 14: return '%s: HEATER TEST %s%s' % (side, TEST_END.get(value, 'over (%d)' % value), at)
    if ev == 15: return '%s: heater test held %d C' % (side, value)
    if ev == 16: return '%s: the heater limits could not be saved (they count until the power goes off)' % side
    if ev == 10: return '%s: fixed power over, %s%s' % (side, FIX_OVER.get(value, 'reason %d' % value), at)
    if ev == 8: return '%s: heater limit %s%s' % (side, 'TEST at %d C' % value if value else 'back to normal', at)
    return None

def fpc_line(seq, op, ch, temp, minutes):
    """$FPC,<seq>,<op>,<ch>,<temp>,<min>*HH (XOR of the bytes between $ and *), same as the bridge."""
    body = 'FPC,%d,%s,%d,%d,%d' % (seq, op, ch, temp, minutes)
    c = 0
    for b in body.encode(): c ^= b
    return '$%s*%02X' % (body, c)

def parse_usb_cmd(text):
    """'/start left 60 30' -> (op, ch, temp, minutes, plain words) or a string saying what's wrong."""
    w = text[1:].split()
    if not w or w[0].lower() == 'help': return 'help'
    op = USB_OPS.get(w[0].lower())
    if not op: return 'unknown command "%s". Type /help.' % w[0]
    ch = temp = minutes = 0
    try:
        if op not in 'PQB': ch = CH[w[1].lower()]
        if op == 'S': temp, minutes = int(w[2]), int(w[3])
        if op == 'T': temp = int(w[2])
        if op == 'M': minutes = int(w[2])
        if op == 'E': temp = 0 if w[2].lower() in ('normal', 'off', '0') else int(w[2])
        if op == 'W': temp = 0 if w[2].lower() in ('normal', 'off', '0') else int(w[2].rstrip('%'))
        if op == 'C': temp = int(round(float(w[2].replace(',', '.')) * 10))
        if op == 'Z' and w[2].lower() != 'confirm': raise ValueError
        if op == 'B' and w[1].lower() != 'confirm': raise ValueError
        if op == 'H':
            temp = HEAT_DO.index(w[2].lower()) if len(w) > 2 else 0
            if temp in (1, 4, 5) and w[3].lower() != 'confirm': raise ValueError
        if op in 'ZB' or op == 'H' and temp in (1, 4, 5): minutes = CONFIRM
    except (IndexError, KeyError, ValueError):
        return 'that needs: ' + {'S': '/start left 60 30', 'X': '/stop left', 'T': '/temp left 70', 'M': '/time left 10',
                                 'C': '/cal right 74.4', 'K': '/caltable right', 'Z': '/clearcal right confirm',
                                 'B': '/restart confirm', 'E': '/elemlimit left 134 (or: /elemlimit left normal)',
                                 'W': '/power left 40 (or: /power left normal)',
                                 'H': '/heatertest left start confirm (or: stop, practice, forget confirm, fault confirm, nothing = ask)'}[op]
    side = ('left', 'right')[ch]
    words = {'P': 'ping', 'S': 'start %s %d C %d min' % (side, temp, minutes), 'X': 'stop %s' % side,
             'T': 'temp %s %d C' % (side, temp), 'M': 'time %s %d min' % (side, minutes), 'Q': 'status',
             'C': 'cal %s probe %.1f C' % (side, temp / 10), 'K': 'caltable %s' % side,
             'Z': 'clearcal %s' % side, 'B': 'restart',
             'E': 'elemlimit %s %s' % (side, '%d C' % temp if temp else 'normal'),
             'W': 'power %s %s' % (side, '%d %%' % temp if temp else 'normal'),
             'H': ('heatertest %s %s' % (side, HEAT_DO[temp] if temp < len(HEAT_DO) else '')).strip()}[op]
    return (op, ch, temp, minutes, words)

def file_needs(text):
    """What a line of send-to-dryer.txt needs: 0 = always taken (stops, questions, notes), 1 = /allow heat, 2 = /allow all."""
    if not text.startswith('/'): return 0
    w = text[1:].lower().split()
    if w[:1] in (['update'], ['undoupdate']): return 2
    if w[:1] == ['panel']: return 1
    c = parse_usb_cmd(text)
    if isinstance(c, str): return 0                 # /help, or a line that sends nothing
    op, _, temp = c[:3]
    if op in 'XPQK' or (op in 'EW' and not temp) or (op == 'H' and HEAT_DO[temp] in ('', 'stop')): return 0
    if op in 'STMEW' or (op == 'H' and HEAT_DO[temp] in ('start', 'practice')): return 1
    return 2

PAGES = {6: 'normal screen'}

def answer_detail(op, fields, points=()):
    """Plain words for the extra numbers in an answer ($FPA,<seq>,0,...); '' when there are none."""
    if op == 'P':
        return (' (test controls available)' if fields and fields[0] >= 2 else
                ' (this firmware has no test controls: /status, /cal etc. need the next dev build)')
    if op == 'Q' and len(fields) >= 7:
        cs, lvl, faults, page, menu, nl, nr = fields[:7]
        more = ''
        if len(fields) >= 11:                       # command set 4: safety stops and heater limit test
            for side, st, lm in (('left', fields[7], fields[9]), ('right', fields[8], fields[10])):
                if st: more += ', E%d IN THE %s CHAMBER' % (st - 4, side.upper()) if 5 <= st <= 9 else ', SAFETY STOP %s: %s' % (side, STOPS.get(st, st))
                if lm: more += ', heater limit TEST %s %d C' % (side, lm)
        return (' - heat level %d C, faults %s, screen: %s%s, calibration points left %d / right %d'
                % (lvl, ('%d (E3 lid)' % faults if faults == 32 else faults) or 'none', PAGES.get(page, 'a SET page is open'),
                   ', CAL/Faux Pi menu open' if menu else '', nl, nr) + more)
    if op == 'H' and len(fields) >= 6:
        a, b, done, held, running, cuts = fields[:6]
        return ' - heater limits %s; %s; heater cutouts noticed since power-up or test start: %d' % (own_limits(a, b), 'TEST RUNNING' if running else
            ('no test finished', 'test passed, held %d C' % held, 'test done, holds %d C at most' % held)[min(done, 2)], cuts)
    if op == 'K':
        if not points: return ' - no calibration points'
        return ' - %d point%s: %s' % (len(points), '' if len(points) == 1 else 's', '; '.join(
            'at sensor %.1f C correction %+.1f C' % (x / 10, y / 10) for x, y in points))
    return ''

class SerialLogger(Logger):
    """Reads J26 through a USB-TTL adapter. Listen only: nothing is ever written to the port."""
    def __init__(self, port, out, baud=J26_BAUD, show_every=10, clock=time.time):
        self.port, self.out, self.baud, self.show_every, self.clock = port, out, baud, show_every, clock
        self.echo = False
        os.makedirs(out, exist_ok=True)
        self.prev_up = None; self.last_show = 0; self.last_rx = None; self.silent = False
        self.started = clock(); self.hinted = set()
        self.ser = None; self.seq = int(clock()) % 50000; self.cmdq = []; self.pending = None; self.update_job = None
        self.fp1 = None; self.fp1_at = 0; self.run_since = [0, 0]; self.fan = [None, None]
        self.total = {'status': 0, 'detail': 0, 'other': 0, 'garbled': 0, 'missed': 0}
        self.win = dict(self.total); self.win_start = self.started
        self.graph = None; self.graph_dir = os.path.join(out, 'graphs'); self.live_every = 600
        self.live_at = None; self.live_opened = False; self.finished = False; self.open_pages = True
        self.lock = threading.RLock(); self.session_start = datetime.datetime.now()
        try: self.graph = _graphs().Recorder()
        except Exception as e: print('(graphs are off: %s)' % e, flush=True)

    # ----- graphs -----
    MARK = 'session-open.json'

    def graphs_start(self):
        """Catch up a session whose window was killed before it could make its graphs, then mark this one."""
        if self.graph is None: return
        os.makedirs(self.graph_dir, exist_ok=True)
        mark = os.path.join(self.graph_dir, self.MARK)
        try:
            old = json.load(open(mark))
            t0 = datetime.datetime.fromtimestamp(old['start'])
            g = _graphs(); rec = g.from_logs(self.out, t0.date(), self.session_start.date(), t0, self.session_start)
            p = g.session_pages(rec, self.graph_dir, t0.strftime('%Y-%m-%d %H-%M'))
            if p: self.note('made the graphs of the last session (its window closed before it could): %s' % p)
        except FileNotFoundError: pass
        except Exception as e: self.note('could not make the last session\'s graphs (%s)' % e)
        with open(mark, 'w') as f: json.dump({'start': self.session_start.timestamp()}, f)

    def graphs_live(self, force=False):
        if self.graph is None or not len(self.graph): return
        t = self.clock()
        if self.live_at is None: self.live_at = t + min(60, self.live_every) - self.live_every   # first page a minute in
        if not force and t - self.live_at < self.live_every: return
        self.live_at = t
        try:
            with self.lock:
                nxt = (datetime.datetime.now() + datetime.timedelta(seconds=self.live_every)).strftime('%H:%M')
                p = _graphs().write_page(os.path.join(self.graph_dir, 'LIVE - J26 GRAPH.html'), 'J26 live graph',
                                         'Updated %s, next update about %s (this page reloads itself). Session started %s.'
                                         % (datetime.datetime.now().strftime('%H:%M'), nxt,
                                            self.session_start.strftime('%Y-%m-%d %H:%M')),
                                         self.graph, refresh=self.live_every)
            if not self.live_opened:
                self.live_opened = True
                self.say('Live graph (updates every %d min): %s' % (self.live_every // 60, p))
                if self.open_pages: open_file(p)
        except Exception as e:
            self.note('live graph not written (%s)' % e); self.live_at = t

    def graphs_finish(self):
        """Run pages + session page when the log stops (Ctrl+C or the window's X). Runs once."""
        with self.lock:
            if self.finished or self.graph is None: return
            self.finished = True
            try:
                p = _graphs().session_pages(self.graph, self.graph_dir, self.session_start.strftime('%Y-%m-%d %H-%M'))
                if p:
                    self.note('graphs of this session: %s' % p)
                    if self.open_pages: open_file(p)
                try: os.remove(os.path.join(self.graph_dir, self.MARK))
                except OSError: pass
            except Exception as e:
                self.note('graphs not made (%s); run %s' % (e, GRAPHS_AGAIN))

    def catch_close(self):
        """Windows: closing the window with X gives the program about 5 s; make the graphs in that time.
        macOS and Linux: closing the terminal window works like Ctrl+C."""
        if not WIN: j26host.close_is_ctrl_c(); return
        import ctypes
        HANDLER = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_uint)
        def on_event(ev):
            if ev in (2, 5, 6):                 # window closed, log off, shut down
                try:
                    self.note('log window closed'); self.flush_held(1.5); self.graphs_finish()
                except Exception: pass
                self.flush_held(0.3)            # Windows ends the program about 5 s after the X
            return 0                            # Ctrl+C / Ctrl+Break: let Python raise KeyboardInterrupt
        self._close_handler = HANDLER(on_event)
        ctypes.windll.kernel32.SetConsoleCtrlHandler(self._close_handler, True)

    def say(self, text):
        print('%s  %s' % (datetime.datetime.now().strftime('%H:%M:%S'), text), flush=True)

    def note(self, text):
        Logger.note(self, text); self.say(text)

    # ----- commands over the same cable -----
    INBOX, REFUSED = 'send-to-dryer.txt', 'send-to-dryer.refused.txt'
    may, cfg = 0, None         # may: see MAY. Only the keyboard of this window and the settings file can raise it

    def may_start(self, cfg):
        """The permission for the command file: the remembered one, or the one from before an update restarted the logger."""
        self.cfg = cfg
        if cfg is None: return
        b = cfg['bridge']; self.may = MAY.get(b.get('command_file', ''), 0)
        once = b.pop('command_file_once', '').split()
        if once:
            try:
                if 0 <= time.time() - float(once[1]) < 60: self.may = max(self.may, MAY[once[0]])
            except (IndexError, KeyError, ValueError): pass
            self.may_save()

    def may_save(self):
        try: save_settings(self.cfg); return True
        except OSError as e: self.note('could not save the settings (%s)' % e); return False

    def may_restart(self):
        """The logger is about to start again by itself (new files): keep what was allowed for this window."""
        if self.cfg is None or not self.may: return
        self.cfg['bridge']['command_file_once'] = '%s %.0f' % ([k for k in MAY if MAY[k] == self.may][0], time.time())
        self.may_save()

    def allow_typed(self, words):
        if words and (words[0] not in MAY or words[1:] not in ([], ['always'])):
            self.say('that needs: /allow heat, /allow all or /allow off (add "always" to remember it on this computer)'); return
        if words:
            self.may = MAY[words[0]]; how = ', until this window closes'
            if self.cfg is not None and (words[1:] or not self.may):
                if self.may: self.cfg['bridge']['command_file'] = words[0]
                else: self.cfg['bridge'].pop('command_file', None)
                if self.may_save(): how = ', remembered on this computer until you type /allow off'
            if not self.may: how = ''
            self.note('%s may now %s%s' % (self.INBOX, MAY_WORDS[self.may], how))
        else: self.say('%s may %s. Change it with /allow heat, /allow all or /allow off.' % (self.INBOX, MAY_WORDS[self.may]))

    def from_file(self, l):
        """One line of the command file. False = refused."""
        w = l[1:].lower().split() if l.startswith('/') else []
        if w[:1] == ['allow']:                      # a file can only ask ("/allow ask heat"), never allow
            need = MAY.get(w[2], 2) if w[1:2] == ['ask'] and len(w) == 3 else 9
            if need == 9: self.note('%s tried to change what it may do: refused. Only you can, in this window' % self.INBOX); return False
            if self.may < need and time.time() - getattr(self, 'asked_at', 0) > 60:
                self.asked_at = time.time()
                self.note('a program on this computer asks to send the dryer commands. If you started it, type  /allow %s  here and press Enter' % w[2])
            return self.may >= need
        need = file_needs(l)
        if self.may < need:
            self.note('NOT ALLOWED, not sent: "%s" from %s. If you want this, type  /allow %s  here first' % (l[:80], self.INBOX, 'heat' if need == 1 else 'all'))
            if l[1:].lower().split()[:1] in (['update'], ['undoupdate']): self.note('J26 UPDATE RESULT: NOT STARTED, %s may not start updates' % self.INBOX)
            return False
        self.say('from %s: %s' % (self.INBOX, l)); self.typed_line(l, '[FROM FILE] '); return True

    def inbox_tick(self):
        """Lines saved into <logs>\\send-to-dryer.txt act as if typed here (so a script can run a heat run), as far as
        /allow lets them. What was refused goes into send-to-dryer.refused.txt before the .taken file goes away."""
        t = self.clock()
        if t - getattr(self, 'inbox_at', 0) < 1: return
        self.inbox_at = t
        p = os.path.join(self.out, self.INBOX)
        if not os.path.exists(p): return
        took = p + '.taken'
        try:
            if abs(time.time() - os.path.getmtime(p)) > OLD_FILE:      # left over: never start a heat run from it
                os.replace(p, os.path.join(self.out, 'send-to-dryer.old.txt'))
                self.note('%s was more than %d minutes old (or dated in the future): NOT sent (kept as send-to-dryer.old.txt)' % (self.INBOX, OLD_FILE // 60)); return
            os.replace(p, took)
            with open(took, encoding='utf-8', errors='replace') as f: lines = [l.strip() for l in f]
        except OSError: return
        no = [l for l in lines if l and not self.from_file(l)]; r = os.path.join(self.out, self.REFUSED)
        try:
            if no:
                with open(r, 'w', encoding='utf-8') as f: f.write('\n'.join(no) + '\n')
            elif os.path.exists(r): os.remove(r)
        except OSError: pass
        for i in range(10):                         # Windows: a virus scanner can hold it for a moment
            try: os.remove(took); break
            except OSError: time.sleep(.05)

    def typed_line(self, text, tag='[TYPED] '):
        if not text.startswith('/'): self.note_typed(text); return
        if text[1:].strip().lower() == 'panel': self.panel_open(); return
        if text[1:].lower().split()[:1] == ['allow']: self.allow_typed(text[1:].lower().split()[1:]); return
        if self.update_asked(text, tag): return
        Logger._write(self, datetime.datetime.now(), tag + text)
        c = parse_usb_cmd(text)
        if c == 'help': print(USB_HELP, flush=True); return
        if isinstance(c, str): self.say(c); return
        op, ch, temp, minutes, words = c
        bad = 0
        if op in 'ST' and not LOW_T <= temp <= HIGH_T: bad = 3
        if op in 'SM' and not 1 <= minutes <= MAX_MIN: bad = 4
        if op == 'E' and temp and not ELEM_LOW <= temp <= ELEM_HIGH:
            self.note('command "%s" not sent: the limit test takes %d to %d C, or normal' % (words, ELEM_LOW, ELEM_HIGH)); return
        if op == 'W' and temp and not POWER_LOW <= temp <= 100:
            self.note('command "%s" not sent: fixed power takes %d to 100 %%, or normal' % (words, POWER_LOW)); return
        if op == 'C' and not CAL_LOW * 10 <= temp <= CAL_HIGH * 10: bad = 3
        if op == 'M' and self.run_since[ch] and (self.clock() - self.run_since[ch]) // 60 + minutes > MAX_MIN: bad = 11
        if bad:
            self.note('command "%s" not sent: %s' % (words, USB_MEANING[bad])); return
        if self.update_job and op != 'X':              # it would reach the dryer just before the update
            self.note('command "%s" not sent: an update is about to start. Give it again afterwards' % words); return
        self.cmdq.append({'op': op, 'ch': ch, 'temp': temp, 'min': minutes, 'words': words, 'tries': 0, 'born': time.time()})
        if self.pending: self.say('queued: %s (after the one waiting for its answer)' % words)

    def send_cmd(self, c):
        if self.ser is None:
            self.note('command "%s" not sent: the USB adapter is not connected' % c['words']); return False
        self.seq = self.seq % 60000 + 1; c['seq'] = self.seq
        line = fpc_line(c['seq'], c['op'], c['ch'], c['temp'], c['min'])
        try:
            self.ser.write((line + '\n').encode()); self.ser.flush()
        except Exception as e:
            self.note('command "%s" not sent: %s' % (c['words'], e)); return False
        c['tries'] += 1; c['at'] = self.clock()
        Logger._write(self, datetime.datetime.now(), '[SENT] %s   (%s%s)' % (line, c['words'], ', again' if c['tries'] > 1 else ''))
        self.say('sent: %s%s' % (c['words'], ' (again)' if c['tries'] > 1 else ''))
        return True

    def finish(self, c, code, how='', fields=()):
        self.pending = None
        m = USB_MEANING[code] if 0 <= code < len(USB_MEANING) else 'code %d' % code
        if code == 0: how = answer_detail(c['op'], list(fields), c.get('pts', ())) + how
        else: how = ANSWER_HINT.get((c['op'], code), '') + how
        self.note('ANSWER %s: %s%s' % (c['words'], m, how))

    def answer(self, text):
        try:
            v = [int(x) for x in text[5:].split(',')]
            seq, code = v[:2]
        except ValueError: return
        c = self.pending
        if c and c.get('seq') == seq: self.finish(c, code, fields=v[2:])

    def cal_point(self, text):
        """$FPK,<seq>,<chamber>,<n>,<sensor x10>,<correction x10>: one point of a /caltable answer."""
        try: seq, ch, n, x, y = (int(v) for v in text[5:].split(','))
        except ValueError: return
        c = self.pending
        if c and c.get('seq') == seq: c.setdefault('pts', []).append((x, y))

    def too_old(self, c):
        """The laptop slept or hung since this was typed: a late /start could heat an unattended dryer."""
        if time.time() - c.get('born', time.time()) <= OLD_CMD: return False
        self.note('command "%s" not sent: it was typed more than %d s ago. Type it again if you still want it.' % (c['words'], OLD_CMD)); return True

    def cmd_tick(self):
        """Send the next command, or resend / give up on the one waiting (call every loop)."""
        t = self.clock(); c = self.pending
        if c:
            if t - c['at'] < 1.5: return
            if c['op'] != 'X' and self.too_old(c): self.pending = None; return
            if c['op'] in NO_RESEND and (c['op'] != 'H' or c['temp']):      # (asking about the heater test is harmless)
                self.pending = None
                self.note('ANSWER %s: no answer (not sent again, it changes the dryer). Check with /status or '
                          '/caltable before trying again.' % c['words'])
                return
            if c['tries'] >= 2:
                self.pending = None
                self.note('ANSWER %s: no answer. Check the adapter TXD -> J26 RX wire, and that the dryer runs '
                          'V8.11.dev (try /ping).' % c['words'])
                return
            if c['op'] == 'S' and self.fp1 and t - self.fp1_at < 2.5:     # never start twice blindly
                tgt = self.fp1[4 + 7 * c['ch']]
                if tgt == c['temp']: return self.finish(c, 0, ' (answer lost; the status line shows it running)')
                if tgt: return self.finish(c, 5, ' (answer lost)')
            if not self.send_cmd(c): self.pending = None
            return
        if self.cmdq and t - getattr(self, 'last_send', 0) >= 0.3:
            c = self.cmdq.pop(0)
            if c['op'] != 'X' and self.too_old(c): return
            if self.send_cmd(c): self.pending = c; self.last_send = t

    # ----- update over the cable (j26selfupdate.py) -----
    def update_asked(self, text, tag):
        """True if it was /update or /undoupdate: checked and set up here, run by the main loop."""
        sys.path.insert(0, HERE)
        try: import j26selfupdate
        except ImportError:                          # a copy of the logger outside a kit
            if text[1:].lower().split()[:1] not in (['update'], ['undoupdate']): return False
            self.note('J26 UPDATE RESULT: NOT STARTED, this logger has no j26selfupdate.py next to it'); return True
        job = j26selfupdate.parse(text)
        if job is None: return False
        Logger._write(self, datetime.datetime.now(), tag + text)
        why = job if isinstance(job, str) else j26selfupdate.blocked(self)
        if why: self.note('J26 UPDATE RESULT: NOT STARTED, ' + why)
        else: self.update_job, self.update_at = job, time.time()
        return True

    def update_run(self, typed):
        """The cable is free now. Returns the exit code to leave with, or None to go on logging."""
        import j26selfupdate
        code = j26selfupdate.run(self)
        keep_awake()
        dropped = 0                                  # anything asked for meanwhile was meant for the old build
        while not typed.empty(): dropped += typed.get().startswith('/')
        if getattr(self, 'panel', None) is not None: self.panel.take()
        p = os.path.join(self.out, self.INBOX)
        try: os.replace(p, os.path.join(self.out, 'send-to-dryer.old.txt')); dropped += 1
        except OSError: pass
        if dropped: self.note('commands given during the update were NOT sent. Give them again if you still want them.')
        self.last_rx = None; self.started = self.clock(); self.silent = False; self.fp1 = None
        return code

    def note_update(self, text):
        Logger._write(self, datetime.datetime.now(), '[UPDATE] ' + text); self.say(text)

    def note_typed(self, text, where=''):
        Logger._write(self, datetime.datetime.now(), '[NOTE] ' + text); self.say('noted%s: %s' % (where, text))

    # ----- phone page (j26phone.py) -----
    def phone_start(self, cfg, port):
        """Serve the phone page on the home Wi-Fi. Never stops the logger: any problem just leaves it off."""
        try:
            sys.path.insert(0, HERE)
            import j26phone
        except Exception as e:
            self.say('(phone page is off: %s)' % e); return
        p = cfg['phone'] if 'phone' in cfg else None
        if p is None: cfg['phone'] = {}; p = cfg['phone']
        code = p.get('code', '')
        if not (len(code) == 6 and code.isdigit()):
            code = j26phone.new_code(); p['code'] = code
            try: save_settings(cfg)
            except OSError: pass
        try: self.phone = j26phone.PhonePage(code, port).start()
        except OSError as e:
            self.phone = None
            self.note('phone page could not start on port %d (%s); the log runs as normal. If another usb-log window is '
                      'open, close it; or start this with --phone-port 8767.' % (port, e)); return
        ip = j26phone.lan_address()
        where = 'http://%s:%d' % (ip, port) if ip else 'port %d (this laptop has no Wi-Fi address right now)' % port
        Logger.note(self, 'phone page on (address %s)' % where)    # the code is never written to the log
        self.say('PHONE: on a phone on the same Wi-Fi open %s   access code %s' % (where, code))
        self.say('       (first time only: if Windows asks about Python and networks, tick Private, untick Public, Allow)' if WIN else
                 '       (if the phone can\'t open it: allow Python in this computer\'s firewall, port %d)' % port)

    def phone_tick(self):
        if getattr(self, 'phone', None) is None: return
        for t in self.phone.take(): self.note_typed(t, ' from phone')

    # ----- remote panel (j26panel.py) -----
    def panel_start(self, port):
        """Serve the remote panel on this laptop only. Any problem just leaves it off."""
        try:
            sys.path.insert(0, HERE)
            import j26panel
            self.panel = j26panel.RemotePanel(port).start()
        except Exception as e:
            self.panel = None; self.say('(remote panel is off: %s)' % e); return
        self.say('PANEL: type /panel to see the dryer\'s screen and press its buttons from this laptop (http://127.0.0.1:%d)' % port)

    def panel_open(self):
        p = getattr(self, 'panel', None)
        if p is None: self.say('The remote panel is off (started with --no-panel, or its port was busy).'); return
        page = 'http://127.0.0.1:%d/' % p.port
        if WIN:
            import webbrowser
            webbrowser.open(page)
        elif os.environ.get('FAUXPI_NO_BROWSER') or not j26host.open_page(page):
            self.say('Open this page in a browser on this computer: %s  Button presses there go to the real dryer.' % page); return
        self.say('opened the remote panel in your browser. Button presses there go to the real dryer.')

    def panel_tick(self):
        p = getattr(self, 'panel', None)
        if p is None or self.ser is None: return
        for op, temp, minutes, words in p.take():
            line = fpc_line(p.next_seq(), op, 0, temp, minutes)
            try: self.ser.write((line + '\n').encode()); self.ser.flush()
            except Exception as e: self.say('remote panel: %s not sent (%s)' % (words or 'key', e)); continue
            if words: Logger._write(self, datetime.datetime.now(), '[PANEL] ' + words)

    def _count(self, k, n=1): self.total[k] += n; self.win[k] += n

    def line(self, raw):
        """One line from the dryer (bytes, no line ending)."""
        raw = raw.rstrip(b'\r')
        if not raw.strip(): return
        i = raw.find(b'$FP', 1)
        if i > 0 and all(0x20 <= b <= 0x7E for b in raw[:i]):
            # the factory prints some messages with no line end (seen: "end right dry mission" when a timer ends),
            # so the next status line runs on: log the two parts as two lines
            self.line(raw[:i]); self.line(raw[i:]); return
        now = datetime.datetime.now()
        text = raw.decode('ascii', 'replace')
        odd = any((b < 0x20 and b != 9) or b > 0x7E for b in raw)
        p = getattr(self, 'panel', None)
        if text.startswith('$FPL,') and not odd:
            # remote panel screen (only while the panel page is open): goes to the page, not into the log
            self._count('other')
            if p is not None: p.frame(text[5:].strip())
            return
        if p is not None and text.startswith('$FPA,6') and not odd:
            try:
                v = [int(x) for x in text[5:].split(',')]
                if p.answer(v[0], v[1]): self._count('other'); return
            except (ValueError, IndexError): pass
        if p is not None: p.add(now.strftime('%H:%M:%S ') + text)
        fp1 = None
        if text.startswith('$FP1,') and not odd:
            try:
                v = [int(x) for x in text[5:].split(',')]
                if len(v) == 16: fp1 = v
            except ValueError: pass
        if fp1 is not None:
            self._count('status')
            up = fp1[0]
            if self.prev_up is not None:
                # The first V8.11.dev status line didn't zero its uptime counter at power-up (it started from
                # whatever was in RAM), so a restart could make it jump either way: a big jump means a restart,
                # not lost lines. The full status line counts from power-up, so it only ever goes back to ~0.
                if up < self.prev_up or up - self.prev_up > 600:
                    self.note('the dryer restarted (its uptime counter jumped from %d to %d)' % (self.prev_up, up))
                elif up - self.prev_up > 3:
                    lost = int(round((up - self.prev_up) / 1.05)) - 1
                    self._count('missed', lost)
                    self._write(now, '[LOGGER] about %d status lines missed (dryer uptime %d -> %d s)' % (lost, self.prev_up, up))
            self.prev_up = up
            self.fp1, self.fp1_at = fp1, self.clock()
            if getattr(self, 'phone', None) is not None: self.phone.set_status(fp1, self.fan, now.strftime('%H:%M:%S'))
            if p is not None: p.set_status(fp1, self.fan)
            for c in (0, 1):
                if not fp1[4 + 7 * c]: self.run_since[c] = 0
                elif not self.run_since[c]: self.run_since[c] = self.fp1_at
            self._write(now, text, fp1)
            t = self.clock()
            if t - self.last_show >= self.show_every: self.last_show = t; self.say(readout(fp1, self.fan))
        elif text[:4] in ('$FP2', '$FP3', '$FP4', '$FPR') and not odd and '$FP' not in text[1:]:
            # full status line: every value the dryer keeps (FULL csv), raw memory ($FPR) kept as text
            det = parse_detail(text) if text[3] != 'R' else None
            if det is None and not (text[3] == 'R' and len(text.split(',')) == 3):
                self._count('garbled')
                self._write(now, '[GARBLED] ' + text); return
            self._count('detail'); self._write(now, text, detail=det, raw_only=det is None)
            if det and det[0] == 'FP2': self.fan[det[1]] = det[2]['fan']
        elif text.startswith('$FP') and text[3:4] != '1' and not odd and '$FP' not in text[1:]:
            # another Faux Pi line ($FPA command answers, From Scratch $FPS status): log it, show it now and then
            self._count('other'); self._write(now, text); self.hinted.add('nofp1')
            if text.startswith('$FPA,'): self.answer(text); return
            if text.startswith('$FPK,'): self.cal_point(text); return
            if text.startswith('$FPG,'):        # safety stops, heat held off, heater limit test
                w = guard_words(text)
                if w: self.note(w); return
            t = self.clock()
            if t - self.last_show >= self.show_every: self.last_show = t; self.say('dryer says: ' + text)
        elif odd or '$FP' in text[1:] or text.startswith('$FP1'):
            self._count('garbled')
            self._write(now, '[GARBLED] ' + ''.join(ch if ' ' <= ch <= '~' else '?' for ch in text))
        else:
            self._count('other')
            self._write(now, text); self.say('dryer says: ' + text)

    def tick(self, got_bytes):
        """Housekeeping after each read: silence, hints, summaries, live graph."""
        self.graphs_live()
        t = self.clock()
        if got_bytes:
            self.last_rx = t
            if self.silent: self.silent = False; self.note('data from the dryer again')
        elif self.last_rx is not None and t - self.last_rx > 10 and not self.silent:
            self.silent = True
            self.note('no data from the dryer for 10 s (dryer unplugged or switched off, or a loose wire); still listening')
        if self.last_rx is None and t - self.started > 20 and 'nothing' not in self.hinted:
            self.hinted.add('nothing')
            self.say('Nothing from the dryer yet. Check: dryer plugged in; adapter jumper on 3.3V; J26 TX goes to the '
                     "adapter's RXD. Still nothing? Unplug the dryer and swap the two signal wires.")
        if (self.total['other'] and not self.total['status'] and t - self.started > 30 and 'nofp1' not in self.hinted):
            self.hinted.add('nofp1')
            self.say('The dryer is talking, but sends no status lines (temperatures). The firmware on it has no J26 '
                     'status line yet: that comes with V8.11.dev. Everything it does send is still logged.')
        if t - self.win_start >= SUMMARY_S:
            w = self.win
            msg = ('last %d min: %d status lines, %d detail lines, %d other lines, %d garbled, about %d missed'
                   % (round((t - self.win_start) / 60), w['status'], w['detail'], w['other'], w['garbled'], w['missed']))
            if w['garbled'] or w['missed']: msg += '  <- see "If lines come in garbled" in the how-to'
            self.note(msg)
            self.win = {k: 0 for k in self.win}; self.win_start = t

    def run(self, cfg=None, phone_port=None, panel_port=None):
        s = _serial()
        awake = keep_awake()
        try: import j26selfupdate; self.made_of = j26selfupdate.fingerprint()
        except ImportError: pass
        self.note('USB log: listening on %s at %d baud (8N1), logs in %s' % (self.port, self.baud, self.out))
        self.say('Leave this window open. Close it (or press Ctrl+C) to stop. Readout every %d s.' % self.show_every)
        if not WIN: self.say(j26host.awake_words(awake))
        self.say('To add a note (a probe reading, a part of the test plan): type it here and press Enter.')
        self.say('To send the dryer a command over this cable, type /help for the list.')
        self.may_start(cfg)
        self.say('Other programs can leave commands in %s (in the logs folder). It may %s. Change that with /allow.' % (self.INBOX, MAY_WORDS[self.may]))
        self.say('Graphs: a live page every %d min, and one page per heat run when you close this window '
                 '(folder: %s).' % (self.live_every // 60, self.graph_dir))
        self.graphs_start(); self.catch_close()
        if phone_port: self.phone_start(cfg if cfg is not None else settings(), phone_port)
        if panel_port: self.panel_start(panel_port)
        typed = queue.Queue()
        def keyboard():
            try:
                for l in sys.stdin: typed.put(l.strip())
            except Exception: pass
        threading.Thread(target=keyboard, daemon=True).start()
        ser, buf, waiting = None, b'', False
        try:
            while True:
                while not typed.empty():
                    n = typed.get()
                    if n: self.typed_line(n)
                self.phone_tick()
                if ser is None:
                    try:
                        ser = s.serial_for_url(self.port, self.baud, bytesize=8, parity='N', stopbits=1, timeout=0.2,
                                       write_timeout=1, **({} if WIN else {'exclusive': True}))      # Windows always is
                        self.ser = ser
                        if waiting: self.note('USB adapter on %s is back' % self.port)
                        waiting = False
                    except (s.SerialException, OSError, ValueError) as e:
                        if not waiting:
                            self.note("can't open %s (%s); trying again every 5 s" % (self.port, e))
                            if not WIN and j26host.why(e) == 'not allowed': self.say(j26host.not_allowed(self.port))
                            else: self.say('If %s is plugged in, another program has it open (only one at a time), for example the '
                                     'Serial Logger page in Brave, PuTTY or an Arduino serial monitor. Close or disconnect that.' % self.port)
                        waiting = True; time.sleep(5); continue
                try:
                    data = ser.read(max(1, ser.in_waiting))
                except (s.SerialException, OSError) as e:
                    self.note('lost the USB adapter on %s (%s); waiting for it to come back' % (self.port, e))
                    try: ser.close()
                    except Exception: pass
                    ser, buf, waiting = None, b'', True
                    self.ser = None
                    continue
                buf += data
                while b'\n' in buf:
                    l, buf = buf.split(b'\n', 1); self.line(l)
                if len(buf) > 300: self.line(buf); buf = b''    # no line end for 300 bytes: noise, count it as garbled
                self.tick(bool(data))
                self.inbox_tick()
                self.cmd_tick()
                self.panel_tick()
                if self.update_job and not self.pending and not self.cmdq:
                    if time.time() - self.update_at > OLD_CMD:
                        self.update_job = None; self.note('J26 UPDATE RESULT: NOT STARTED, asked for more than %d s ago' % OLD_CMD); continue
                    ser.close(); ser, buf, waiting, self.ser = None, b'', False, None
                    code = self.update_run(typed)
                    if code is not None:
                        self.note('The logger has new files too: starting it again.'); self.may_restart()
                        self.open_pages = False; self.graphs_finish(); return code
        except KeyboardInterrupt:
            self.note('USB log stopped. Totals: %(status)d status lines, %(detail)d detail lines, %(other)d other, %(garbled)d garbled, '
                      'about %(missed)d missed' % self.total)
            self.say('Making the graphs...')
            self.graphs_finish()
        finally:
            self.phone_tick()
            if getattr(self, 'phone', None) is not None:
                try: self.phone.stop()
                except Exception: pass
            if getattr(self, 'panel', None) is not None:
                try:
                    if self.ser is not None:     # let go of any held key and stop the screen right away
                        for op, mins in (('Y', 2), ('L', 0)):
                            self.ser.write((fpc_line(self.panel.next_seq(), op, 0, 0, mins) + '\n').encode())
                    self.panel.stop()
                except Exception: pass
            self.flush_held()

# ---------------- commands ----------------
OPS = {'start': 'S', 'stop': 'X', 'temp': 'T', 'time': 'M', 'ping': 'P'}

def sign(key, nonce, op, ch, temp, minutes):
    """HMAC-SHA256 of "<nonce>|<op>|<ch>|<temp>|<min>" with the control password (same as the bridge page)."""
    msg = '%s|%s|%d|%d|%d' % (nonce, op, ch, temp, minutes)
    return hmac.new(key.encode('utf-8'), msg.encode(), hashlib.sha256).hexdigest()

def command(host, key, op, ch=0, temp=0, minutes=0):
    if op in ('P', 'X'): temp = minutes = 0
    if op == 'P': ch = 0
    if op == 'T': minutes = 0
    if op == 'M': temp = 0
    code, body = http(host, '/api/nonce')
    try: nonce = json.loads(body)['nonce']
    except (ValueError, KeyError, TypeError): return code, {'error': 'no answer from the bridge (%s)' % body[:80]}
    data = {'op': op, 'ch': ch, 'temp': temp, 'min': minutes, 'nonce': nonce, 'mac': sign(key, nonce, op, ch, temp, minutes)}
    code, body = http(host, '/api/cmd', data, timeout=12)
    try: j = json.loads(body)
    except ValueError: j = {'error': body}
    return code, j

def show_status(host):
    code, body = http(host, '/api/status')
    s = json.loads(body)
    print('Bridge %s, Wi-Fi signal %s dBm, %s.' % (s['bridge'], s['rssi'],
          'dryer takes commands' if s['control'] else 'dryer is NOT taking commands (status only)'))
    d = s.get('dryer')
    if not d: print('No status line from the dryer yet.'); return
    print('Faults: %s' % (d['faults'] or 'none'))
    for side in ('left', 'right'):
        c = d[side]; tl = c['time_left_s']
        state = ('off' if not c['target'] else 'running at %d C, %dh %02dm left' % (c['target'], tl // 3600, tl % 3600 // 60))
        print('%-5s chamber %5.1f C, heater %5.1f C, power %3d %%, humidity %2d %%, %s'
              % (side.title(), c['temp'], c['heater'], c['power'], c['rh'], state))

def main(argv=None):
    ap = argparse.ArgumentParser(description='Faux Pi J26 bridge tool')
    ap.add_argument('what', choices=['log', 'status', 'usb-log', 'ports', 'graphs'] + list(OPS))
    ap.add_argument('args', nargs='*')
    ap.add_argument('--host'); ap.add_argument('--out'); ap.add_argument('--key')
    ap.add_argument('--poll', type=float, default=2.0)
    ap.add_argument('--port'); ap.add_argument('--baud', type=int, default=J26_BAUD)
    ap.add_argument('--no-phone', action='store_true', help='usb-log: no phone page')
    ap.add_argument('--phone-port', type=int, default=8766)
    ap.add_argument('--no-panel', action='store_true', help='usb-log: no remote panel')
    ap.add_argument('--panel-port', type=int, default=8768)
    a = ap.parse_args(argv)
    cfg = settings(); b = cfg['bridge']
    host = a.host or b.get('host', 'fauxpi-bridge.local')
    out = a.out or b.get('logs', default_logs())
    if a.what == 'log': Logger(host, out, a.poll).run(); return 0
    if a.what == 'status': show_status(host); return 0
    if a.what == 'ports': show_ports(); return 0
    if a.what == 'graphs':
        days = []
        try:
            for x in a.args: days.append(datetime.datetime.strptime(x.strip(), '%Y-%m-%d').date())
        except ValueError:
            print('Dates as YYYY-MM-DD, for example 2026-12-16 (or two dates for a range).'); return 2
        if not days: days = [datetime.date.today()]
        if len(days) == 2:
            a0, b0 = sorted(days); days = [a0 + datetime.timedelta(n) for n in range((b0 - a0).days + 1)]
        return 0 if make_day_graphs(out, days) else 1
    if a.what == 'usb-log':
        port = a.port or pick_port(cfg)
        if not port:
            if not WIN: print('\n'.join(j26host.no_port())); return 1
            print('No USB serial port found. Plug the USB-TTL adapter into the laptop, wait for Windows to set it')
            print('up (first time: up to a minute), then start this again.')
            return 1
        return SerialLogger(port, out, a.baud).run(cfg, None if a.no_phone else a.phone_port,
                                                   None if a.no_panel else a.panel_port) or 0
    key = a.key or b.get('key')
    if not key:
        key = input('Control password (the one you set on the bridge): ').strip()
        b['key'] = key; b['host'] = host
        save_settings(cfg)
    op = OPS[a.what]; ch = temp = minutes = 0
    try:
        if op != 'P': ch = CH[a.args[0].lower()]
        if op == 'S': temp, minutes = int(a.args[1]), int(a.args[2])
        if op == 'T': temp = int(a.args[1])
        if op == 'M': minutes = int(a.args[1])
    except (IndexError, KeyError, ValueError):
        print(__doc__); return 2
    code, j = command(host, key, op, ch, temp, minutes)
    print(j.get('meaning') or j.get('error'))
    if code == 403 and 'wrong control password' in str(j.get('error')) and 'key' in b:
        del b['key']
        save_settings(cfg)
        print('(The saved control password was wrong and has been forgotten. Run the command again.)')
    if code == 429:
        print('(Too many wrong passwords were tried, so the bridge is ignoring commands for a while.)')
    return 0 if code == 200 else 1

if __name__ == '__main__':
    sys.exit(main())
