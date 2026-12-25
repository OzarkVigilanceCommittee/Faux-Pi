# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Phone page for the J26 USB logger: watch the live log and type notes from a phone.

The usb-log window starts this by itself. It serves one small page on the home Wi-Fi:
  http://<this laptop's address>:8766      (the window shows the exact address and the access code)

Safety:
  - Home network only: requests from any address that isn't a private (home/LAN) address are refused.
  - Access code: 6 digits, made once and kept in bridge-settings.ini in your own settings folder
    (never in the FauxPi folder). Every request must carry it. After 5 wrong codes in a row the page
    ignores everyone for 5 minutes.
  - Notes only. The phone can't send the dryer anything: a note that starts with "/" is refused, so it
    can never become a dryer command. Notes land in the J26 LOG as [NOTE] lines, exactly like notes
    typed in the log window.
The page shows the log in plain words (starts, stops, answers, faults, notes, a reading every 5 minutes); the raw
lines are one tap away. The log files are not changed by any of this.
A phone.html / phone.js next to this file replaces the built-in page without restarting the log.
Standard library only.
"""
import hmac, ipaddress, json, os, secrets, socket, threading, time, urllib.parse
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import TCPServer

PORT = 8766
KEEP = 400                 # log lines the phone can scroll back through
NOTE_MAX = 300             # characters in one note
BAD_TRIES, LOCK_S = 5, 300

def new_code():
    return '%06d' % secrets.randbelow(1000000)

def lan_address():
    """This laptop's address on the home network (no packet is sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('192.168.255.255', 1)); return s.getsockname()[0]
    except OSError:
        return None
    finally: s.close()

def local_ok(ip):
    """True for this laptop and home-network addresses (192.168.x.x, 10.x.x.x, 172.16-31.x.x, IPv6 local)."""
    try: a = ipaddress.ip_address(ip.split('%')[0])
    except ValueError: return False
    if getattr(a, 'ipv4_mapped', None): a = a.ipv4_mapped
    return a.is_loopback or a.is_link_local or (a.is_private and not a.is_unspecified)

def clean_note(text):
    """One line of plain text, or (None, reason)."""
    t = ' '.join(''.join(c if c.isprintable() else ' ' for c in str(text)).split())
    if not t: return None, 'empty note'
    if t.startswith('/'): return None, 'notes only: the phone page never sends the dryer commands (no "/" at the front)'
    if len(t) > NOTE_MAX: return None, 'too long (%d characters, the most is %d)' % (len(t), NOTE_MAX)
    return t, ''

class Server(ThreadingHTTPServer):
    def server_bind(self):          # the standard one also looks up this computer's name, which can take long on a Mac
        TCPServer.server_bind(self); self.server_name, self.server_port = self.server_address[:2]

class PhonePage:
    def __init__(self, code, port=PORT, host='0.0.0.0', clock=time.monotonic):
        self.code, self.port, self.host, self.clock = code, port, host, clock
        self.lines = deque(maxlen=KEEP); self.seq = 0
        self.status = None; self.notes = deque()
        self.bad = 0; self.locked_until = 0
        self.lock = threading.Lock(); self.server = None

    # ----- called by the logger -----
    def add(self, stamp, text):
        with self.lock:
            self.seq += 1; self.lines.append((self.seq, stamp, text))

    def set_status(self, fp1, fan=(None, None), at=None):
        """Latest $FP1 values for the two chamber cards on the page."""
        out = {'faults': fp1[1], 'at': at, 'ch': []}
        for c in (0, 1):
            t, h, s, pw, rh, left, ph = fp1[2 + 7 * c: 9 + 7 * c]
            out['ch'].append({'temp': t / 10, 'heater': h / 10, 'set': s, 'power': pw, 'rh': rh,
                              'left': left, 'anneal': ph, 'fan': fan[c]})
        with self.lock: self.status = out

    def take(self):
        """Notes typed on the phone since the last call (oldest first)."""
        with self.lock:
            out = list(self.notes); self.notes.clear()
        return out

    def start(self):
        page = self
        class H(Handler): pp = page
        self.server = Server((self.host, self.port), H)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def stop(self):
        if self.server: self.server.shutdown(); self.server.server_close(); self.server = None

    # ----- used by the web handler -----
    def check(self, code):
        """'ok', 'bad' or 'locked'."""
        with self.lock:
            if self.clock() < self.locked_until: return 'locked'
            if code and hmac.compare_digest(str(code).encode(), self.code.encode()):
                self.bad = 0; return 'ok'
            self.bad += 1
            if self.bad >= BAD_TRIES: self.bad = 0; self.locked_until = self.clock() + LOCK_S
            return 'bad'

    def since(self, n):
        with self.lock:
            return {'lines': [l for l in self.lines if l[0] > n], 'last': self.seq, 'status': self.status}

    def queue_note(self, text):
        with self.lock: self.notes.append(text)

HERE = os.path.dirname(os.path.abspath(__file__))

def page_file(name, built_in):
    """phone.html / phone.js next to this file, read fresh on every request, so a newer page can be dropped in while
    the log runs (no restart). Without them, the page built into this file."""
    try:
        with open(os.path.join(HERE, name), encoding='utf-8') as f: return f.read()
    except OSError: return built_in

class Handler(BaseHTTPRequestHandler):
    pp = None
    server_version = 'FauxPi'; sys_version = ''

    def log_message(self, *a): pass        # keep the log window clean

    def send(self, code, body, ctype='application/json'):
        b = body.encode('utf-8') if isinstance(body, str) else body
        self.send_response(code)
        self.send_header('Content-Type', ctype + '; charset=utf-8')
        self.send_header('Content-Length', str(len(b)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'no-referrer')
        if ctype == 'text/html':
            self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'self'; "
                             "style-src 'unsafe-inline'; connect-src 'self'; form-action 'none'; frame-ancestors 'none'")
        self.end_headers(); self.wfile.write(b)

    def gate(self):
        """Home network + access code. Returns True when the request may go on."""
        if not local_ok(self.client_address[0]):
            self.send(403, json.dumps({'error': 'home network only'})); return False
        r = self.pp.check(self.headers.get('X-Code', ''))
        if r == 'ok': return True
        if r == 'locked':
            self.send(429, json.dumps({'error': 'too many wrong codes: wait 5 minutes'})); return False
        self.send(401, json.dumps({'error': 'wrong access code'})); return False

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        if u.path in ('/', '/index.html', '/app.js'):
            if not local_ok(self.client_address[0]): self.send(403, 'home network only', 'text/plain'); return
            if u.path == '/app.js': self.send(200, page_file('phone.js', APP_JS), 'application/javascript')
            else: self.send(200, page_file('phone.html', PAGE), 'text/html')
            return
        if u.path == '/api/log':
            if not self.gate(): return
            try: n = int(urllib.parse.parse_qs(u.query).get('since', ['0'])[0])
            except ValueError: n = 0
            self.send(200, json.dumps(self.pp.since(n))); return
        self.send(404, json.dumps({'error': 'not found'}))

    def do_POST(self):
        if urllib.parse.urlsplit(self.path).path != '/api/note': self.send(404, json.dumps({'error': 'not found'})); return
        if not self.gate(): return
        if (self.headers.get('Content-Type') or '').split(';')[0].strip() != 'application/json':
            self.send(415, json.dumps({'error': 'send JSON'})); return
        try:
            n = int(self.headers.get('Content-Length') or 0)
            if not 0 < n <= 4096: raise ValueError
            text = json.loads(self.rfile.read(n).decode('utf-8')).get('note', '')
        except (ValueError, AttributeError, UnicodeDecodeError):
            self.send(400, json.dumps({'error': 'bad request'})); return
        t, why = clean_note(text)
        if t is None: self.send(400, json.dumps({'error': why})); return
        self.pp.queue_note(t)
        self.send(200, json.dumps({'ok': True, 'note': t}))

    def do_PUT(self): self.send(405, json.dumps({'error': 'not allowed'}))
    do_DELETE = do_PATCH = do_OPTIONS = do_PUT

PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#14161a">
<title>Faux Pi dryer</title>
<style>
:root{--bg:#14161a;--card:#1f2228;--line:#2c3038;--text:#e8e8ea;--dim:#9a9ea8;--acc:#f0a030;--ok:#5fc97a;--bad:#ff6b6b;--note:#7fb8ff}
*{box-sizing:border-box}html,body{margin:0;height:100%;background:var(--bg);color:var(--text);
font:16px/1.35 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
body{display:flex;flex-direction:column;height:100dvh}
header{padding:8px 12px;display:flex;align-items:center;gap:8px;border-bottom:1px solid var(--line)}
header b{font-size:17px}#conn{margin-left:auto;font-size:13px;color:var(--dim)}
#conn.ok{color:var(--ok)}#conn.bad{color:var(--bad)}
#cards{display:grid;grid-template-columns:1fr 1fr;gap:8px;padding:8px 12px}
.card{background:var(--card);border-radius:10px;padding:8px 10px}
.card .h{display:flex;justify-content:space-between;font-size:14px;color:var(--dim)}
.card .st{font-weight:700}.card .st.on{color:var(--acc)}.card .st.hold{color:var(--ok)}
.card .t{font-size:26px;font-weight:650;font-variant-numeric:tabular-nums;margin:2px 0}
.card .r{font-size:13px;display:flex;justify-content:space-between;border-top:1px solid #2a2d34;padding:2px 0}
.card .r span:first-child{color:var(--dim)}
#faults{display:none;margin:0 12px 4px;padding:8px 10px;border-radius:8px;background:#4a1d1d;color:#ffd0d0;font-weight:600}
#upd{padding:0 12px;font-size:12px;color:var(--dim)}
.sec{padding:6px 12px 2px;font-size:13px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;color:var(--dim);display:flex;align-items:center;gap:8px;flex-wrap:wrap}
#views{display:flex;gap:4px;text-transform:none;letter-spacing:0;margin-left:auto}
#views button{background:var(--card);color:var(--text);border:1px solid var(--line);border-radius:14px;padding:4px 10px;font-size:13px}
#views button.on{background:var(--acc);color:#000;border-color:var(--acc);font-weight:700}
#rawbtn{display:block;margin:6px auto 0;background:none;border:0;color:var(--dim);font-size:12px;text-decoration:underline}
#log{flex:1;overflow-y:auto;padding:4px 12px;font-size:15px;line-height:1.35;word-break:break-word}
#log div{padding:4px 0;border-bottom:1px solid #1d2026;display:flex;gap:8px}
#log .tm{color:var(--dim);flex:none;min-width:62px;font-size:13px;padding-top:1px;font-variant-numeric:tabular-nums}
#log .note{color:var(--note);font-weight:600}#log .good{color:var(--ok)}#log .bad{color:var(--bad);font-weight:600}
#log .ev{color:var(--acc);font-weight:600}#log .rd{white-space:pre-line;font-variant-numeric:tabular-nums;color:#c9ccd3;font-size:14px}#log .dim{color:var(--dim)}
#log.raw{font:12px/1.4 ui-monospace,Consolas,monospace}
#jump{display:none;position:fixed;right:14px;bottom:150px;background:var(--acc);color:#000;border:0;border-radius:18px;padding:6px 12px;font-weight:600}
footer{border-top:1px solid var(--line);padding:8px 12px calc(8px + env(safe-area-inset-bottom))}
#chips{display:flex;gap:6px;overflow-x:auto;margin-bottom:6px}
#chips button{flex:none;background:var(--card);color:var(--text);border:1px solid var(--line);border-radius:16px;padding:5px 11px;font-size:14px}
#row{display:flex;gap:8px}#note{flex:1;font-size:17px;padding:10px;border-radius:8px;border:1px solid var(--line);background:#0e1013;color:var(--text)}
#send{font-size:17px;padding:10px 16px;border-radius:8px;border:0;background:var(--acc);color:#000;font-weight:700}
#send:disabled{opacity:.5}#msg{font-size:13px;min-height:18px;color:var(--dim);margin-top:4px}#msg.bad{color:var(--bad)}#msg.ok{color:var(--ok)}
#login{position:fixed;inset:0;background:var(--bg);display:none;flex-direction:column;align-items:center;justify-content:center;gap:12px;padding:24px;text-align:center;z-index:5}
#login input{font-size:28px;letter-spacing:6px;width:200px;text-align:center;padding:10px;border-radius:8px;border:1px solid var(--line);background:#0e1013;color:var(--text)}
#login button{font-size:18px;padding:10px 24px;border-radius:8px;border:0;background:var(--acc);color:#000;font-weight:700}
#login p{color:var(--dim);max-width:320px}
</style></head><body>
<div id="login"><b style="font-size:20px">Faux Pi dryer</b>
<p>Type the 6-digit access code shown in the USB log window on the laptop.</p>
<input id="code" inputmode="numeric" autocomplete="off" maxlength="6" pattern="[0-9]*">
<button id="go">Open</button><p id="lmsg"></p></div>
<header><b>Faux Pi dryer</b><span id="conn">connecting...</span></header>
<div class="sec">Right now</div><div id="cards"></div>
<div id="faults"></div>
<div id="upd"></div>
<div class="sec">What happened <span id="views"><button data-v="every" class="on">Live readings</button><button data-v="events">Events only</button><button data-v="notes">My notes</button></span></div>
<input type="checkbox" id="every" hidden checked><input type="checkbox" id="notesonly" hidden><input type="checkbox" id="raw" hidden>
<div id="log"></div><button id="jump">newest &#8595;</button>
<footer><div class="sec" style="padding:0 0 6px">Add a note to the log</div>
<div id="chips"></div>
<div id="row"><input id="note" placeholder="e.g. D4 probe 45.8" autocomplete="off" enterkeyhint="send" maxlength="300"><button id="send">Add note</button></div>
<div id="msg"></div><button id="rawbtn">Show raw dryer codes (troubleshooting)</button></footer>
<script src="app.js"></script></body></html>"""

APP_JS = r"""'use strict';
const $ = id => document.getElementById(id);
const CHIPS = ['probe L ', 'probe R ', 'lid opened', 'lid closed', 'Part ', 'start ', 'pass', 'FAIL '];
const SIDES = ['Left', 'Right'];
const READING_EVERY = 300;            // seconds between plain readings in the log while a chamber runs
let code = localStorage.getItem('fpcode') || '', since = 0, timer = null, fails = 0, stick = true;
let all = [];                         // [stamp, text] as received, for the raw view
let prev = null, lastReading = -1e9, cableOk = 0;
const log = $('log');

function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
function left(s) { const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60); return h ? h + ' h ' + m + ' min' : m + ' min'; }
function clock(stamp) {                // "2026-12-22 16:59:04.482" -> "4:59 PM" (laptop time)
  let h = +stamp.slice(11, 13); const m = stamp.slice(14, 16), ap = h < 12 ? 'AM' : 'PM';
  h = h % 12 || 12; return h + ':' + m + ($('every').checked ? ':' + stamp.slice(17, 19) : '') + ' ' + ap;
}
function secs(stamp) { return Date.parse(stamp.slice(0, 19).replace(' ', 'T')) / 1000; }
function deg(t) { return t.replace(/(\d+(\.\d+)?) C\b/g, '$1 \u00B0C'); }
function fault(n) {
  if (!n) return '';
  const known = {32: 'E3: lid open too long, heater off. Close the lid and clear it on the dryer.'};
  return known[n] || ('fault code ' + n);
}

function showLogin(why) { $('login').style.display = 'flex'; $('lmsg').textContent = why || ''; $('code').value = ''; $('code').focus(); }
$('go').addEventListener('click', () => { code = $('code').value.trim(); localStorage.setItem('fpcode', code); $('login').style.display = 'none'; since = 0; all = []; prev = null; log.textContent = ''; poll(); });
$('code').addEventListener('keydown', e => { if (e.key === 'Enter') $('go').click(); });

// ---------- raw line -> plain words (or nothing). Returns [[class, text], ...] ----------
function fp1(t) {
  const v = t.slice(5).split(',').map(Number);
  if (v.length !== 16 || v.some(isNaN)) return null;
  const ch = [0, 1].map(c => { const b = 2 + 7 * c; return {temp: v[b] / 10, heater: v[b + 1] / 10, set: v[b + 2], power: v[b + 3], rh: v[b + 4], left: v[b + 5], anneal: v[b + 6]}; });
  return {up: v[0], faults: v[1], ch};
}
function events(s, stamp) {           // what changed since the last status line
  const out = [];
  if (prev) {
    s.ch.forEach((c, i) => {
      const p = prev.ch[i], n = SIDES[i];
      if (!p.set && c.set) out.push(['ev', n + ' chamber started: ' + c.set + ' \u00B0C, ' + left(c.left) + (c.anneal ? ' (annealing)' : '')]);
      else if (p.set && !c.set) out.push(['ev', n + ' chamber ' + (p.left <= 70 ? 'finished' : 'stopped') + ' (it was at ' + p.temp.toFixed(1) + ' \u00B0C)']);
      else if (p.set && c.set !== p.set) out.push(['ev', n + ' setting changed: ' + p.set + ' \u2192 ' + c.set + ' \u00B0C']);
      if (c.set && c.anneal !== p.anneal && c.anneal) out.push(['ev', n + ' annealing: stage ' + c.anneal]);
    });
    if (s.faults !== prev.faults) out.push(s.faults ? ['bad', 'FAULT: ' + fault(s.faults)] : ['good', 'Fault cleared']);
  }
  const t = secs(stamp);
  if ($('every').checked || (s.ch.some(c => c.set) && t - lastReading >= READING_EVERY)) {
    lastReading = t;
    out.push(['rd', s.ch.map((c, i) => SIDES[i] + ' ' + c.temp.toFixed(1) + '\u00B0' + (c.set ? '  set ' + c.set + '\u00B0  heater ' +
      c.heater.toFixed(0) + '\u00B0 ' + c.power + '%' : '  off')).join('\n') + (s.faults ? '\nFAULT: ' + fault(s.faults) : '')]);
  }
  prev = s;
  return out;
}
const DRYER_SAYS = [[/end (left|right) dry mission/i, m => ['ev', 'Dryer: ' + m[1].toLowerCase() + ' chamber timer finished']],
                    [/^Software version:\s*([^,]+)/i, m => ['dim', 'Dryer started up (factory software ' + m[1] + ')']]];
function plain(stamp, t) {
  if (t.startsWith('$FP1,')) { const s = fp1(t); return s ? events(s, stamp) : []; }
  if (t.startsWith('[NOTE] ')) return [['note', 'Note: ' + t.slice(7)]];
  if (t.startsWith('[LOGGER] ')) {
    const x = t.slice(9);
    let m = x.match(/^ANSWER (.*?): (.*)$/);
    if (m) {
      const ok = m[2].startsWith('OK'), what = m[1].charAt(0).toUpperCase() + m[1].slice(1);
      if (ok && /^(start|stop|temp|time) /.test(m[1]) && m[2] === 'OK') return [];   // the status line shows the change in words
      return [[ok ? 'good' : 'bad', (ok ? '\u2713 ' : '\u2717 ') + deg(what) + (ok ? m[2].slice(2).replace(/^ - /, ': ') : ': ' + m[2])]];
    }
    m = x.match(/^last (\d+) min: (\d+) status lines.*?(\d+) garbled, about (\d+) missed/);
    if (m) {
      if (+m[3] || +m[4]) return [['bad', 'Cable check: ' + m[3] + ' garbled, about ' + m[4] + ' missed in the last ' + m[1] + ' min']];
      return [];                       // healthy 15-minute check: nothing to say
    }
    m = x.match(/^the dryer restarted/);
    if (m) return [['ev', 'The dryer restarted']];
    return [['dim', deg(x)]];
  }
  if (t.startsWith('[PANEL] ')) return [['dim', 'Remote panel: ' + t.slice(8)]];
  if (t.startsWith('[UPDATE] ') || t.startsWith('[BRIDGE] ')) { const x = t.replace(/^\[\w+\]\s*/, ''); return x.trim() ? [['dim', x.trim()]] : []; }
  if (/^\[(SENT|TYPED|FROM FILE|GARBLED)\] /.test(t) || t.startsWith('$FP')) return [];   // the ANSWER line says it in words
  if (/^[\d,\s-]+$/.test(t)) return [];                                                     // a cut-off status line
  for (const [re, f] of DRYER_SAYS) { const m = t.match(re); if (m) return [f(m)]; }
  return [['dim', 'Dryer says: ' + t]];
}

function row(stamp, cls, text, rawView) {
  const d = el('div'); d.dataset.k = cls;
  d.append(el('span', 'tm', rawView ? stamp.slice(11, 19) : clock(stamp)), el('span', cls, text));
  return d;
}
function addLines(lines) {
  const raw = $('raw').checked, no = $('notesonly').checked;
  for (const [n, stamp, text] of lines) {
    all.push([stamp, text]);
    for (const [cls, words] of plain(stamp, text)) if (!raw && (!no || cls === 'note')) log.append(row(stamp, cls, words, false));
    if (raw && (!no || text.startsWith('[NOTE] '))) log.append(row(stamp, '', text, true));
  }
  if (all.length > 2000) all = all.slice(-1500);
  while (log.children.length > 500) log.firstChild.remove();
  if (stick) log.scrollTop = log.scrollHeight;
}
function redraw() {                    // view switched: build the list again from what was received
  const keep = all; all = []; prev = null; lastReading = -1e9; log.textContent = '';
  log.className = $('raw').checked ? 'raw' : '';
  addLines(keep.map((l, i) => [i, l[0], l[1]]));
}
function view(v) {
  $('every').checked = v === 'every'; $('notesonly').checked = v === 'notes'; $('raw').checked = false;
  for (const b of document.querySelectorAll('#views button')) b.className = b.dataset.v === v ? 'on' : '';
  $('rawbtn').textContent = 'Show raw dryer codes (troubleshooting)'; redraw();
}
for (const b of document.querySelectorAll('#views button')) b.addEventListener('click', () => view(b.dataset.v));
$('rawbtn').addEventListener('click', () => {
  if ($('raw').checked) { view('every'); return; }
  $('raw').checked = true; $('every').checked = $('notesonly').checked = false;
  for (const b of document.querySelectorAll('#views button')) b.className = '';
  $('rawbtn').textContent = 'Back to plain English'; redraw();
});
log.addEventListener('scroll', () => { stick = log.scrollTop + log.clientHeight >= log.scrollHeight - 30; $('jump').style.display = stick ? 'none' : 'block'; });
$('jump').addEventListener('click', () => { stick = true; log.scrollTop = log.scrollHeight; $('jump').style.display = 'none'; });

// ---------- chamber cards ----------
function cardRow(a, b) { const r = el('div', 'r'); r.append(el('span', '', a), el('span', '', b)); return r; }
function cards(s) {
  const box = $('cards'); box.textContent = '';
  if (!s) { box.append(el('div', 'card', 'Waiting for the dryer...')); return; }
  s.ch.forEach((c, i) => {
    const card = el('div', 'card'), h = el('div', 'h');
    let state = 'Off', cls = 'st';
    if (c.set) { const hold = c.temp >= c.set - 3; state = c.anneal ? 'Annealing' : hold ? 'Holding' : 'Heating'; cls += hold && !c.anneal ? ' hold' : ' on'; }
    h.append(el('span', '', SIDES[i]), el('span', cls, state));
    card.append(h, el('div', 't', c.temp.toFixed(1) + ' \u00B0C'));
    const fan = c.fan === null || c.fan === undefined ? '' : 'fan ' + (c.fan ? 'on' : 'off');
    if (c.set) {
      card.append(cardRow('Set ' + c.set + ' \u00B0C', left(c.left) + ' left'),
                  cardRow('Heater ' + c.heater.toFixed(0) + ' \u00B0C', c.power + '%'));
      if (c.anneal) card.append(cardRow('Anneal', 'stage ' + c.anneal));
    } else card.append(cardRow('Heater ' + c.heater.toFixed(0) + ' \u00B0C', ''));
    card.append(cardRow(c.rh ? 'Humidity ' + c.rh + '%' : '', fan));
    box.append(card);
  });
  const f = $('faults'); f.style.display = s.faults ? 'block' : 'none'; f.textContent = s.faults ? 'FAULT: ' + fault(s.faults) : '';
  $('upd').textContent = s.at ? 'Last reading ' + clock('0000-00-00 ' + s.at).replace(/:\d\d (AM|PM)$/, '') +
    ':' + s.at.slice(6, 8) + ' ' + (+s.at.slice(0, 2) < 12 ? 'AM' : 'PM') : '';
  if (stick) log.scrollTop = log.scrollHeight;
}

function conn(ok, text) { const c = $('conn'); c.className = ok ? 'ok' : 'bad'; c.textContent = text; }
async function api(path, opts) {
  opts = opts || {}; opts.headers = Object.assign({'X-Code': code}, opts.headers || {}); opts.cache = 'no-store';
  const r = await fetch(path, opts); let j = {}; try { j = await r.json(); } catch (e) {}
  return [r.status, j];
}
async function poll() {
  clearTimeout(timer);
  if (!code) { showLogin(); return; }
  try {
    const [st, j] = await api('/api/log?since=' + since);
    if (st === 401) { showLogin('That code is wrong. Check the laptop window.'); return; }
    if (st === 429) { showLogin(j.error); return; }
    if (st !== 200) throw new Error(j.error || ('error ' + st));
    if (j.last < since) { since = 0; all = []; prev = null; log.textContent = ''; timer = setTimeout(poll, 100); return; }   // logger restarted
    addLines(j.lines); since = j.last; cards(j.status); fails = 0;
    conn(true, 'live');
  } catch (e) { fails++; conn(false, fails > 2 ? 'laptop not reachable' : 'reconnecting...'); }
  timer = setTimeout(poll, document.hidden ? 5000 : 2000);
}
document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(); });

function msg(text, cls) { const m = $('msg'); m.textContent = text; m.className = cls || ''; }
async function send() {
  const t = $('note').value.trim(); if (!t) return;
  if (t.startsWith('/')) { msg('Notes only: the phone page never sends the dryer commands.', 'bad'); return; }
  $('send').disabled = true;
  try {
    const [st, j] = await api('/api/note', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({note: t})});
    if (st === 200) { $('note').value = ''; msg('Added to the log: ' + j.note, 'ok'); setTimeout(poll, 600); }
    else if (st === 401) { showLogin('That code is wrong. Check the laptop window.'); }
    else msg('Not added: ' + (j.error || ('error ' + st)) + '. Your text is still in the box.', 'bad');
  } catch (e) { msg('Not added: the laptop is not reachable. Your text is still in the box.', 'bad'); }
  $('send').disabled = false;
}
$('send').addEventListener('click', send);
$('note').addEventListener('keydown', e => { if (e.key === 'Enter') send(); });
for (const c of CHIPS) { const b = el('button', '', c.trim()); b.addEventListener('click', () => { const n = $('note'); n.value = (n.value && !n.value.endsWith(' ') ? n.value + ' ' : n.value) + c; n.focus(); }); $('chips').append(b); }
cards(null); poll();
"""
