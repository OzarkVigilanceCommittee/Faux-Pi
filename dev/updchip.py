# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Emulator for the J26 updater: the real updater code from the image on an emulated GD32F303, with a
one-byte serial receiver (bytes that aren't read in time are lost), flash that stalls the chip while it
erases, a watchdog, restarts that keep RAM, and power cuts that don't. When the updater starts the
program, the normal whole-firmware emulator (harness.Board) takes over with the same flash and RAM."""
import collections, os, random, struct, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
from unicorn import *
from unicorn.arm_const import *
import periph, j26updater as upd
from emu import Dryer
from harness import Board
from j26emu import J26Port

BYTE_US = 86.8
class UpdDryer(Dryer):
    """emu.py's chip with a real SysTick flag, restarts, and a count of every peripheral write."""
    def __init__(self, image, chip): self.chip = chip; super().__init__(image)
    def _sr(self, uc, off, size, ud):
        return self.chip.systick() if off == 0xE010 else super()._sr(uc, off, size, ud)
    def _sw(self, uc, off, size, val, ud):
        self.chip.touched += 1; super()._sw(uc, off, size, val, ud)
        if off == 0xED0C and val == 0x05FA0004: self.chip.want_reset = True; uc.emu_stop()
    def _w(self, uc, off, size, val, ud):
        self.chip.touched += 1; super()._w(uc, off, size, val, ud); self.chip._heaters()

class Chip:
    """One dryer. feed(bytes) = from the laptop; out = bytearray to the laptop. run(us) advances time."""
    def __init__(self, image, seed=1, uid=bytes(range(1, 13))):
        self.uid = uid; self.flash = bytearray(image); self.rnd = random.Random(seed)
        self.us = 0.0; self.rx = collections.deque(); self.out = bytearray(); self.cable = True
        self.cut_at = None; self.ops = 0; self.log = []; self.starts = 0; self.bad = []; self.plant = None
        self.app = None; self.resets = 0; self.erased = collections.Counter(); self.heater_low_us = []
        self.power_on()

    # ---- power and restarts
    def power_on(self):
        self.restart(bytes(self.rnd.getrandbits(8) for _ in range(0x8000)), 'power on')
    def restart(self, ram, why):
        self.resets += 1; self.log.append((round(self.us / 1000), why)); self.app = None
        self.touched = 0; self.heat_ok = False; self.want_reset = self.cutting = self.go_app = False
        self.boot_us = self.us; self.d = None
        d = UpdDryer(bytes(self.flash), self); self.d = periph.attach(d)
        d.mu.mem_write(0x20000000, ram)
        d.mu.mem_write(0x1FFFF7E0, struct.pack('<HHI', 128, 32, 0xFFFFFFFF) + self.uid)
        d.regs[0x40010804] = d.regs[0x40010800] = d.regs[0x40010C00] = d.regs[0x40010C04] = 0x44444444
        self.sr_n = 0; self.tick_flag = False; self.next_tick = self.us + 1000; self.dr = None; self.ore = 0; self.next_rx = self.us; self.tx_free = 0
        self.wdg = None
        d.periph_read[0x40013800] = self._us_stat; d.periph_read[0x40013804] = self._us_data; d.periph_write[0x40013804] = self._us_tx
        d.periph_write[0x40003000] = self._wdg
        old = d.periph_write[0x40022010]
        d.periph_write[0x4002200C] = lambda v: d.regs.__setitem__(0x4002200C, 0)       # writing 1s clears the flags
        d.periph_write[0x40022010] = lambda v: self._fmc(v, old)
        d.mu.hook_add(UC_HOOK_MEM_WRITE, self._prog, begin=0x08000000, end=0x0801FFFF)
        d.mu.hook_add(UC_HOOK_CODE, self._start_app, begin=0x08000240, end=0x08000240)
    def _heaters(self):
        if not self.d: return
        c = self.d.regs.get(0x40010804, 0)
        if self.d.gpa.octl >> 9 & 3: self.bad.append(('heater pin high in the updater', self.us))
        if (c >> 4 & 0xFF) == 0x22 and not self.heat_ok: self.heat_ok = True; self.heater_low_us.append(self.us - self.boot_us)
        if any(0x40012C00 <= a < 0x40012C50 for a in self.d.regs): self.bad.append(('updater touched the heater timer', self.us))
    def systick(self):
        self.us += 0.6; self._clock(); f, self.tick_flag = self.tick_flag, False
        return 5 | (1 << 16 if f else 0)
    def _clock(self):
        if self.us >= self.next_tick: self.tick_flag = True; self.next_tick = max(self.next_tick + 1000, self.us)

    # ---- serial port
    def feed(self, data):
        if self.cable: self.rx.extend(data)
    def _arrive(self):
        while self.rx and self.us >= self.next_rx:
            b = self.rx.popleft(); self.next_rx = max(self.next_rx + BYTE_US, self.us - 20 * BYTE_US)
            if self.dr is not None: self.ore += 1
            else: self.dr = b
        if not self.rx: self.next_rx = max(self.next_rx, self.us)
    def _us_stat(self, v):
        self.us += 0.6; self._arrive()
        return (0x20 if self.dr is not None else 0) | (0xC0 if self.us >= self.tx_free else 0)
    def _us_data(self, v):
        b = self.dr; self.dr = None; return b or 0
    def _us_tx(self, v):
        self.tx_free = max(self.us, self.tx_free) + BYTE_US
        if self.cable: self.out.append(v & 0xFF)

    # ---- watchdog, flash
    def _wdg(self, v):
        if v == 0xCCCC or (v == 0xAAAA and self.wdg): self.wdg = self.us + 6.5e6
    def _fmc(self, v, old):
        if v & 0x42 == 0x42:
            page = (self.d.regs.get(0x40022014, 0) - 0x08000000) // 0x800
            if not 1 <= page <= 58: self.bad.append(('erase of page', page))
            self.erased[page] += 1
            if self._op():
                o = page * 0x800
                for i in range(0, 0x800, 4):
                    k = self.rnd.randrange(3)
                    if k: self.d.mu.mem_write(0x08000000 + o + i, b'\xff' * 4 if k == 1 else struct.pack('<I', self.rnd.getrandbits(32)))
                return
            self.us += 45000
        old(v)
    def _prog(self, uc, acc, a, size, v, ud):
        if not 0x08000800 <= a < 0x0801D800: self.bad.append(('write to flash', hex(a)))
        self.us += 45
        if self._op(): pass
    def _op(self):
        self.ops += 1
        if self.cut_at is not None and self.ops >= self.cut_at:
            self.cutting = True; self.d.mu.emu_stop(); return True
        return False

    # ---- running
    def _start_app(self, uc, a, size, ud):
        self.go_app = True; uc.emu_stop()
    def power_cut(self):
        self.flash = bytearray(self.d.flash_image() if not self.app else self._app_flash()); self.cut_at = None; self.log.append((round(self.us / 1000), 'POWER CUT'))
        self.rx.clear(); self.power_on()
    def _app_flash(self):
        f = bytearray(self.app.d.flash_image()); f[:0x800] = self.flash[:0x800]; return f
    def run(self, us):
        end = self.us + us
        while self.us < end:
            if self.app: self._run_app(); continue
            mu = self.d.mu
            mu.emu_start(self.d.pc, 0xFFFFFFFF, count=150)
            self.d.pc = mu.reg_read(UC_ARM_REG_PC) | 1; self.us += 24
            n = 0
            while mu.reg_read(UC_ARM_REG_XPSR) & 0x0600FC00 and not (self.want_reset or self.go_app or self.cutting):
                mu.emu_start(self.d.pc, 0xFFFFFFFF, count=1); self.d.pc = mu.reg_read(UC_ARM_REG_PC) | 1; n += 1; assert n < 8
            self._clock()
            if self.d.flash_errors: self.bad.append(('flash errors', self.d.flash_errors[:3])); self.d.flash_errors.clear()
            if self.cutting: self.power_cut()
            elif self.want_reset: self.flash = bytearray(self.d.flash_image()); self.restart(bytes(mu.mem_read(0x20000000, 0x8000)), 'restart')
            elif self.wdg and self.us > self.wdg: self.flash = bytearray(self.d.flash_image()); self.restart(bytes(mu.mem_read(0x20000000, 0x8000)), 'WATCHDOG')
            elif self.go_app: self._to_app()
    def _to_app(self):
        mu = self.d.mu
        if mu.reg_read(UC_ARM_REG_SP) != 0x20000FB8 or self.touched: self.bad.append(('program not started from a clean reset', self.touched, hex(mu.reg_read(UC_ARM_REG_SP))))
        if self.heat_ok: self.bad.append(('program started without the restart', 0))
        self.flash = bytearray(self.d.flash_image()); img = bytearray(self.flash); img[4:8] = struct.pack('<I', upd.FACTORY_START)
        if not upd.record_ok(self.flash): self.bad.append(('started a program that does not match its record', 0))
        ram = bytes(mu.mem_read(0x20000000, 0x8000)); self.starts += 1; self.log.append((round(self.us / 1000), 'program starts'))
        run = Dryer.run_ms                        # Board() runs 20 ms at once: put the RAM in before that
        def first(d, ms): Dryer.run_ms = run; d.mu.mem_write(0x20000000, ram); self.port = J26Port(d); d.run_ms(ms)
        Dryer.run_ms = first
        try: self.app = Board(bytes(img))
        finally: Dryer.run_ms = run
        # the program's own watchdog: 3 s, set going at its start and fed once a second from its main loop
        self.app_wdg = None; self.hung = False; self.app.d.periph_write[0x40003000] = self._app_wdg
        if self.plant: self.plant(self.app)
        self.rx.clear()
    def _app_wdg(self, v):
        if v == 0xCCCC or (v == 0xAAAA and self.app_wdg): self.app_wdg = self.us + 3e6
    def _run_app(self):
        if self.app_wdg is None: self.app_wdg = self.us + 3e6         # Board() ran its first 20 ms already
        if self.us > self.app_wdg:
            self.flash = self._app_flash(); self.restart(bytes(self.app.d.mu.mem_read(0x20000000, 0x8000)), 'WATCHDOG (program)'); return
        if self.hung: self.rx.clear(); self.us += 5000; return        # the program is stuck: no kick, no J26
        ms = 5; data = bytes(self.rx.popleft() for _ in range(min(len(self.rx), int(ms * 11.5))))
        if data: self.port.send(data)
        self.app.run(ms); self.us += ms * 1000
        if self.cable: self.out += self.port.tx
        self.port.tx.clear()
        if self.app.d.regs.get(0xE000ED0C) == 0x05FA0004:
            self.flash = self._app_flash(); self.restart(bytes(self.app.d.mu.mem_read(0x20000000, 0x8000)), 'restart (program)')
