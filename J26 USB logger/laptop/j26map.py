# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Heater limit map: finds the most power the heater can take at every chamber temperature.
Needs dryer firmware with command set 5 (/power) and the J26 log window running.

    python j26map.py both            the whole map, left then right (about 5 hours; one chamber heats at a time)
    python j26map.py left            one chamber
    python j26map.py right cold      only one run of a chamber (cold, warm or steps)
    python j26map.py result          only the result table, from the runs so far
(macOS and Linux: bash fauxpi.sh map both | left | right cold | result, in a second terminal window)

Each chamber gets three runs up to a setting of 100 C, EMPTY, lid closed:
  cold  from a cool chamber (under 35 C), 100 % power until the heater nears 127 C
  warm  the same after the chamber was held at 75 C for 40 minutes (everything inside is hot)
  steps the same start as warm, but at 25, 30, 35, 40 and 45 % power for 5 minutes each
In the first two, the power then goes up and down in small steps so the heater stays at about 128 C while the
chamber gets warmer. The power that does it is the limit at that chamber temperature.

This tool only writes commands into send-to-dryer.txt and reads the J26 FULL log. The log window takes them after you
typed  /allow heat  there. The dryer itself ends the
fixed power at a 135 C heater, near the setting, and 60 s after the last command, and every safety stop
stays on. The dryer only gets 10 minutes of run time at once, renewed every minute: if this tool, the log or the
laptop goes away, the dryer's own timer switches the heat off within 10 minutes. Closing this window stops the
chamber too. If the log stops, a fault shows, the heater switches itself off or anything looks wrong, the tool
stops the chamber and ends. A heater that switched itself off is written into HEATER CUTOUTS.csv.
128 C: on the developer's dryer the left heater switched itself off at 130.7 C at full power."""
import csv, datetime, os, sys, threading, time

GOAL, TOPT = 127.0, 128.0       # heater: where the steps aim, and the forecast that lowers the power
SETTING = 100
END_AIR = SETTING - 3.0         # reading where a run is over (the dryer ends the fixed power at 98)
KNEE = 45                       # % power; from here to 100 % the heater gives nearly the same heat
LOOK, LOOK_FULL = 90.0, 35.0    # s, how far ahead the forecast looks (at full power the heater rises fast and levels off)
STEPS, STEP_S = (25, 30, 35, 40, 45), 300      # the steps run: % power, s each
COOL, SOAK, SOAK_S = 35.0, 75, 40 * 60
MAX_RIDE = 100 * 60             # s
KEEP, RENEW = 10, 60            # minutes of run time given at once; s between renewals

class Stopped(Exception): pass

class Cutout:
    """Spots a heater that switches itself off: its reading falls although the power stays on. Some dryers' heaters do
    that near 100 C chamber heat, without a fault code (found by the X4L: Dry Harder project). Without this check the
    falling heater would look like room for more power.
    step() returns None, or (s, chamber C, heater C) of the moment before the heater went off."""
    LOOK, HOLD, POWER, FALL, AIR = 24, 20, 15, 5.0, 2.0     # s back, s the power was on, % at least, heater C down, air C down at most (lid)
    U, Q = (0, 10, 20, 25, 30, 37, 45, 100), (0, .05, .14, .28, .48, .70, .88, 1)       # power % -> share of full heat (firmware/cc2/cc2_core.h)
    def heat(self, u):
        for i in range(1, len(self.U)):
            if u <= self.U[i]: return self.Q[i - 1] + (u - self.U[i - 1]) * (self.Q[i] - self.Q[i - 1]) / (self.U[i] - self.U[i - 1])
        return 1.0
    def __init__(self): self.h = []
    def step(self, t, air, heat, power):
        self.h = [x for x in self.h if x[0] > t - 90] + [(t, air, heat, power)]; h = self.h
        if t - h[0][0] < self.HOLD or min(x[3] for x in h if x[0] >= t - self.HOLD) < self.POWER: return None
        pk = max((x for x in h if x[0] >= t - self.LOOK), key=lambda x: (x[2], x[0]))
        if pk[2] - heat < self.FALL or pk[1] - air > self.AIR: return None
        top = max(self.heat(x[3]) for x in h if pk[0] - 60 <= x[0] <= pk[0]); low = min(self.heat(x[3]) for x in h if x[0] >= pk[0])
        if pk[2] - heat < self.FALL + (pk[2] - pk[1]) * max(0.0, 1 - low / top): return None       # less heat asked for: the heater may cool this much
        return pk[:3]

class Ride:
    """One chamber's steps. step(row) is called for every log row and returns the commands to send.
    row: t (s), air (reading C), heater C, target C (0 = off), power %, fan, faults"""
    def __init__(self, side, kind, minutes=KEEP):
        self.side, self.kind, self.minutes = side, kind, minutes
        self.phase, self.p, self.sent, self.since, self.t0 = 'check', 0, -1e9, 0.0, None
        self.hist, self.rows, self.done, self.words, self.wait_said = [], [], False, '', False
        self.watch, self.cutout, self.started = Cutout(), None, None
    def step(self, r):
        """One log row -> the commands to send. Keeps the dryer's own timer a few minutes ahead, never more."""
        t, cmds = r['t'], self.run(r)
        if any(c.startswith('/start') for c in cmds): self.started = self.renewed = t
        elif self.started is not None and not self.done and t - self.renewed >= RENEW:
            self.renewed = t; cmds = cmds + ['/time %s %d' % (self.side, self.minutes)]
        return cmds
    def trend(self):
        """Heater now and its change per second, from the last 40 s."""
        h = [x for x in self.hist if x[0] > self.hist[-1][0] - 40]; n = len(h)
        mt, mv = sum(x[0] for x in h) / n, sum(x[1] for x in h) / n
        d = sum((x[0] - mt) ** 2 for x in h)
        k = sum((x[0] - mt) * (x[1] - mv) for x in h) / d if d else 0.0
        return mv + k * (self.hist[-1][0] - mt), k
    def set(self, t, p):
        self.p, self.sent, self.since = p, t, t
        return ['/power %s %d' % (self.side, p)]
    def run(self, r):
        t, air, heat = r['t'], r['air'], r['heater']
        if r['faults']: raise Stopped('the dryer reports fault %d' % r['faults'])
        if self.t0 is None: self.t0 = t
        self.hist = [x for x in self.hist if x[0] > t - 60] + [(t, heat)]
        self.slow = [x for x in getattr(self, 'slow', []) if x[0] > t - 90] + [(t, heat, air)]
        if self.phase == 'check':
            if r['target'] and t - self.t0 < 15: return []          # the stop of the run before needs a moment to show
            if r['target']: raise Stopped('the %s chamber is already running' % self.side)
            if self.kind == 'cold' and air > COOL:
                if not self.wait_said: self.wait_said = True; self.words = 'waiting for the %s chamber to cool from %.0f to %.0f C' % (self.side, air, COOL)
                return []
            self.t0 = t
            if self.kind != 'cold':
                self.phase = 'soak'; self.words = 'holding %d C for %d minutes' % (SOAK, SOAK_S // 60); return ['/start %s %d %d' % (self.side, SOAK, self.minutes)]
            self.phase = 'begin'; self.words = 'starting from %.0f C' % air; return ['/start %s %d %d' % (self.side, SETTING, self.minutes)]
        if not r['target']:
            if t - self.t0 < 15: return []                      # the start needs a moment to show
            raise Stopped('the %s chamber is off (a safety stop, a key press or the timer)' % self.side)
        off = self.watch.step(t, air, heat, r['power'])
        if off:
            if self.rows: self.rows = [x for x in self.rows if x[0] <= off[0] - self.ride0]     # what came after says nothing about the limit
            self.cutout = (r['power'], off[1], off[2], heat)
            raise Stopped('THE HEATER SWITCHED ITSELF OFF at %.1f C (chamber %.1f C, power %.0f %%): it is at %.1f C now with the power still on' % (off[2], off[1], r['power'], heat))
        if self.phase == 'soak':
            if air < SOAK - 3: self.warm_at = None
            elif getattr(self, 'warm_at', None) is None: self.warm_at = t
            if t - self.t0 > 2 * 3600 - 1200: raise Stopped('the chamber never settled at %d C' % SOAK)
            if getattr(self, 'warm_at', None) is None or t - self.warm_at < SOAK_S: return []
            self.phase = 'begin'; self.t0 = t; return ['/temp %s %d' % (self.side, SETTING)]
        if self.phase == 'begin':
            if r['target'] != SETTING:
                if t - self.t0 > 20: raise Stopped('the dryer did not take the setting of %d C' % SETTING)
                return []
            if t - self.t0 < 4: return []
            self.phase = 'ride'; self.ride0 = t; self.words = 'full power' if self.kind != 'steps' else 'steps of %s %%' % ', '.join(map(str, STEPS))
            return self.set(t, 100 if self.kind != 'steps' else STEPS[0])
        # ride
        if not r['fan']: raise Stopped('the fan output is off')
        s = self.slow; h = [x[1] for x in s]
        if self.p > KNEE and t - self.since > 90 and t - s[0][0] > 80 and max(h) - min(h) < 0.25 and air - s[0][2] > 1.0:
            raise Stopped('the heater reading stands still at %.1f C at full power while the chamber warms up' % heat)
        if heat >= 136.5: raise Stopped('the heater reached %.1f C' % heat)
        if t - self.ride0 > MAX_RIDE: self.words = 'time limit reached'; return self.finish()
        if air >= END_AIR: self.words = 'setting reached'; return self.finish()
        now, k = self.trend(); ahead = now + (LOOK_FULL if self.p > KNEE else LOOK) * k
        if abs(r['power'] - self.p) <= 1: self.rows.append((t - self.ride0, air, heat, self.p, 60 * k))
        elif t - self.since > 8 and heat < 134 and t - self.sent > 5: return self.set(t, self.p)      # the dryer ended it: set it again
        if heat >= 134.7: return self.set(t, max(15, min(self.p, KNEE) - 6)) if t - self.since > 6 else []
        if self.kind == 'steps':
            n = int((t - self.ride0) // STEP_S)
            if ahead > TOPT and t - self.since >= 15: self.top = self.p - 2; return self.set(t, max(15, self.top))
            if n >= len(STEPS): self.words = 'all steps done'; return self.finish()
            p = min(STEPS[n], getattr(self, 'top', 100))
            if p > self.p: return self.set(t, p)
        elif self.p > KNEE:
            if ahead >= TOPT: self.words = 'heater near its limit at a %.0f C chamber: stepping' % air; return self.set(t, KNEE - 3)
        elif t - self.since >= 40 or (ahead > TOPT + 3 and t - self.since >= 15):
            if ahead > TOPT: return self.set(t, max(15, self.p - (1 if ahead < TOPT + 1.5 else 2 if ahead < TOPT + 4 else 4)))
            if now < GOAL - 1 and ahead < GOAL - .5:
                if self.p < KNEE: return self.set(t, min(KNEE, self.p + (1 if ahead > GOAL - 3 else 2)))
                if ahead < GOAL - 4: return self.set(t, 100)
        if t - self.sent >= 15: self.sent = t; return ['/power %s %d' % (self.side, self.p)]
        return []
    def finish(self):
        self.done = True; return ['/power %s normal' % self.side, '/stop %s' % self.side]

def table(rows, wide=2.5):
    """rows (s, air, heater, power, C/min) -> [(chamber C, power %, heater C, seconds)] where the power stood just under
    the limit: heater 125 to 129 and changing slower than 1.5 C a minute; and the full-power part [(chamber C, hottest heater)]."""
    edge, full = {}, {}
    for a, b in zip(rows, rows[1:]):
        dt = min(b[0] - a[0], 5.0); k = round(a[1] / wide) * wide
        if a[3] > KNEE: full[k] = max(full.get(k, 0), a[2])
        elif GOAL - 2 <= a[2] <= TOPT + 1 and abs(a[4]) < 1.5:
            e = edge.setdefault(k, [0, 0, 0]); e[0] += dt; e[1] += dt * a[3]; e[2] += dt * a[2]
    return [(k, e[1] / e[0], e[2] / e[0], e[0]) for k, e in sorted(edge.items()) if e[0] >= 20], sorted(full.items())

# ---------------- the laptop side ----------------
def full_log(folder): return os.path.join(folder, 'J26 FULL %s.csv' % datetime.date.today().isoformat())

class Tail:
    """New rows of today's J26 FULL log."""
    def __init__(self, folder, side):
        self.folder, self.side, self.path, self.pos, self.head = folder, side, None, 0, None
    def rows(self):
        p = full_log(self.folder)
        if p != self.path:
            if not os.path.exists(p): return
            with open(p, encoding='utf-8', errors='replace', newline='') as f: self.head = next(csv.reader([f.readline()]))
            self.path, self.pos = p, os.path.getsize(p) if self.path is None else 0
        with open(p, 'rb') as f: f.seek(self.pos); data = f.read()
        n = data.rfind(b'\n') + 1; self.pos += n
        for x in csv.reader(data[:n].decode('utf-8', 'replace').splitlines()):
            if len(x) != len(self.head) or x == self.head: continue
            v = dict(zip(self.head, x)); s = self.side[0].upper(); o = 'LR'.replace(s, '')
            try:
                yield dict(t=time.time(), air=float(v[s + ' chamber C']), heater=float(v[s + ' heater C']), target=int(float(v[s + ' target C'])),
                           power=float(v[s + ' heater output %']), fan=int(v[s + ' fan']), faults=int(v['faults']), other=int(float(v[o + ' target C'])))
            except (KeyError, ValueError): pass

def say(text): print('%s  %s' % (datetime.datetime.now().strftime('%H:%M:%S'), text), flush=True)

CLOSING = threading.Event()     # this window is being closed: from here on only its stop goes out
BUSY = threading.RLock()

def refused(folder): return os.path.exists(os.path.join(folder, 'send-to-dryer.refused.txt'))

def send(folder, lines, wait=20, last=False):
    """Into send-to-dryer.txt; the J26 log window takes it within a second or two. True = it took all of it.
    False = nobody took it (then it is removed again, so it can't start heat later), or it was refused: refused()."""
    p = os.path.join(folder, 'send-to-dryer.txt'); t = time.time()
    def taken(end):
        while os.path.exists(p) or os.path.exists(p + '.taken'):
            if time.time() > end or (CLOSING.is_set() and not last): return False
            time.sleep(.1)
        return True
    free = taken(t + (1.5 if last else wait))
    with BUSY:
        if CLOSING.is_set() and not last: return False
        if not free and not last: return False              # (the last stop goes first, whatever is waiting there)
        for i in range(10):         # Windows: a virus scanner or a sync program can hold a file for a moment
            try:
                with open(p + '.new', 'w', encoding='utf-8') as f: f.write('\n'.join(lines) + '\n')
                os.replace(p + '.new', p); break
            except OSError:
                if i == 9: return False
                time.sleep(.1)
    if taken(time.time() + (2.5 if last else wait)): return not refused(folder)
    if not any(l.startswith('/stop') for l in lines) and not CLOSING.is_set():
        try: os.remove(p)
        except OSError: pass
    return False

def off_words(ok):
    return ('The dryer says this chamber is off.' if ok else
            "THE STOP IS NOT CONFIRMED. Turn this chamber off on the dryer itself. If you can't, its own timer switches the heat off within %d minutes." % KEEP)

def stop(folder, side, tail, sleep=time.sleep, sent=False):
    """Heat off, and True only when the dryer's own status shows it."""
    try:
        if not sent: send(folder, ['/power %s normal' % side, '/stop %s' % side])
    except OSError: pass
    for i in range(20):
        sleep(1)
        try: rows = list(tail.rows())
        except OSError: rows = []
        if rows and not rows[-1]['target']: return True
        if i == 9:
            try: send(folder, ['/stop %s' % side], 5)       # once more
            except OSError: pass
    return False

ACTIVE = []                     # (log folder, chamber) while a run of this tool may be heating

def closing():
    """Windows is closing this window: the stop has to go out now, there are only a few seconds."""
    CLOSING.set()
    with BUSY: runs = list(ACTIVE)
    for folder, side in runs:
        try: send(folder, ['/power %s normal' % side, '/stop %s' % side, 'heater limit map: its window was closed'], last=True)
        except OSError: pass

def catch_close():
    """Closing the window stops the chamber too. macOS and Linux: like Ctrl+C. Windows: a handler of its own."""
    if os.name != 'nt':
        import j26host
        j26host.close_is_ctrl_c(); return
    import ctypes
    def on_event(ev):
        if ev in (1, 2, 5, 6): closing()                    # Ctrl+Break, window closed, log off, shut down
        return 0
    catch_close.keep = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_uint)(on_event)
    ctypes.windll.kernel32.SetConsoleCtrlHandler(catch_close.keep, 1)

def ask_allowed(folder, wait=300):
    """The log window only takes heat commands from a file after /allow heat. Waits for that. False = no."""
    end = time.time() + wait; told = False
    while True:
        if send(folder, ['/allow ask heat']): return True
        if not refused(folder): print('The J26 log window does not answer. Open it first ("Start the J26 log"), then start this again.'); return False
        if not told: told = True; say('Waiting for your OK: in the J26 LOG WINDOW type  /allow heat  and press Enter.')
        if time.time() > end: print('No OK after %d minutes. Nothing was sent.' % (wait // 60)); return False
        time.sleep(3)

def out_file(folder): return os.path.join(folder, 'HEATER LIMIT MAP %s.csv' % datetime.date.today().isoformat())

def save(folder, ride):
    p = out_file(folder); new = not os.path.exists(p)
    with open(p, 'a', encoding='utf-8', newline='') as f:
        w = csv.writer(f)
        if new: w.writerow(['chamber', 'run', 's', 'chamber C', 'heater C', 'power %', 'heater C/min'])
        for x in ride.rows: w.writerow([ride.side, ride.kind, '%.1f' % x[0], x[1], x[2], x[3], '%.2f' % x[4]])

def cut_file(folder): return os.path.join(folder, 'HEATER CUTOUTS.csv')

def save_cutout(folder, ride):
    p = cut_file(folder); new = not os.path.exists(p)
    with open(p, 'a', encoding='utf-8', newline='') as f:
        w = csv.writer(f)
        if new: w.writerow(['time', 'chamber', 'run', 'power %', 'chamber C', 'heater C before', 'heater C when stopped'])
        w.writerow([datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'), ride.side, ride.kind] + ['%.1f' % x for x in ride.cutout])

def result(folder):
    runs = {}
    if os.path.exists(cut_file(folder)):
        with open(cut_file(folder), encoding='utf-8', newline='') as f:
            for x in csv.DictReader(f):
                print('%s  THE %s HEATER SWITCHED ITSELF OFF (%s run): heater %s C, chamber %s C, power %s %%.\n'
                      '  The limit of this dryer is below that heater temperature.' % (x['time'], x['chamber'].upper(), x['run'], x['heater C before'], x['chamber C'], x['power %']))
    for n in sorted(os.listdir(folder)):
        if not (n.startswith('HEATER LIMIT MAP ') and n.endswith('.csv')): continue
        with open(os.path.join(folder, n), encoding='utf-8', newline='') as f:
            for x in csv.DictReader(f): runs.setdefault((x['chamber'], x['run'], n[17:27]), []).append(tuple(float(x[k]) for k in ('s', 'chamber C', 'heater C', 'power %', 'heater C/min')))
    if not runs: print('No map runs yet.'); return
    for (side, kind, day), rows in runs.items():
        edge, full = table(rows); print('\n%s, %s run, %s' % (side.upper(), kind, day))
        if full: print('  full power was fine up to a %g C chamber: the hottest heater was %.1f C' % (full[-1][0], max(h for _, h in full)))
        for k, p, h, s in edge: print('  %5.1f C chamber: %3.0f %% held the heater at %.1f C (%d s)' % (k, p, h, s))
        if kind != 'steps' and not edge: print('  the heater never got to its limit, so there is no lower limit to show')

def one(folder, side, kind, tail=None, sleep=time.sleep):
    r = Ride(side, kind); row = None; tail = tail or Tail(folder, side); last = time.time(); said = ''; why = ''
    say('%s chamber, %s run' % (side, kind))
    try:
        while not r.done:
            sleep(1)
            for row in tail.rows():
                last = time.time()
                if r.phase == 'check' and row['other']: raise Stopped('the other chamber is running')
                cmds = r.step(row)
                if r.started is not None and not ACTIVE: ACTIVE.append((folder, side))
                if cmds and not send(folder, cmds):
                    raise Stopped('the J26 log window refused a command (type /allow heat there)' if refused(folder) else 'the J26 log window does not take commands')
                if r.words != said: said = r.words; say('%s (chamber %.1f C, heater %.1f C)' % (said, row['air'], row['heater']))
                if r.done: break
            if time.time() - last > 15: raise Stopped('no new lines in the J26 log for 15 s')
    except (KeyboardInterrupt, Exception) as e:             # whatever went wrong: the heat goes off
        why = str(e) or ('closed by you' if isinstance(e, KeyboardInterrupt) else repr(e))
        say('STOPPED: %s' % why)
        if r.started is None: say('This tool had not started the chamber, so it sent no stop.')
        elif isinstance(e, Stopped) and row and not row['target'] and time.time() - last < 5 and row['t'] - r.started > 15:
            say('The chamber is off already. Its message stays on the screen: read it there.')       # /stop would clear it
        else: say(off_words(stop(folder, side, tail, sleep)))
    else:
        if not stop(folder, side, tail, sleep, sent=True): why = 'the last stop was not confirmed'; say(off_words(False))
    if r.started is None or not CLOSING.is_set(): ACTIVE.clear()
    if r.rows: save(folder, r)
    if r.cutout: save_cutout(folder, r)
    return why

def main(argv):
    here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
    import fauxpi_bridge as fb
    catch_close()                                         # closing this window stops the chamber too
    folder = fb.default_logs() if not os.environ.get('FAUXPI_LOGS') else os.environ['FAUXPI_LOGS']
    a = [x.lower() for x in argv] or ['both']
    if a[0] == 'result': result(folder); return 0
    if a[0] not in ('left', 'right', 'both') or (len(a) > 1 and a[1] not in ('cold', 'warm', 'steps')): print(__doc__); return 2
    if not ask_allowed(folder): return 1
    for side in (('left', 'right') if a[0] == 'both' else (a[0],)):
        for kind in ((a[1],) if len(a) > 1 else ('cold', 'warm', 'steps')):
            if one(folder, side, kind): print('Nothing more is sent. Look at the dryer\'s screen.'); return 1
    result(folder); return 0

if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
