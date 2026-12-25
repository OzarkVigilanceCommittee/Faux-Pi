# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Simple thermal model of the two chambers, driven by the firmware's heater PWM (TIMER0 CH1/CH2).
Time constants are shortened ~5x so closed-loop tests settle in a few emulated minutes."""
class Chamber:
    def __init__(self, a=1.0, b=0.0, amb=24.0):
        self.a, self.b = a, b                 # sensor bias: real = a*S + b  (S = factory reading)
        self.amb = amb; self.air = amb; self.heater = amb; self.sens = amb; self.duty = 0.0
        self.max_air = amb
    def step(self, dt):
        Kh, Bh, Ka, La, tau = 30.0, 0.25, 0.0215, 0.010, 8.0
        self.heater += dt * (Kh * self.duty - Bh * (self.heater - self.air))
        self.air += dt * (Ka * (self.heater - self.air) - La * (self.air - self.amb))
        self.sens += dt * (self.air - self.sens) / tau
        self.max_air = max(self.max_air, self.air)
    def reading(self):                        # what the AHT30 reports (factory scale)
        return (self.sens - self.b) / self.a

class Plant:
    def __init__(self, board, biasL=(1.0, 0.0), biasR=(1.0, 0.0)):
        self.b = board; self.L = Chamber(*biasL); self.R = Chamber(*biasR)
        board.d.on_ms.append(self.tick)
    def tick(self, d):
        if d.ms % 100: return
        car = d.regs.get(0x40012C2C, 799) + 1
        self.L.duty = min(1.0, d.regs.get(0x40012C38, 0) / car)
        self.R.duty = min(1.0, d.regs.get(0x40012C3C, 0) / car)
        for c in (self.L, self.R): c.step(0.1)
        d.sensL.temp_c = self.L.reading(); d.sensR.temp_c = self.R.reading()
        self.b.heatL = self.L.heater; self.b.heatR = self.R.heater

class RealChamber(Chamber):
    """Real-time model fitted to a 60 C run on the developer's dryer (2026-12-16 J26 log, right chamber):
    element e, air a, the air sensor (lags a mix of element and air), heater NTC (lags the element),
    3 s from PWM to heat. heater = what the heater NTC reads. Parameters can be changed per test
    (e.g. a weaker or leakier chamber) to check the control isn't tuned to one exact dryer."""
    FIT = dict(Ke=1.2434, Be=0.012104, Ka=0.0010866, La=0.00059863, tau=14.652, tauN=8.5836, w=0.2735, delay=3.0)
    def __init__(self, amb=21.6, **kw):
        super().__init__(1.0, 0.0, amb)
        self.p = dict(self.FIT); self.p.update(kw)
        self.e = amb; self.q = [0.0] * int(round(self.p['delay'] / 0.1))
    def step(self, dt):
        p = self.p
        self.q.append(self.duty); u = self.q.pop(0)
        e, a = self.e, self.air
        self.e += dt * (p['Ke'] * u - p['Be'] * (e - a))
        self.air += dt * (p['Ka'] * (e - a) - p['La'] * (a - self.amb))
        self.sens += dt * ((p['w'] * e + (1 - p['w']) * a) - self.sens) / p['tau']
        self.heater += dt * (e - self.heater) / p['tauN']
        self.max_air = max(self.max_air, self.air)
    def open_lid(self, air_drop=8.0, sens_drop=6.0):
        self.air -= air_drop; self.sens -= sens_drop

class FittedChamber(Chamber):
    """Real-time model fitted to 7 of the developer's logged runs (2026-12-19 to 12-21, 45 to 100 C; how:
    firmware/cc2/fit). Unlike RealChamber the heat is NOT proportional to the power setting: almost none under
    15 %, nearly all from about 45 % up (g1..g6 = slope of the heat curve between the settings in UK).
    Heater core c -> fins e (with a slow housing h) -> air a <-> chamber walls m; pt = the heater gets
    weaker as it warms (PTC). With it V8.12.dev and V8.13.dev swing as they do on the real dryer.
    side = 'L' or 'R'; other parameters are factors, e.g. FittedChamber('L', g=1.25) = 25 % stronger heater."""
    UK = (0, .1, .2, .3, .45, .7, 1.0)
    FIT = {'L': dict(g1=0.73619, g2=4.6425, g3=11.097, g4=13.241, g5=0.22758, g6=0.052324, pt=0.005261, Bc=0.065761, Kc=0.070546, Be=0.022895, Bb=0.0079122, Kb=0.0023598, tauN=3.108, Ka=0.0018503, Kw=0.0018349, Km=0.00064022, Lm=0.00076587, tau=4.3292, w=0.24529, d=2.5767),
           'R': dict(g1=4.3676, g2=1.2923, g3=20.25, g4=9.0341, g5=3.3688, g6=0.19539, pt=0.0039543, Bc=0.089476, Kc=0.09733, Be=0.041715, Bb=0.01978, Kb=0.011839, tauN=6.3611, Ka=0.001744, Kw=0.0011406, Km=6.0632e-05, Lm=0.00053031, tau=3.2793, w=0.22607, d=2.5452)}
    def __init__(self, side='L', amb=20.0, start=None, **k):
        super().__init__(1.0, 0.0, amb)
        p = self.p = dict(self.FIT[side])
        for n, f in k.items():
            for q in (['g%d' % i for i in range(1, 7)] if n == 'g' else [n]): p[q] *= f
        s = amb if start is None else start
        self.c = self.e = self.h = self.heater = self.air = self.m = self.sens = s
        self.q = [0.0] * int(round(p['d'] / 0.1)); self.lid = 0.0       # lid: extra air loss per s (0.02 = open)
        self.K, self.Y = self.UK, [0.0]                                  # heat at each setting in UK
        for i in range(6): self.Y.append(self.Y[-1] + p['g%d' % (i + 1)] * (self.UK[i + 1] - self.UK[i]))
    def calibrated(self, scale, offset):
        """The fit is in the kit's calibrated readings: feed the firmware the sensor value that gives them
        (kit reading = scale x (sensor + 50) - offset, tools/per_chamber_calibration.txt)."""
        self.a, self.b = scale, 50 * scale - offset; return self
    def heat(self, u):
        i = 0
        while i < 5 and u > self.K[i + 1]: i += 1
        return self.Y[i] + self.p['g%d' % (i + 1)] * (u - self.K[i])
    def step(self, dt):
        self.q.append(self.duty); u = self.q.pop(0)
        p, c, e, b, a, m = self.p, self.c, self.e, self.h, self.air, self.m
        self.c += dt * (self.heat(u) * max(0.02, 1 - p['pt'] * (c - 25)) - p['Bc'] * (c - e))
        self.e += dt * (p['Kc'] * (c - e) - p['Be'] * (e - a) - p['Bb'] * (e - b))
        self.h += dt * p['Kb'] * (e - b)
        self.air += dt * (p['Ka'] * (e - a) - p['Kw'] * (a - m) - self.lid * (a - self.amb))
        self.m += dt * (p['Km'] * (a - m) - p['Lm'] * (m - self.amb))
        self.sens += dt * (p['w'] * e + (1 - p['w']) * a - self.sens) / p['tau']
        self.heater += dt * (e - self.heater) / p['tauN']
        self.max_air = max(self.max_air, self.air)
    def open_lid(self, air_drop=8.0, sens_drop=6.0):
        self.air -= air_drop; self.sens -= sens_drop
