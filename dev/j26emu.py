"""Emulator add-on: DMA0 channel 4 (USART0 RX) as the GD32F303 does it, plus a TX capture."""
import struct
CH4 = 0x40020058
class J26Port:
    def __init__(self, d):
        self.d = d; self.pos = 0; self.n = 0; self.tx = bytearray(); self.dropped = 0
        d.periph_write[CH4] = self._ctl
        d.periph_write[0x40013804] = lambda v: self.tx.append(v & 0xff)
    def _ctl(self, v):
        if v & 1:
            self.n = self.d.regs.get(CH4 + 4, 0) & 0xffff; self.pos = 0
    def enabled(self):
        r = self.d.regs
        return (r.get(CH4, 0) & 1) and (r.get(0x40013814, 0) & 0x40) and (r.get(0x4001380C, 0) & 0x2004) == 0x2004
    def send(self, data):
        """Bytes arriving on J26 RX (call between run_ms slices; 115200 baud = ~11.5 bytes per ms)."""
        for b in data:
            if not self.enabled() or not self.n: self.dropped += 1; continue
            maddr = self.d.regs.get(CH4 + 0xC, 0)
            self.d.mu.mem_write(maddr + self.pos, bytes([b]))
            self.pos = (self.pos + 1) % self.n
            self.d.regs[CH4 + 4] = self.n - self.pos
    def lines(self):
        out = self.tx.decode('latin1').split('\n'); self.tx = bytearray(out[-1].encode('latin1'))
        return [l.strip('\r') for l in out[:-1]]
