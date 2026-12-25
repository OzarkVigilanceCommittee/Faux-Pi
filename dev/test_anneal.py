# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Emulation tests for the Faux Pi menu and Annealing Mode (dev, on-screen calibration build).

python test_anneal.py [test names]       Needs DFK_FACTORY (see README.txt).
Program times are shortened in RAM after the start, so a whole ramp-soak-cool run takes a few
emulated minutes; everything else runs as flashed.
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import mkimg, setmax, percal
import oscal_build as ob, anneal_build as an
from harness import Board
import plant
from plant import Plant

class GentleChamber(plant.Chamber):
    """Heater about 2.5x slower than plant.py's (as in test_concurrent.py), closer to the real dryer:
    plant.py's fast heater trips the factory's 140 C heater cutoff (E1) on any quick warm-up."""
    def step(self, dt):
        Kh, Bh, Ka, La, tau = 12.0, 0.25, 0.0215, 0.010, 8.0
        self.heater += dt * (Kh * self.duty - Bh * (self.heater - self.air))
        self.air += dt * (Ka * (self.heater - self.air) - La * (self.air - self.amb))
        self.sens += dt * (self.air - self.sens) / tau
        self.max_air = max(self.max_air, self.air)
from tools_t import INV, ch, cs

def image(maxc=100):
    img = bytearray(mkimg.oscal(mkimg.base_from_percal(percal.read_values())))
    if maxc != 90: setmax.apply(img, maxc)
    return bytes(img)

GL_INV = {v: k for k, v in an.GL.items()}
def name(lcd): return ''.join(GL_INV.get(b & 0xFE, INV.get(b & 0xFE, '?')) for b in lcd[14:20])
def setting(lcd):
    s = ch(lcd[0]) + ch(lcd[1])
    return int(('1' if lcd[0] & 1 else '') + s) if s.strip().isdigit() else s
def time_digits(lcd):
    f = lcd[2:9]; out = ''
    for i in range(6):
        g = ((f[i] >> 4) | ((f[i + 1] & 0x0F) << 4)) & 0xFE
        out += INV.get(g, '?') if g else ' '
    return out[0:2] + ':' + out[2:4] + ':' + out[4:6]

def P(ch_): return an.AN + an.P0 + an.PSTRIDE * ch_
def ph(b, c=0): return b.d.u8(P(c) + an.P_PH)
def tgt(b, c=0): return b.d.u8(P(c) + an.P_TGT)
def running(b, c=0): return b.d.u8(an.TGT + c)
def field(b): return b.d.u8(an.AN + an.G_FIELD)
def item(b): return b.d.u8(ob.CS + ob.S_ITEM)

def hold(b, keys, ms):
    b.d.keys.held = set(keys); b.run(ms); b.d.keys.held = set()

def boot(maxc=100, plant=True):
    b = Board(image(maxc), 25, 25, 30, 40)
    if plant:
        b.plant = Plant(b); b.plant.L = GentleChamber(); b.plant.R = GentleChamber()
    b.run(6000); return b

def menu(b):
    hold(b, ('up', 'down'), 2000); b.run(300)
    assert cs(b.d)['state'] == ob.ST_ARMED, cs(b.d)

def frames(b, ms=2000, step=100, f=name):
    seen = set()
    for _ in range(ms // step):
        b.run(step); seen.add(f(b.lcd))
    return seen

def open_setup(b):
    menu(b)
    b.press('up', hold=100, gap=300)
    assert item(b) == 1, item(b)
    b.press('set', hold=100, gap=300); b.press('set', hold=100, gap=300)
    assert field(b) == 1, field(b)

def shorten(b, c=0, ramp_ticks=5, cool_ticks=5, hold_s=60):
    d = b.d; p = P(c)
    d.mu.mem_write(p + an.P_RAMPI, struct.pack('<H', ramp_ticks))
    d.mu.mem_write(p + an.P_STEP, struct.pack('<H', ramp_ticks))
    d.mu.mem_write(p + an.P_COOLI, struct.pack('<H', cool_ticks))
    d.mu.mem_write(p + an.P_HOLD, struct.pack('<I', hold_s))
    d.mu.mem_write(p + an.P_SOAKS, struct.pack('<I', hold_s))

# ---------------------------------------------------------------- tests
def t_menu_scroll():
    b = boot(plant=False)
    menu(b)
    assert item(b) == 0
    assert 'CAL   ' in frames(b), frames(b)
    b.press('up', hold=100, gap=300); assert item(b) == 1, item(b)
    assert 'AnnEAL' in frames(b, f=name), frames(b)
    b.press('down', hold=100, gap=300); assert item(b) == 0, item(b)
    b.press('down', hold=100, gap=300); assert item(b) == 1
    b.press('chamber', hold=100, gap=300)
    assert cs(b.d)['state'] == ob.ST_IDLE and item(b) == 0
    menu(b); b.run(5500)
    assert cs(b.d)['state'] == ob.ST_IDLE, "menu did not time out"
    return "UP+DOWN 2 s opens the menu on CAL; UP/DOWN scroll CAL <-> AnnEAL; chamber key and 5 s close it"

def t_menu_cal_unchanged():
    b = boot(plant=False)
    menu(b)
    b.press('set', hold=100, gap=300); b.press('set', hold=100, gap=300)
    assert cs(b.d)['state'] == ob.ST_CAL, cs(b.d)
    assert field(b) == 0
    return "CAL item: SET twice still enters calibration, as in the current docs"

def t_held_chord_does_not_scroll():
    b = boot(plant=False)
    hold(b, ('up', 'down'), 4000); b.run(300)
    assert cs(b.d)['state'] == ob.ST_ARMED and item(b) == 0, (cs(b.d), item(b))
    return "keeping UP+DOWN held after the menu opens doesn't scroll it"

def t_setup_screens():
    b = boot(plant=False)
    open_setup(b)
    b.run(400)
    assert name(b.lcd) == 'PLA   ' and setting(b.lcd) == 55, (name(b.lcd), setting(b.lcd))
    assert time_digits(b.lcd) == '06:00:00', time_digits(b.lcd)
    b.press('up', hold=100, gap=300)
    assert name(b.lcd) == 'Ht-PLA' and setting(b.lcd) == 90, (name(b.lcd), setting(b.lcd))
    for _ in range(7): b.press('up', hold=80, gap=200)
    assert name(b.lcd) == 'PEt-CF' and setting(b.lcd) == 100, (name(b.lcd), setting(b.lcd))
    b.press('up', hold=100, gap=300); assert name(b.lcd) == 'PLA   '
    b.press('down', hold=100, gap=300); assert name(b.lcd) == 'PEt-CF'
    b.press('set', hold=100, gap=300); assert field(b) == 2
    b.press('up', hold=100, gap=300)
    assert b.d.u8(an.AN + an.G_TEMP) == 100, "soak temperature went above the heat level"
    blink = frames(b, f=setting)
    assert 100 in blink and '  ' in blink, blink
    b.press('set', hold=100, gap=300); assert field(b) == 3
    b.press('down', hold=100, gap=300)
    assert b.d.u8(an.AN + an.G_HH) == 27
    assert '13:30:00' in frames(b, f=time_digits)
    b.press('chamber', hold=100, gap=300)
    assert field(b) == 0 and ph(b) == 0 and running(b) == 0
    return "setup: preset names, 100 C setting digits, wrap-around, temperature capped at the heat level, time field, chamber key cancels"

def t_heat_level_cap():
    b = boot(maxc=90, plant=False)
    open_setup(b)
    for _ in range(6): b.press('up', hold=80, gap=200)
    assert name(b.lcd) == 'PA-CF' + ' ' and setting(b.lcd) == 90, (name(b.lcd), setting(b.lcd))
    return "on an Original Recipe (90 C) dryer, 100 C presets soak at 90 C"

def t_setup_timeout():
    b = boot(plant=False)
    open_setup(b); b.run(16000)
    assert field(b) == 0 and running(b) == 0
    return "setup closes after 15 s with no key, nothing started"

def start_run(b, presses_up=0):
    open_setup(b)
    for _ in range(presses_up): b.press('up', hold=80, gap=200)
    b.press('set', hold=100, gap=300); b.press('set', hold=100, gap=300); b.press('set', hold=100, gap=300)
    assert ph(b) == an.PH_RAMP and running(b), (ph(b), running(b))

def t_full_run():
    b = boot(); d = b.d
    start_run(b, presses_up=0)                     # PLA, 55 C
    assert b.d.u8(P(0) + an.P_SOAKT) == 55
    shorten(b)
    t0 = tgt(b); seen = set(); tgts = []; names = set()
    for _ in range(4000):
        b.run(100)
        seen.add(ph(b)); tgts.append(tgt(b)); names.add(name(b.lcd))
        if ph(b) == an.PH_DONE: break
    assert ph(b) == an.PH_DONE, (ph(b), tgt(b), running(b))
    assert {an.PH_RAMP, an.PH_SOAK, an.PH_COOL} <= seen, seen
    assert max(tgts) == 55 and tgts[-1] == 40, (max(tgts), tgts[-1])
    assert running(b) == 0, "run did not end"
    assert {'HEAt  ', 'HoLd  ', 'CooL  '} <= names, names
    assert max(b.plant.L.max_air, 0) > 45, b.plant.L.max_air
    assert 'donE  ' in frames(b, f=name)
    b.press('up', hold=100, gap=300)
    assert ph(b) == 0
    return f"PLA: ramp {t0} -> 55 C, soak, cool to 40 C, run ends, donE until a key (air peaked {b.plant.L.max_air:.1f} C)"

def t_soak_waits_for_chamber():
    b = boot(); d = b.d
    start_run(b, presses_up=6)                     # PA-CF 100 C
    shorten(b, ramp_ticks=1)
    for _ in range(100): b.run(100)
    assert ph(b) == an.PH_SOAK and tgt(b) == 100, (ph(b), tgt(b))
    h0 = d.u32(P(0) + an.P_HOLD)
    b.plant.L.sens = b.plant.L.air = 60.0          # chamber far below target
    b.run(3000)
    assert d.u32(P(0) + an.P_HOLD) == h0, "soak clock ran while the chamber was cold"
    return "soak clock waits until the chamber is within 2 C of the target"

def t_presoak():
    b = boot()
    start_run(b, presses_up=8)                     # PEt-CF: 80 C pre-soak, then 100 C
    assert b.d.u8(P(0) + an.P_GOAL) == 80, b.d.u8(P(0) + an.P_GOAL)
    shorten(b, hold_s=20)
    goals = set()
    for _ in range(3000):
        b.run(100); goals.add((ph(b), b.d.u8(P(0) + an.P_GOAL)))
        if ph(b) == an.PH_COOL: break
    assert (an.PH_SOAK, 80) in goals and (an.PH_SOAK, 100) in goals, goals
    return "PET-CF holds at 80 C first, then ramps to 100 C"

def t_stop_by_chamber_key():
    b = boot()
    start_run(b)
    b.run(3000)
    hold(b, ('chamber',), 1500); b.run(500)
    assert running(b) == 0 and ph(b) == 0, (running(b), ph(b))
    return "chamber long-press stops an anneal; the program clears"

def t_set_shows_info_not_menu():
    b = boot()
    start_run(b)
    b.run(2000)
    b.press('set', hold=100, gap=300)
    assert b.d.u8(an.SCREEN) == 6, b.d.u8(an.SCREEN)
    assert name(b.lcd) == 'PLA   ' and setting(b.lcd) == 55 and time_digits(b.lcd) == '06:00:00', \
        (name(b.lcd), setting(b.lcd), time_digits(b.lcd))
    b.run(3500)
    assert name(b.lcd) == 'HEAt  ', name(b.lcd)
    return "SET during an anneal shows preset/soak/time for 3 s; the factory menu stays closed"

def t_other_chamber_normal():
    b = boot(); d = b.d
    start_run(b)                                   # left anneals (PLA 55 C)
    b.press('chamber', hold=100, gap=400)
    assert d.u8(ob.AO_SEL) != 0
    b.press('set', hold=100, gap=300)
    assert d.u8(an.SCREEN) == 0, "factory menu did not open on the right chamber"
    b.run(8000)
    hold(b, ('chamber',), 1500); b.run(500)
    assert running(b, 1), "right chamber didn't start"
    b.run(5000)
    assert ph(b, 0) == an.PH_RAMP and ph(b, 1) == 0 and running(b, 0)
    hold(b, ('chamber',), 1500); b.run(500)
    assert running(b, 1) == 0 and running(b, 0), (running(b, 1), running(b, 0))
    return "right chamber: factory menu, start and stop work while the left anneals"

def t_anneal_not_offered_while_running():
    b = boot()
    hold(b, ('chamber',), 1500); b.run(1000)       # normal drying run on the left
    assert running(b)
    menu(b); b.press('up', hold=100, gap=300)
    assert item(b) == 0, "AnnEAL offered on a running chamber"
    return "AnnEAL isn't offered while the selected chamber is already running"

def t_no_flash_writes():
    b = boot()
    n0 = len(b.d.flash_writes)          # the factory writes its default settings page on first boot of a blank page
    start_run(b, presses_up=0); shorten(b)
    for _ in range(3000):
        b.run(100)
        if ph(b) == an.PH_DONE: break
    assert ph(b) == an.PH_DONE
    assert len(b.d.flash_writes) == n0, b.d.flash_writes[n0:n0 + 3]
    return "a whole anneal, setup to done, writes nothing to flash"

def fan(b, c=0): return b.d.periph_write[0x40010C0C].__self__.octl >> c & 1

def t_fan_runs_on_after_done():
    b = boot(); start_run(b, presses_up=0); shorten(b, hold_s=5)
    for _ in range(3000):
        b.run(100)
        if ph(b) == an.PH_DONE: break
    assert ph(b) == an.PH_DONE and running(b) == 0
    t0 = b.d.ms; heat = 0
    while fan(b) and b.d.ms - t0 < 200000:
        b.run(500); heat = max(heat, b.d.regs.get(0x40012C38, 0))
    s = (b.d.ms - t0) / 1000
    assert 0.8 * an.FAN_RUNON <= s <= 1.1 * an.FAN_RUNON, s
    assert heat == 0 and ph(b) == an.PH_DONE, (heat, ph(b))
    return f"fan runs {s:.0f} s after donE with the heater off, then stops"

def t_restart_during_run_on_keeps_fan():
    out = []
    for c, key in ((0, 'left'), (1, 'right')):
        b = boot()
        if c: b.press('chamber', hold=100, gap=400)
        hold(b, ('chamber',), 1300); b.run(3000); assert running(b, c) and fan(b, c)
        hold(b, ('chamber',), 1300); b.run(1000); assert not running(b, c) and fan(b, c)
        hold(b, ('chamber',), 1300); assert running(b, c)
        for _ in range(100):
            b.run(100); assert fan(b, c), f"{key}: heater on, fan off {b.d.ms}"
        hold(b, ('chamber',), 1300); b.run(8000)
        assert not running(b, c) and not fan(b, c), "fan should stop about 5 s after a normal stop"
        out.append(key)
    b = boot(); start_run(b, presses_up=0); shorten(b, hold_s=5)      # start a run inside the long run-on
    for _ in range(3000):
        b.run(100)
        if ph(b) == an.PH_DONE: break
    b.run(3000); assert fan(b); b.press('up', hold=100, gap=300); hold(b, ('chamber',), 1300); assert running(b)
    n = b.d.u8(an.FANCNT); assert n == 0, n
    return "stop and start again within 5 s (" + ", ".join(out) + ") or during the anneal run-on: the fan stays on"

TESTS = [t_fan_runs_on_after_done, t_restart_during_run_on_keeps_fan, t_menu_scroll, t_menu_cal_unchanged, t_held_chord_does_not_scroll, t_setup_screens, t_heat_level_cap,
         t_setup_timeout, t_full_run, t_soak_waits_for_chamber, t_presoak, t_stop_by_chamber_key,
         t_set_shows_info_not_menu, t_other_chamber_normal, t_anneal_not_offered_while_running, t_no_flash_writes]

if __name__ == '__main__':
    want = [a for a in sys.argv[1:] if a.startswith('t_')]
    fails = 0
    for t in TESTS:
        if want and t.__name__ not in want: continue
        try:
            print('PASS ', t.__name__, '->', t(), flush=True)
        except Exception as e:
            fails += 1
            import traceback; print('FAIL ', t.__name__, '->', repr(e), flush=True); traceback.print_exc(limit=2)
    print('ALL PASSED' if not fails else f'{fails} FAILED'); sys.exit(1 if fails else 0)
