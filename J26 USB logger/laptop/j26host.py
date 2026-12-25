# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""The parts of the J26 tools that work differently on macOS and Linux than on Windows (DEVELOPMENT).
Used by fauxpi_bridge.py, j26map.py, j26selfupdate.py and tools/j26flash.py; they never load it on Windows.

Standard library only. The start commands are in fauxpi.sh:  bash fauxpi.sh log | update | undo | map | graphs | ports
"""
import errno, os, shutil, signal, subprocess, sys

MAC = sys.platform == 'darwin'
SETUP = 'bash fauxpi.sh setup'
_awake = None

# ----- sleep -----
def keep_awake(on=True):
    """Keeps the computer from going to sleep by itself while this program runs. True if that worked.
    The helper ends together with this program, even if it is killed. It can't stop the sleep of a closed lid."""
    global _awake
    running = _awake is not None and _awake.poll() is None
    if on and running: return True
    if not on:
        if running:
            _awake.terminate()
            try: _awake.wait(5)
            except subprocess.TimeoutExpired: pass
        _awake = None; return True
    cmd = (['caffeinate', '-i', '-s', '-w', str(os.getpid())] if MAC else
           ['systemd-inhibit', '--what=idle:sleep', '--who=Faux Pi', '--why=The J26 cable is in use', '--mode=block', 'cat'])
    try:      # Linux: cat ends when this program does, because its input closes then, and the lock goes with it
        _awake = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError: return False
    try: _awake.wait(0.5)
    except subprocess.TimeoutExpired: return True      # still running: it holds the lock
    _awake = None; return False

def awake_words(ok):
    return ('Keep the lid of a laptop open: closing it usually puts the computer to sleep, and the log stops.' if ok else
            "Couldn't switch off automatic sleep. Do that in the computer's settings for a long run, and keep a laptop's lid open.")

# ----- closing the terminal window -----
def _no_screen():
    null = os.open(os.devnull, os.O_WRONLY); os.dup2(null, 1); os.dup2(null, 2); os.close(null)

class _Screen:
    """stdout that stays quiet when the window is gone. The window goes away a moment before the signal comes, and a
    line printed in that moment used to end the program with an error, before it wrote the totals and the graphs."""
    def __init__(self, out): self._out = out
    def write(self, text):
        try: return self._out.write(text)
        except OSError: _no_screen(); return len(text)
    def flush(self):
        try: self._out.flush()
        except OSError: _no_screen()
    def __getattr__(self, name): return getattr(self._out, name)

def close_is_ctrl_c():
    """Closing the terminal window, or a shutdown, stops the program the way Ctrl+C does, so it can finish its files."""
    if not isinstance(sys.stdout, _Screen): sys.stdout = _Screen(sys.stdout)
    def stop(sig, frame):
        for s in (signal.SIGHUP, signal.SIGTERM): signal.signal(s, signal.SIG_IGN)
        if sig == signal.SIGHUP:                       # the window is gone: printing would fail from here on
            _no_screen()
        raise KeyboardInterrupt
    for s in (signal.SIGHUP, signal.SIGTERM):
        if signal.getsignal(s) != signal.SIG_IGN: signal.signal(s, stop)      # (nohup wants to be left alone)

# ----- browser -----
def open_page(target):
    """A file or an address in the default browser. Kept apart from this program: its messages stay out of the log
    window, and Ctrl+C here doesn't close it. Nothing happens on a computer without a desktop."""
    if MAC: cmd = ['open', target]
    elif (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')) and shutil.which('xdg-open'): cmd = ['xdg-open', target]
    else: return False
    try: subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError: return False
    return True

# ----- the USB adapter -----
BY_ID = '/dev/serial/by-id'

def steady_name(dev):
    """Linux: the adapter's own name instead of ttyUSB0, because it can come back as ttyUSB1. Else dev as it is."""
    try:
        for n in sorted(os.listdir(BY_ID)):
            if os.path.realpath(os.path.join(BY_ID, n)) == os.path.realpath(dev): return os.path.join(BY_ID, n)
    except OSError: pass
    return dev

def why(e):
    """Why a port didn't open: 'in use', 'not allowed', 'gone' or ''."""
    return {errno.EAGAIN: 'in use', errno.EBUSY: 'in use', errno.EACCES: 'not allowed', errno.EPERM: 'not allowed',
            errno.ENOENT: 'gone', errno.ENODEV: 'gone', errno.ENXIO: 'gone'}.get(getattr(e, 'errno', None), '')

def not_allowed(port):
    """What to do when this user may not open the adapter (Linux)."""
    group = ''
    try:
        import grp
        group = grp.getgrgid(os.stat(port).st_gid).gr_name
    except (ImportError, KeyError, OSError): pass
    text = ("Your user isn't allowed to use the USB adapter yet. Run  %s  and answer Y at the USB permission question, "
            "then unplug the adapter and plug it in again." % SETUP)
    if group and group != 'root': text += ' Over SSH that is not enough: run  sudo usermod -aG %s $USER  and sign in again.' % group
    return text

def no_port():
    """Lines for when no USB serial port was found."""
    out = ['No USB serial port found. Plug the USB-TTL adapter into this computer and try again in a few seconds.']
    if MAC: out.append('macOS 11 and later has drivers for the usual FTDI, CP210x, CH340 and PL2303 adapters. An older macOS needs the '
                       "driver from the adapter's maker.")
    else: out.append('Some Linux versions (Ubuntu 22.04 for example) hand CH340 and CP210x adapters to a braille display service. If '
                     'yours disappears right after you plug it in, and you use no braille display:  sudo apt remove brltty')
    return out
