# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
r"""Convection Cooking 3: heater power without on/off swings (DEV, emulation-tested). Source for tools/steadyheat.py.

Convection Cooking 3 replaces the power calculation of Convection Cooking 2 (and of the factory PID).
Convection Cooking 2 assumed that 40 % power gives 40 % of the heat. The developer's logs (7 runs,
2026-12-19 to 12-21, both chambers) show that the heater gives almost no heat under about 15 % and
nearly all of it from about 45 % up. That, with two on/off rules (coast, element limit), made the power
swing between 0 and 40-100 %. Every time the factory would run its PID (every 2 s while heating) this:
  1. works out how warm the heater should be: reading + 5 x the degrees missing + a learned need, never
     above the element limit (target + 30 C, +0.5 C more per C of target above 68 C, at most +40, never
     above 130 C; the factory cutoff is 140 C);
  2. works out how much heat keeps the heater NTC at that temperature;
  3. looks up the power setting that really gives that much heat (the measured heat curve).
Near the limit and the target the power eases down. It goes to 0 only when the reading is 1 C or more
over the target, or as a safety net: from 131 C the heat fades out, at 135 C it is off. If the power
still swings (a dryer unlike the measured one), both steps get gentler after every swing.
The J26 heater limit test (/elemlimit, 130 to 136 C, see guard_build.py) replaces the limit for one
run. While the fan output is off the power is 0. Everything else stays factory: the over-temperature
stop, sensor/heater fault stops, timers and the 140 C element cutoff.
Source: firmware/cc2/ (C, built with arm-none-eabi-gcc; folder and function names stay cc2); the PC build of
the same file (firmware/cc2/cc2_host.c) is the test reference. firmware/cc2/fit = how the curve was measured.

Hooks (factory -> patched): same four places as the first Convection Cooking:
  0x08000F24 -> b.w cc2_left, 0x08000F74 -> b.w cc2_right, NOP 0x080016FE / 0x08001926.
Code at 0x08009800 (area to 0x0800A000), RAM state 0x20001C00 (0x40 bytes per chamber):
  +0 heater temperature wanted, +4 learned need (heater C above the target), +8 reading, +12 heater NTC,
  +16 slow trim, +20 power 0..1, +24 element limit in force, +28 last call ms, +32 duty set, +36 mode,
  +37 target, +38/+39 swing check and count, +40 heat wanted 0..1, +44 cuts to 0 % this run that weren't
  over the target (should stay 0), +48 heater rise, +52 strength of both loops, +56 swing reference.
The status line sends +0 +4 +8 +44 +24 +20 +36 in the fields it named for Convection Cooking 2 (element,
air, sensor, room, peak ahead, power, mode), so the log's columns keep their old names.
"""
import os, sys, struct, subprocess, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, '..', 'firmware', 'cc2')
sys.path.insert(0, HERE)
import oscal_build as ob

CODE = 0x08009800
CODE_END = 0x0800A000
RAM = 0x20001C00
SETPWM = (0x08000D88, 0x08000E1C)
CAP_LOW = 30.0      # element limit above the target under 68 C: the factory warm-up's +30 (developer chose 2026-12-20; the factory PID steers to +20)
CAP_HI_K = 0.5      # extra element headroom per C of target above 68 C, up to +40, never above 130 C (0 = +30 at every setting)
S_AIM, S_NEED, S_TS, S_TN, S_U, S_CAP, S_LAST, S_MINE, S_MODE, S_SWINGS, S_HEAT, S_CUTS, S_SOFT = 0, 4, 8, 12, 20, 24, 28, 32, 36, 39, 40, 44, 52
MODES = {1: 'start', 2: 'normal', 3: 'over target', 4: 'element limit', 5: 'element cut'}
CF = ("-mcpu=cortex-m4 -mthumb -mfpu=fpv4-sp-d16 -mfloat-abi=hard -Os -ffp-contract=off -ffreestanding "
      "-nostdlib -fno-common -fno-builtin -Wall -Wextra -Wdouble-promotion -fsingle-precision-constant").split()
HOOKS = {
    0x00F24: ('10b5124c', 'b.w', 'cc2_left'),
    0x00F74: ('10b500f0', 'b.w', 'cc2_right'),
    0x016FE: ('0b65', 'raw', '00bf'),
    0x01926: ('4b65', 'raw', '00bf'),
}

def _run(cmd):
    subprocess.run(cmd, cwd=SRC, check=True)

def build(cap_low=None, cap_hi_k=None):
    """Compile firmware/cc2 for the dryer. Returns (code bytes, {symbol: address})."""
    cap_low = CAP_LOW if cap_low is None else cap_low
    cap_hi_k = CAP_HI_K if cap_hi_k is None else cap_hi_k
    tag = ('' if cap_low == CAP_LOW else '_cap%g' % cap_low) + ('' if cap_hi_k == CAP_HI_K else '_hik%g' % cap_hi_k)
    D = ['-DCC2_CAP_LOW=%.1ff' % cap_low, '-DCC2_CAP_HI_K=%.3ff' % cap_hi_k]
    if not shutil.which('arm-none-eabi-gcc'):
        raise SystemExit('arm-none-eabi-gcc not found (apt install gcc-arm-none-eabi)')
    _run(['arm-none-eabi-gcc', *CF, *D, '-c', 'cc2_fw.c', '-o', f'cc2_fw{tag}.o'])
    _run(['arm-none-eabi-ld', '-T', 'cc2.ld', f'cc2_fw{tag}.o', '-o', f'cc2_fw{tag}.elf'])
    _run(['arm-none-eabi-objcopy', '-O', 'binary', f'cc2_fw{tag}.elf', f'cc2_fw{tag}.bin'])
    nm = subprocess.run(['arm-none-eabi-nm', f'cc2_fw{tag}.elf'], cwd=SRC, check=True, capture_output=True, text=True).stdout
    syms = {l.split()[2]: int(l.split()[0], 16) for l in nm.splitlines() if len(l.split()) == 3}
    und = subprocess.run(['arm-none-eabi-nm', '-u', f'cc2_fw{tag}.elf'], cwd=SRC, capture_output=True, text=True).stdout.strip()
    assert not und, 'undefined symbols: ' + und
    code = open(os.path.join(SRC, f'cc2_fw{tag}.bin'), 'rb').read()
    assert syms['cc2_left'] == CODE and CODE + len(code) <= CODE_END, f'Convection Cooking 3 code too long: {len(code)} bytes'
    return code, syms

def host_lib(cap_low=None, cap_hi_k=None):
    """Build and load the PC copy of the same math (test reference)."""
    import ctypes
    cap_low = CAP_LOW if cap_low is None else cap_low
    cap_hi_k = CAP_HI_K if cap_hi_k is None else cap_hi_k
    so = os.path.join(SRC, 'libcc2_cap%g_hik%g.so' % (cap_low, cap_hi_k))
    subprocess.run(['gcc', '-O2', '-ffp-contract=off', '-fPIC', '-shared', '-fsingle-precision-constant',
                    '-DCC2_CAP_LOW=%.1ff' % cap_low, '-DCC2_CAP_HI_K=%.3ff' % cap_hi_k, 'cc2_host.c', '-o', so + '.%d' % os.getpid()],
                   cwd=SRC, check=True)
    os.replace(so + '.%d' % os.getpid(), so)          # tests may run side by side
    lib = ctypes.CDLL(so)
    lib.cc2_host_duty.restype = ctypes.c_int
    lib.cc2_host_duty.argtypes = [ctypes.c_void_p, ctypes.c_int32, ctypes.c_int16, ctypes.c_uint8, ctypes.c_int, ctypes.c_int, ctypes.c_uint32, ctypes.c_float]
    return lib

class Ref:
    """One chamber of the PC reference: same C, same 32-bit floats as the dryer."""
    def __init__(s, lib=None):
        import ctypes
        s.lib = lib or host_lib(); s.st = ctypes.create_string_buffer(64); s.last = None; s.mine = None
    def update(s, raw_ts, raw_tn, treg, ms=None, duty50=None, lim=0, own=130.0):
        """Inputs as the firmware reads them: reading x10, heater NTC x10, target byte, ms, factory last duty."""
        init = (s.mine is None or (ms is not None and s.last is not None and ((ms - s.last) & 0xFFFFFFFF) > 5000)
                or (duty50 is not None and duty50 != s.mine))
        was = 0 if duty50 is None else int(duty50)
        s.last = ms
        s.mine = s.lib.cc2_host_duty(s.st, int(raw_ts), int(raw_tn), int(treg), int(bool(init)), int(lim), was, own)
        return s.mine
    def field(s, off, fmt='<f'): return struct.unpack_from(fmt, s.st.raw, off)[0]

def assemble(cap_low=None, cap_hi_k=None):
    code, syms = build(cap_low, cap_hi_k)
    sites = {}
    for off, (orig, kind, x) in HOOKS.items():
        new = ob.enc_branch(0x08000000 + off, syms[x], False) if kind == 'b.w' else bytes.fromhex(x)
        sites[off] = (bytes.fromhex(orig), new)
    return code, sites, {k: syms[k] for k in ('cc2_left', 'cc2_right', 'cc2_run')}

if __name__ == '__main__':
    code, sites, labels = assemble()
    print(len(code), 'bytes', {k: hex(v) for k, v in labels.items()})
    for o, (a, b) in sites.items(): print(hex(o), a.hex(), '->', b.hex())
