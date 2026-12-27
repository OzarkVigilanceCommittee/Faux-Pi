# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Updates the dryer from the J26 log window: /update 100 confirm  and  /undoupdate confirm.

The log window has the cable, so it does the handover itself: it checks that both chambers are off, lets go of the
cable, runs the kit's own "Update over the J26 cable" step (macOS and Linux: bash fauxpi.sh update; all of its checks stay, only the typed answers are
filled in), and goes on logging. Every line of the update goes into the J26 LOG as [UPDATE], and the end is always
one line "[LOGGER] J26 UPDATE RESULT: ...". Typed in the window, or sent through send-to-dryer.txt after /allow all; the phone page
and the remote panel can't start one. If the new build doesn't run steadily, the old one is put back by itself.
"""
import hashlib, os, re, signal, subprocess, sys, tempfile, threading, time, queue

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(os.path.dirname(HERE))
WIN = os.name == 'nt'
LIMIT = 20 * 60                 # s: the longest an update with an undo behind it can take, with room to spare
RESTART = 75                    # exit code: the start file runs the logger again (its own files are new)
USAGE = {'update': '/update 100 confirm (the heat level: 90, 95 or 100)', 'undoupdate': '/undoupdate confirm'}


def fingerprint():
    """What this logger is made of: changes when a new kit is copied over it."""
    h = hashlib.sha256()
    for n in sorted(os.listdir(HERE)):
        if n.endswith(('.py', '.html')):
            with open(os.path.join(HERE, n), 'rb') as f: h.update(n.encode() + f.read())
    return h.hexdigest()

def levels():
    """{heat level: menu number} for the tested levels of this kit."""
    src = open(os.path.join(KIT, 'tools', 'setmax.py'), encoding='utf-8').read()
    ns = {}
    exec(re.search(r'^LEVELS = \(.*?^\)', src, re.S | re.M).group(0), ns)
    return {c: i for i, (c, _, tested) in enumerate(ns['LEVELS'], 1) if tested}

def parse(text):
    """('update', level) / ('undo', None), or a string saying what's wrong. None: not one of these commands."""
    w = text[1:].lower().split()
    if not w or w[0] not in USAGE: return None
    if w[0] == 'undoupdate': return ('undo', None) if w[1:] == ['confirm'] else 'that needs: ' + USAGE[w[0]]
    if len(w) != 3 or w[2] != 'confirm' or not w[1].isdigit(): return 'that needs: ' + USAGE[w[0]]
    try: ok = levels()
    except (OSError, AttributeError, KeyError, ValueError, SyntaxError): return 'no kit found around this logger: ' + KIT
    return ('update', int(w[1])) if int(w[1]) in ok else 'heat level %s is not one of this kit\'s tested levels (%s)' % (w[1], ', '.join(map(str, ok)))

def blocked(log):
    """Why an update can't start now, or None. The update itself checks again, over the cable."""
    if log.ser is None: return 'the USB adapter is not connected'
    if log.fp1 and log.clock() - log.fp1_at < 5:
        on = [n for n, i in (('left', 4), ('right', 11)) if log.fp1[i] or log.fp1[i + 1]]
        if on: return 'the %s chamber is running. Stop it first' % ' and '.join(on)
    if not os.path.exists(os.path.join(KIT, 'tools', 'steps', 'j26update.bat') if WIN else os.path.join(KIT, 'fauxpi.sh')):
        return 'this kit has no J26 update step: ' + KIT
    return None

def command(job, level, port, tmp):
    """(command, environment, answers file) of the kit's own step."""
    env = dict(os.environ, FAUXPI_UNATTENDED='1', FAUXPI_J26_PORT=port, FAUXPI_J26_UNATTENDED='1')
    env.pop('FAUXPI_PLAIN_PERCHAMBER', None)
    a = os.path.join(tmp, 'answers.txt')
    end = b'\r\n' if WIN else b'\n'
    with open(a, 'wb') as f: f.write((b'%d' % levels()[level] if job == 'update' else b'') + end)
    if WIN: return ['cmd', '/d', '/c', os.path.join(KIT, 'tools', 'steps', 'j26update.bat' if job == 'update' else 'j26undo.bat')], env, a
    return ['/bin/bash' if os.path.exists('/bin/bash') else 'bash', os.path.join(KIT, 'fauxpi.sh'), job], env, a

def run(log):
    """Runs log.update_job. The cable must be free. Returns the logger's exit code: RESTART, or None to go on."""
    (job, level), log.update_job = log.update_job, None
    what = 'update to this kit\'s build, %d C' % level if job == 'update' else 'back to the build from before the last update'
    log.note('J26 UPDATE: %s. The log pauses until it is done.' % what)
    text = []; code = None; p = None
    try:
        with tempfile.TemporaryDirectory(prefix='j26update-') as tmp:
            cmd, env, answers = command(job, level, log.port, tmp)
            with open(answers, 'rb') as stdin:
                p = subprocess.Popen(cmd, stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=KIT, env=env,
                                     start_new_session=not WIN)          # macOS and Linux: kill() ends all of it
                q = queue.Queue()
                def reader():
                    for raw in p.stdout: q.put(raw)
                    q.put(None)
                threading.Thread(target=reader, daemon=True).start()
                end = time.monotonic() + LIMIT
                while True:
                    try: raw = q.get(timeout=1)
                    except queue.Empty:
                        if time.monotonic() > end: raise TimeoutError
                        continue
                    if raw is None: break
                    t = re.sub(r'\x1b\[[\d;]*m', '', raw.decode('utf-8', 'replace')).replace('\r', '').rstrip()
                    if t.strip(' =*-'): text.append(t); log.note_update(t)
                code = p.wait(30)
    except (TimeoutError, subprocess.TimeoutExpired):
        code = 'it took more than %d minutes and was stopped' % (LIMIT // 60)
    except (OSError, ValueError, KeyError) as e:
        code = 'it could not run (%s)' % e
    finally:
        if p is not None and p.poll() is None: kill(p)
    done = [t for t in text if '[OK] The dryer is running' in t]
    if code == 0 and done: result = 'OK. ' + done[-1].split('[OK] ')[1]
    elif code == 0: result = 'NOTHING TO DO. That build was already on the dryer.'
    else:
        why = [t.strip() for t in text if '[X]' in t or '[!]' in t or '[STOP]' in t]
        back = [t for t in text if 'The old build is back' in t]
        result = ('NOT DONE, THE OLD BUILD IS BACK. ' if back else 'NOT DONE. ') + (why[0] if why else code if isinstance(code, str) else 'exit code %s' % code)
    log.note('J26 UPDATE RESULT: ' + result)
    if os.name == 'nt': os.system('title Faux Pi - J26 log')
    return RESTART if fingerprint() != log.made_of else None

def kill(p):
    """Stopping it part way is safe: the dryer goes on by itself (see tools/j26flash.py)."""
    if os.name == 'nt': subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        try: os.killpg(p.pid, signal.SIGKILL)
        except OSError: pass
    try: p.wait(15)
    except subprocess.TimeoutExpired: pass
