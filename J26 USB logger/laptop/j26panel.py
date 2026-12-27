# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Remote panel for the J26 USB logger: your real dryer's screen and buttons in a browser
window on this laptop, through the same cable the logger uses.

The usb-log window starts this by itself and shows the address (http://127.0.0.1:8768). Type /panel in
the log window to open it. Needs dryer firmware with J26 command set 3 (the next dev build):
  L <minutes>   the dryer sends $FPL,<40 hex> = the 20 bytes it last sent to its LCD driver chip
  Y <mask>      the dryer sees these keys as pressed (1 L/R, 2 DOWN, 4 UP, 8 SET), let go after 3 s
                unless sent again; this page resends every second while a button is held
Older firmware answers "unknown command" and the page says so.

Safety:
  - This laptop only: the page listens on 127.0.0.1, refuses other Host names (so a web page elsewhere
    can't reach it) and anything that isn't a JSON request.
  - A press is a finger on the panel, nothing more: the dryer's own menus, limits and E codes decide.
  - If this page or the logger stops, the dryer lets go of any held key within 3 s and stops sending
    the screen within 2 minutes.
Standard library only. Uses the practice panel's page (panel.html next to this file).
"""
import json, os, threading, time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import TCPServer

PORT = 8768
KEYS = {'chamber': 1, 'down': 2, 'up': 4, 'set': 8}
MIN_PRESS = 0.25          # s: a quick click still holds the key long enough for the dryer to see it
REFRESH = 1.0             # s: resend a held key this often (the dryer lets go after 3 s without it)
SCREEN_MIN = 2            # minutes asked for each time; asked again every minute while the page is open
VIEW_GONE = 8             # s without the page asking: stop the screen, let go of the keys
SEQ0 = 60001              # command numbers the panel uses (the logger's own stay below)

class Server(ThreadingHTTPServer):
    def server_bind(self):          # the standard one also looks up this computer's name, which can take long on a Mac
        TCPServer.server_bind(self); self.server_name, self.server_port = self.server_address[:2]

class RemotePanel:
    def __init__(self, port=PORT, clock=time.monotonic):
        self.port, self.clock = port, clock
        self.lock = threading.Lock()
        self.lcd = None; self.lcd_at = 0
        self.lines = deque(maxlen=300); self.nlines = 0
        self.fp1 = None; self.fan = (None, None)
        self.down = {}            # key -> time pressed
        self.up_at = {}           # key -> time the button was let go on the page
        self.sent_mask = 0; self.y_at = 0
        self.screen_on = False; self.l_at = 0
        self.seen = 0             # last time the page asked for the state
        self.seq = SEQ0; self.unknown = False; self.server = None
        here = os.path.dirname(os.path.abspath(__file__))
        self.page = os.path.join(here, 'panel.html')

    # ----- from the logger -----
    def frame(self, hex40):
        if len(hex40) == 40:
            try: b = bytes.fromhex(hex40)
            except ValueError: return
            with self.lock: self.lcd = b.hex(); self.lcd_at = self.clock()
    def add(self, text):
        with self.lock: self.lines.append(text); self.nlines += 1
    def set_status(self, fp1, fan=(None, None)):
        with self.lock: self.fp1 = list(fp1); self.fan = fan
    def answer(self, seq, code):
        """True if this $FPA answer belongs to the panel (then the logger doesn't log it)."""
        if seq < SEQ0: return False
        if code == 9: self.unknown = True
        return True

    def take(self):
        """Command lines the logger should send now: list of (op, temp field, minutes field, words for the log or None)."""
        out = []; t = self.clock()
        with self.lock:
            viewing = t - self.seen < VIEW_GONE
            for k, at in list(self.up_at.items()):
                if t - self.down.get(k, at) >= MIN_PRESS or k not in self.down:
                    self.down.pop(k, None); del self.up_at[k]
            mask = sum(KEYS[k] for k in self.down) if viewing else 0
            if mask & 9 == 9: mask &= ~8        # the dryer refuses L/R + SET together (it would stall)
            if not viewing: self.down.clear(); self.up_at.clear()
            if mask != self.sent_mask or (mask and t - self.y_at >= REFRESH):
                words = None if mask == self.sent_mask else \
                    'panel keys: ' + (' + '.join(k.upper() for k in KEYS if mask & KEYS[k]) or 'none')
                out.append(('Y', mask, 0, words))
                self.sent_mask = mask; self.y_at = t
            if viewing and (not self.screen_on or t - self.l_at >= 60):
                out.append(('L', 0, SCREEN_MIN, 'panel screen on')); self.screen_on = True; self.l_at = t
            elif not viewing and self.screen_on:
                out.append(('L', 0, 0, 'panel screen off')); self.screen_on = False
        return out
    def next_seq(self):
        self.seq = self.seq + 1 if self.seq < 65000 else SEQ0
        return self.seq

    # ----- the page -----
    def key(self, k, down):
        if k not in KEYS: return
        t = self.clock()
        with self.lock:
            if down: self.down[k] = t; self.up_at.pop(k, None)
            elif k in self.down: self.up_at[k] = t
    def state(self, since):
        t = self.clock()
        with self.lock:
            self.seen = t
            first = max(since, self.nlines - len(self.lines))
            lines = list(self.lines)[first - (self.nlines - len(self.lines)):] if since >= 0 else list(self.lines)[-30:]
            fp1 = self.fp1
        run = [bool(fp1 and fp1[4 + 7 * c]) for c in (0, 1)]
        model = None
        if fp1:
            model = dict(airL=fp1[2] / 10, airR=fp1[9] / 10, heatL=fp1[3] / 10, heatR=fp1[10] / 10,
                         pwrL=fp1[5], pwrR=fp1[12], tgtL=fp1[4], tgtR=fp1[11])
        return dict(mode='remote', lcd=self.lcd or '00' * 20, age=round(t - self.lcd_at, 1) if self.lcd else None,
                    unknown=self.unknown, j26=lines, j26_next=self.nlines, running=run, model=model,
                    held=sorted(self.down))

    def start(self):
        page = self
        class H(Handler): pp = page
        self.server = Server(('127.0.0.1', self.port), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self
    def stop(self):
        if self.server: self.server.shutdown(); self.server.server_close(); self.server = None

class Handler(BaseHTTPRequestHandler):
    pp = None
    def log_message(self, *a): pass
    def send(self, code, body, ctype='application/json'):
        if isinstance(body, str): body = body.encode()
        self.send_response(code); self.send_header('Content-Type', ctype)
        self.send_header('Cache-Control', 'no-store'); self.send_header('Content-Length', str(len(body)))
        self.send_header('X-Frame-Options', 'DENY')      # no other page may show the buttons inside itself
        self.end_headers(); self.wfile.write(body)
    def ok_host(self):
        return (self.headers.get('Host') or '').split(':')[0] in ('127.0.0.1', 'localhost')
    def ok_origin(self):
        """Browsers name the page a request comes from. Only this panel's own page may use it."""
        o = self.headers.get('Origin')
        return o is None or o in ('http://%s:%d' % (h, self.pp.port) for h in ('127.0.0.1', 'localhost'))
    def do_GET(self):
        if not self.ok_host() or not self.ok_origin(): return self.send(403, 'local only', 'text/plain')
        path, _, q = self.path.partition('?')
        if path in ('/', '/index.html'):
            try: return self.send(200, open(self.pp.page, 'rb').read(), 'text/html; charset=utf-8')
            except OSError: return self.send(404, 'panel.html is missing next to j26panel.py', 'text/plain')
        if path == '/api/state':
            if self.headers.get('Sec-Fetch-Site', 'none') not in ('none', 'same-origin'): return self.send(403, 'refused', 'text/plain')
            since = -1
            for kv in q.split('&'):
                if kv.startswith('since='):
                    try: since = int(kv[6:])
                    except ValueError: pass
            return self.send(200, json.dumps(self.pp.state(since)))
        self.send(404, 'not found', 'text/plain')
    def do_POST(self):
        # The exact type: a page elsewhere may send "text/plain; application/json" without the browser asking us first.
        if not self.ok_host() or not self.ok_origin() or \
                (self.headers.get('Content-Type') or '').split(';')[0].strip().lower() != 'application/json':
            return self.send(403, 'refused', 'text/plain')
        n = min(int(self.headers.get('Content-Length') or 0), 2048)
        try: r = json.loads(self.rfile.read(n) or b'{}')
        except ValueError: return self.send(400, 'bad json', 'text/plain')
        if not isinstance(r, dict): return self.send(400, 'bad request', 'text/plain')
        if self.path == '/api/key':
            if isinstance(r.get('keys'), dict):
                for k, d in r['keys'].items(): self.pp.key(k, bool(d))
            else: self.pp.key(r.get('key'), bool(r.get('down')))
            return self.send(200, '{"ok":true}')
        self.send(200, '{"ok":false,"why":"not on the remote panel"}')
