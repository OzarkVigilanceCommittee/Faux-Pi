# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Runs the two J26 update files for real, against a simulated dryer. No COM port, no ST-Link, no dryer.
  python test_j26_bat.py EMULATOR_PYTHON      (a Python with unicorn in it; needs DFK_FACTORY)
Use it on a COPY of the kit in a temporary folder: it makes its own backups folder and refuses if there is
one already. Run the kit's Setup in that copy first. On macOS and Linux it runs fauxpi.sh update and undo instead."""
import json, os, re, shutil, socket, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__)); KIT = os.path.dirname(os.path.dirname(HERE)); WIN = os.name == 'nt'
BASH = '/bin/bash' if sys.platform == 'darwin' else 'bash'      # a Mac's own bash 3.2, what people have
sys.path.insert(0, os.path.join(KIT, 'tools'))
EMU = sys.argv[1]; TMP = tempfile.mkdtemp(prefix='j26bat-'); MEM = os.path.join(TMP, 'dryer.bin'); UID = bytes(range(0x30, 0x3C))
BACKUPS = os.path.join(KIT, 'backups'); BOARD = os.path.join(BACKUPS, 'B-' + UID.hex().upper())
STATE = os.path.join(os.path.dirname(KIT), 'FauxPi build tools', 'j26-auto-open', 'state.txt')
bad = []

def step(what, answers, port):
    """One .bat, as double-clicked, with its answers from a file (cmd reads a file line by line)."""
    env = dict(os.environ, FAUXPI_UNATTENDED='1', FAUXPI_MOCK_PYOCD=os.path.join(HERE, 'mock_pyocd.py'), FAUXPI_MOCK_SCENARIO='ok',
               FAUXPI_MOCK_MEM=MEM, FAUXPI_J26_PORT=port, FAUXPI_J26_SLOW='2')
    if WIN: cmd = ['cmd', '/d', '/c', os.path.join(KIT, what if ' ' in what else os.path.join('tools', 'steps', what + '.bat'))]
    else: cmd = [BASH, os.path.join(KIT, 'fauxpi.sh'), 'undo' if 'Undo' in what else 'update' if 'Update' in what else what]
    a = os.path.join(TMP, 'answers.txt'); open(a, 'wb').write(''.join(x + ('\r\n' if WIN else '\n') for x in answers).encode())
    p = subprocess.run(cmd, stdin=open(a, 'rb'), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=KIT, env=env, timeout=600)
    return p.returncode, re.sub(r'\x1b\[\d+m', '', p.stdout.decode('utf-8', 'replace'))

def check(name, res, rc, *words):
    miss = [w for w in words if w not in res[1]]; good = res[0] == rc and not miss
    print(('PASS  ' if good else 'FAIL  ') + name + ('' if good else f'   exit {res[0]}, expected {rc}; missing {miss}\n' + res[1][-5000:]), flush=True)
    if not good: bad.append(name)

class Simulated:
    def __init__(self, uid=UID, cut=None):
        s = socket.socket(); s.bind(('127.0.0.1', 0)); self.n = s.getsockname()[1]; s.close()
        for x in ('.stop', '.log'):
            if os.path.exists(MEM + x): os.remove(MEM + x)
        self.p = subprocess.Popen([EMU, os.path.join(HERE, 'j26_pretend_dryer.py'), MEM, str(self.n), uid.hex()] + ([str(cut)] if cut else []), stdout=subprocess.PIPE, text=True)
        assert self.p.stdout.readline().strip() == 'ready'; self.port = f'socket://127.0.0.1:{self.n}'
    def stop(self, name):
        open(MEM + '.stop', 'w').close(); self.p.wait(300); r = json.load(open(MEM + '.log'))
        check(name + ': heaters off, right pages only', (len(r['bad']), str(r)), 0); return open(MEM, 'rb').read()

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

UPD, UNDO = 'Update over the J26 cable.bat', 'Undo the last J26 update.bat'
if os.path.exists(BACKUPS) and os.listdir(BACKUPS): sys.exit('This kit has backups in it. Use a fresh copy.')
shutil.copyfile(os.environ['DFK_FACTORY'], MEM)
if not os.path.exists(STATE): os.makedirs(os.path.dirname(STATE), exist_ok=True); open(STATE, 'w').write('on\n')
elif 'j26bat' not in KIT.lower(): sys.exit('There is a real auto-open folder next to this kit. Use a copy in a folder named j26bat...')
check('step 3 on the factory firmware', step('backup', ['bat test', '', ''], 'none'), 0, 'BACKUP DONE')
check('step 4 at 100 C over the ST-Link', step('flash', ['3', '1', '3', ''], 'none'), 0, 'SUCCESS')
first = open(MEM, 'rb').read(); L95 = ['2']

check('update, no such port', step(UPD, L95 + ['UPDATE'], 'COM99' if WIN else '/dev/none'), 1, "Can't open")
d = Simulated()
check('update, answered no', step(UPD, L95 + ['no'], d.port), 1, 'ABOUT TO UPDATE', 'Canceled')
check('update to 95 C', step(UPD, L95 + ['UPDATE'], d.port), 0, 'Both chambers are off', 'Verified', 'The dryer is running')
check('auto-open helper switched back on', (open(STATE).read().strip() != 'on', ''), 0)
check('the same update again', step(UPD, L95 + ['update'], d.port), 0, 'already on the dryer')
now = d.stop('update'); check('95 C is on it, the rest unchanged', (now[0x10AC] != 95 or now[0x1F000:] != first[0x1F000:] or now[:0x800] != first[:0x800], ''), 0)
d = Simulated(cut=20000); check('undo, cable pulled part way', step(UNDO, ['UPDATE'], d.port), 1, 'cable')
time.sleep(1); r = step(UNDO, ['UPDATE'], d.port); check('undo again', r, 0, 'may still be hot', 'Verified', 'The dryer is running')
check('undo again: no needless unplugging', ('Unplug' in r[1], r[1]), 0)
now = d.stop('undo'); check('100 C is back, all of the program', (now[0x800:0xE800] != first[0x800:0xE800] or now[0x1F000:] != first[0x1F000:], ''), 0)
d = Simulated(uid=bytes(range(1, 13))); check('update, a different dryer', step(UPD, L95 + ['UPDATE'], d.port), 1, 'different dryer', 'gone back')
check('nothing changed on it', (d.stop('different dryer')[0x800:0xE800] != first[0x800:0xE800], ''), 0)
log = open(os.path.join(BOARD, 'flash_log.txt'), errors='replace').read()
check('flash_log.txt', (0, log), 0, 'C | board', 'RESULT OK, verified', 'nothing to do, already on the dryer', 'C | NOT DONE', '| NOT DONE')
check('flash_log.txt: one line per try', (abs(log.count('J26 update |') - 5) + abs(log.count('J26 undo |') - 2), log), 0)
cal = os.path.join(KIT, 'tools', 'per_chamber_calibration.txt'); kits = open(cal, 'rb').read()
own = re.sub(rb'(left_offset +=) [\d.]+', rb'\1 61.00000', kits); assert own != kits; open(cal, 'wb').write(own)
check('step 4 with your own starting values', step('flash', ['3', '1', '3', ''], 'none'), 0, 'SUCCESS')
open(cal, 'wb').write(kits); mine = open(MEM, 'rb').read(); d = Simulated()
check("update that would replace your own starting values with the kit's", step(UPD, L95 + ['UPDATE'], d.port), 1, 'OTHER STARTING VALUES', '61.00000', 'gone back')
now = d.stop('own starting values'); check('your values and the program are untouched', (now[0x800:0xE800] != mine[0x800:0xE800] or now[0x1F000:] != mine[0x1F000:], ''), 0)
check('step 3 afterward', step('backup', ['', '', ''], 'none'), 0, 'J26 updater on the dryer')
shutil.rmtree(TMP, ignore_errors=True)
print('ALL PASS' if not bad else f'{len(bad)} FAILED: ' + '; '.join(bad)); sys.exit(bool(bad))
