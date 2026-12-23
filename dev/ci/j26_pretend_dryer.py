# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""The emulated dryer (dev/updchip.py) on a local network socket, for test_j26_bat.py. Needs unicorn.
  j26_pretend_dryer.py IMAGE.bin PORT UIDHEX [cut after N bytes received | --hang FILE]
--hang: while FILE exists, a program with the heat level written in it gets stuck when it starts.
Only listens on this computer (127.0.0.1). Writes IMAGE.bin back with what's in its flash when the file
IMAGE.bin.stop appears, and IMAGE.bin.log with its restarts and any broken rule (heater on, wrong page)."""
import json, os, socket, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..'))
from updchip import Chip

def main(path, port, uid, cut=None, hang=None):
    if cut == '--hang': cut = None
    c = Chip(open(path, 'rb').read(), uid=bytes.fromhex(uid)); left = int(cut) if cut else None
    def plant(app): c.hung = bool(hang) and os.path.exists(hang) and c.flash[0x10AC] == int(open(hang).read())
    c.plant = plant
    srv = socket.create_server(('127.0.0.1', int(port))); srv.setblocking(False); s = None; back = bytearray()
    t0 = time.monotonic()
    print('ready', flush=True)
    while not os.path.exists(path + '.stop'):
        if s is None:
            try: s, _ = srv.accept(); s.setblocking(False)
            except BlockingIOError: pass
        if s:
            try:
                d = s.recv(4096)
                if not d: raise ConnectionError
                c.feed(d)
                if left is not None:
                    left -= len(d)
                    if left <= 0: left = None; raise ConnectionError      # the cable is pulled
            except BlockingIOError: pass
            except ConnectionError: s.close(); s = None; back.clear()
        c.run(5000); back += c.out; c.out.clear()
        if s and back:
            try: del back[:s.send(back)]
            except BlockingIOError: pass
            except ConnectionError: s.close(); s = None
        if not s: back.clear()
        ahead = c.us / 1e6 - (time.monotonic() - t0)
        if ahead > 0: time.sleep(ahead)
        else: t0 -= ahead
    while not c.app: c.run(5000)
    open(path, 'wb').write(c._app_flash())
    json.dump(dict(bad=[str(b) for b in c.bad], log=c.log, starts=c.starts), open(path + '.log', 'w'))

if __name__ == '__main__': main(*sys.argv[1:])
