# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""The hands-off loop, with nobody at the laptop: the J26 log is open, commands come through
send-to-dryer.txt, the log hands the cable over for the update and goes on by itself. Pretend dryer only.
  python test_j26_loop.py EMULATOR_PYTHON      (needs DFK_FACTORY; use a COPY of the kit, after Setup)
Windows: starts "Start the J26 log.bat" and the real update steps. Linux: the logger itself,
and a stand-in that builds the image and calls the same j26flash.py."""
import json, os, re, shutil, struct, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__)); KIT = os.path.dirname(os.path.dirname(HERE)); WIN = os.name == 'nt'
if len(sys.argv) == 3 and sys.argv[1] in ('update', 'undo'):                       # the stand-in (Linux)
    B = os.path.dirname(os.environ['J26LOOP_IMAGES']); img = os.path.join(os.environ['J26LOOP_IMAGES'], sys.argv[2] + '.bin')
    j = [sys.executable, os.path.join(KIT, 'tools', 'j26flash.py')] + (['undo'] if sys.argv[1] == 'undo' else ['write', img])
    r = subprocess.run(j + ['--board', os.environ['J26LOOP_BOARD'], '--backups', os.environ['J26LOOP_BACKUPS']]).returncode; sys.exit(0 if r in (0, 4) else 1)
EMU = sys.argv[1]; TMP = tempfile.mkdtemp(prefix='j26loop-'); MEM = os.path.join(TMP, 'dryer.bin'); OUT = os.path.join(TMP, 'logs'); os.mkdir(OUT)
UID = bytes(range(0x30, 0x3C)); BOARD = 'B-' + UID.hex().upper(); BK = os.path.join(KIT, 'backups', BOARD); bad = []
if os.path.isdir(os.path.join(KIT, 'backups')) and os.listdir(os.path.join(KIT, 'backups')): sys.exit('This kit has backups in it. Use a fresh copy.')
LAP = os.path.join(KIT, 'J26 USB logger', 'laptop')
env = dict(os.environ, FAUXPI_BRIDGE_SETTINGS=os.path.join(TMP, 'settings.ini'), FAUXPI_NO_BROWSER='1', FAUXPI_J26_SLOW='2', PYTHONUNBUFFERED='1',
           FAUXPI_MOCK_PYOCD=os.path.join(HERE, 'mock_pyocd.py'), FAUXPI_MOCK_SCENARIO='ok', FAUXPI_MOCK_MEM=MEM)

def check(name, good, detail=''):
    print(('PASS  ' if good else 'FAIL  ') + name + ('' if good else '\n' + str(detail)[-4000:]), flush=True)
    if not good: bad.append(name)
def log(): return ''.join(open(os.path.join(OUT, f), encoding='utf-8').read() for f in sorted(os.listdir(OUT)) if f.startswith('J26 LOG'))
def wait(words, seconds, start=0):
    end = time.time() + seconds
    while time.time() < end:
        t = log()[start:]
        if all(re.search(w, t) for w in ([words] if isinstance(words, str) else words)): return t
        time.sleep(0.5)
    return ''
def send(line):
    n = len(log()); p = os.path.join(OUT, 'send-to-dryer.txt'); open(p + '.tmp', 'w').write(line + '\n'); os.replace(p + '.tmp', p); return n
def result(line, seconds=420):
    n = send(line); t = wait(r'J26 UPDATE RESULT: [^\n]*', seconds, n); m = re.search(r'J26 UPDATE RESULT: ([^\n]*)', t); return (m.group(1) if m else 'NO RESULT\n' + log()[n:]), n

def block_com(kit):
    """No real port, whatever happens: every pyserial in this copy of the kit refuses to open a COM port."""
    n = 0
    for dp, _, fn in os.walk(kit):
        if 'serialwin32.py' in fn:
            p = os.path.join(dp, 'serialwin32.py'); s = open(p, encoding='utf-8').read(); a = '    def open(self):\n'
            if 'COM ports are blocked' not in s: assert s.count(a) == 1, p; s = s.replace(a, a + "        raise SerialException('COM ports are blocked in this test copy')\n"); open(p, 'w', encoding='utf-8').write(s)
            n += 1
    assert n, 'no pyserial found in the kit'
if WIN: block_com(KIT)

# ---- the dryer as step 4 leaves it (100 C build with the updater)
shutil.copyfile(os.environ['DFK_FACTORY'], MEM)
def kit_step(what, answers):
    a = os.path.join(TMP, 'a.txt'); open(a, 'wb').write(''.join(x + ('\r\n' if WIN else '\n') for x in answers).encode())
    cmd = ['cmd', '/d', '/c', os.path.join(KIT, 'tools', 'steps', what + '.bat')] if WIN else ['bash', os.path.join(KIT, 'fauxpi.sh'), what]
    return subprocess.run(cmd, stdin=open(a, 'rb'), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=KIT, env=dict(env, FAUXPI_UNATTENDED='1'), timeout=300).returncode
check('steps 3 and 4 with a pretend ST-Link', kit_step('backup', ['loop test', '', '']) == 0 and kit_step('flash', ['3', '1', '3', '']) == 0)
first = open(MEM, 'rb').read()
if not WIN:
    I = os.path.join(TMP, 'img'); os.mkdir(I); shutil.copyfile(MEM, os.path.join(I, '100.bin')); py = os.path.join(KIT, '.venv-linux', 'bin', 'python')
    for c in ('90', '95'):
        f = os.path.join(I, c + '.bin'); shutil.copyfile(os.path.join(BK, 'MY_MOD_90C_ONSCREEN.bin'), f)
        subprocess.run([py, '-c', "import sys; sys.path.insert(0, sys.argv[2]); import j26updater as u; b = u.without(open(sys.argv[1], 'rb').read()); open(sys.argv[1], 'wb').write(b)", f, os.path.join(KIT, 'tools')], check=True)
        if c != '90': subprocess.run([py, os.path.join(KIT, 'tools', 'setmax.py'), f, c], check=True, stdout=subprocess.DEVNULL)
        subprocess.run([py, os.path.join(KIT, 'tools', 'j26updater.py'), f, 'V ' + c + ' C'], check=True, stdout=subprocess.DEVNULL)
    env.update(FAUXPI_J26_TEST_STEP=os.path.abspath(__file__), J26LOOP_IMAGES=I, J26LOOP_BOARD=BOARD, J26LOOP_BACKUPS=BK)

import socket
s = socket.socket(); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close()
hang = os.path.join(TMP, 'hang')
dry = subprocess.Popen([EMU, os.path.join(HERE, 'j26_pretend_dryer.py'), MEM, str(port), UID.hex(), '--hang', hang], stdout=subprocess.PIPE, text=True); assert dry.stdout.readline().strip() == 'ready'
args = ['--port', f'socket://127.0.0.1:{port}', '--out', OUT, '--no-phone', '--no-panel']
cmd = ['cmd', '/d', '/c', os.path.join(KIT, 'J26 USB logger', 'Start the J26 log.bat')] + args if WIN else [sys.executable, '-I', os.path.join(LAP, 'fauxpi_bridge.py'), 'usb-log'] + args
win = open(os.path.join(TMP, 'window.txt'), 'wb'); lg = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=win, stderr=subprocess.STDOUT, env=env)
try:
    check('the log is running', wait(r'\$FP1,', 60), log())
    r, n = result('/update 100', 20); check('without "confirm": not started', 'that needs' in r, r)
    r, n = result('/update 97 confirm', 20); check('not a heat level of this kit: not started', 'NOT STARTED' in r and '97' in r, r)
    send('/start right 60 30'); check('chamber started', wait(r'ANSWER start right 60 C 30 min: OK', 30), log()[-1500:]); time.sleep(3)
    r, n = result('/update 95 confirm', 20); check('chamber running: not started', 'NOT STARTED, the right chamber is running' in r, r)
    send('/stop right'); check('chamber stopped', wait(r'ANSWER stop right: OK', 30), log()[-1500:]); time.sleep(3)
    r, n = result('/update 95 confirm'); check('update to 95 C', r.startswith('OK. The dryer is running') and '95 C' in r, r)
    t = wait(r'RESULT.*(\n.*)*\$FP1,', 40, n); check('the log goes on by itself, same window', bool(t) and lg.poll() is None, log()[-1500:])
    check('the steps are in the log', all('[UPDATE] ' in x and w in t for x, w in ((t, 'Both chambers are off'), (t, 'Saved backup_'), (t, 'Verified: every byte'))), t)
    r, n = result('/update 95 confirm'); check('the same build again', 'NOTHING TO DO' in r, r); wait(r'RESULT.*(\n.*)*\$FP1,', 40, n)
    open(hang, 'w').write(str(90)); r, n = result('/update 90 confirm', 700); os.remove(hang)
    check('a build that hangs: the old one is back by itself', 'THE OLD BUILD IS BACK' in r, r + log()[n:]); check('and the log goes on', wait(r'RESULT.*(\n.*)*\$FP1,', 40, n), log()[-1500:])
    # a new kit was copied over this one: the logger starts itself again, with the new files
    with open(os.path.join(LAP, 'j26phone.py'), 'a') as f: f.write('\n# test: a newer logger\n')
    n = send('/undoupdate confirm\n/start left 60 30'); t = wait(r'J26 UPDATE RESULT: OK', 420, n); check('undo: back to the first build, not to the one that hung', '100 C' in t and 'Skipping' in t, t or log()[n:])
    if WIN: check('new logger files: started again by itself', wait([r'starting it again(.*\n)*.*USB log: listening', r'starting it again(.*\n)*.*\$FP1,'], 60, n) and lg.poll() is None, log()[-1500:])
    else: check('new logger files: leaves with code 75', lg.wait(30) == 75, lg.returncode)
    check('a start given right after the undo was not sent', '"start left 60 C 30 min" not sent: an update is about to start' in log()[n:] and 'ANSWER start left' not in log()[n:], log()[n:])
finally:
    lg.stdin.close()
    if WIN: subprocess.run(['taskkill', '/T', '/F', '/PID', str(lg.pid)], capture_output=True)
    elif lg.poll() is None: lg.kill()
open(MEM + '.stop', 'w').close(); dry.wait(300); r = json.load(open(MEM + '.log')); now = open(MEM, 'rb').read()
check('heaters off during every update, right pages only', not r['bad'], r['bad']); check('the dryer has its first build again, points the same', now[0x800:0xE800] == first[0x800:0xE800] and now[0x1F000:0x1F800] == first[0x1F000:0x1F800])
win.close(); w = open(os.path.join(TMP, 'window.txt'), 'rb').read().decode('utf-8', 'replace'); check('no program error in the window', 'Traceback' not in w, w[-3000:])
if bad: print('files kept in', TMP)
else: shutil.rmtree(TMP, ignore_errors=True)
print('ALL PASS' if not bad else f'{len(bad)} FAILED: ' + '; '.join(bad)); sys.exit(bool(bad))
