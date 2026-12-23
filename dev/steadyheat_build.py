# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
r"""Convection Cooking: a new heater control routine (DEV, emulation-tested). Source for tools/steadyheat.py.

The factory control picks heater power with one PID that changes jobs: full power, then
it steers the heater element to (target + 30 C), then it steers by the slow chamber air sensor.
Convection Cooking replaces only the power calculation with two loops that always run together
(a cascade), every time the factory would have run its PID (every 2 s while heating):

  outer loop  chamber air reading (calibrated, the value the firmware regulates on) ->
              how hot the heater element should be.  Lag correction: the reading's rate of
              change (filtered) times LEAD seconds is added, so it brakes before the target.
              PI: element target = T + I + KP * (T - (reading + LEAD * rate)); I learns the
              element-to-air offset the chamber needs, only while within BAND of the target.
  inner loop  heater element NTC -> PWM duty (PI, anti-windup).

Everything else stays factory: start (full power until the element nears its limit),
switch-over points, the over-temperature stop (target + 8 C), sensor/heater fault stops,
timers and the 140 C element cutoff.  The element target is capped at the factory's own
limit (regulation target + 30 C, or + 20 C below 68 C). Power is also capped by the
element's headroom: at most HEADROOM x (cap + 2 C - element) (so 100 % only when the element is
3 C or more under its cap, 0 % at cap + 2 C), and cut if the element reads 2 C over the cap.

Hooks (factory -> patched):
  0x08000F24  push {r4,lr}; ldr r4,[pc,#0x48]   -> b.w sh_left    (left chamber PID + duty)
  0x08000F74  push {r4,lr}; bl (first half)     -> b.w sh_right   (right chamber)
  0x080016FE  str r3,[r1,#0x50]  -> nop   (factory warm-up "double the last power" kick, left;
  0x08001926  str r3,[r1,#0x54]  -> nop    right): Convection Cooking sets the power itself
Code at 0x08008C00, RAM state 0x20001C00 (0x40 bytes per chamber).
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from keystone import Ks, KS_ARCH_ARM, KS_MODE_THUMB
import oscal_build as ob

CODE = 0x08008C00
CODE_END = 0x08009000
RAM = 0x20001C00

TICKMS = 0x20000020          # SysTick millisecond counter
RD_PTR = 0x20000174          # [0x20000168 + 0x0C + 4*ch] -> sensor block, calibrated reading x10 at +0x60
NTC = 0x200001CE             # heater NTC x10 (int16) per chamber
TREG = 0x200001C4            # regulation target, whole C (setting - 2), byte per chamber
DUTY50 = 0x2000056C + 0x50   # factory 'last duty' per chamber (written by 0x08000D88 / 0x08000E1C)
CHK = (0x08001B64, 0x08001BAC)   # factory 'heater may run' checks (running, NTC present, no fault)
SETPWM = (0x08000D88, 0x08000E1C)

# Tuning (C, seconds; the factory calls this every 2 s)
P = dict(LEAD=12.0, KP=5.0, KI=0.06, KI2=0.1, BAND=1.0, KPI=0.02, KII=0.004, ALPHA=0.35, FFK=0.15, ROOM=25.0,
         IMIN=-10.0, IMAX=50.0, HEADROOM=0.2, U0=0.30, DT=2.0, GAP_MS=5000, OVER=2.0)

# per-chamber RAM state
S_PREV, S_DTF, S_I, S_UI, S_LAST, S_MINE, S_SP, S_U, S_INB = 0, 4, 8, 12, 16, 20, 24, 28, 32

def f(v): return struct.unpack('<I', struct.pack('<f', v))[0]
def ldf(s, v, r='r3'): return ob.m32(r, f(v)) + f"    vmov {s}, {r}\n"
m32 = ob.m32

def asm():
    p = P
    return f"""
sh_left:
    movs r0, #0
    b sh_common
sh_right:
    movs r0, #1
sh_common:
    push {{r4, r5, r6, r7, lr}}
    mov r4, r0
    cbnz r4, sh_chkr
    bl #0x{CHK[0]:08X}
    b sh_chkd
sh_chkr:
    bl #0x{CHK[1]:08X}
sh_chkd:
    cmp r0, #0
    beq sh_out
    {m32('r5', RAM)}    add r5, r5, r4, lsl #6
    {m32('r0', RD_PTR)}    ldr r0, [r0, r4, lsl #2]
    ldr r0, [r0, #0x60]
    vmov s0, r0
    vcvt.f32.s32 s0, s0
    {m32('r0', NTC)}    add r0, r0, r4, lsl #1
    ldrsh r0, [r0]
    vmov s1, r0
    vcvt.f32.s32 s1, s1
    {ldf('s15', 0.1)}    vmul.f32 s0, s0, s15
    vmul.f32 s1, s1, s15
    {m32('r0', TREG)}    ldrb r6, [r0, r4]
    vmov s2, r6
    vcvt.f32.u32 s2, s2
    movs r0, #20
    cmp r6, #68
    it hs
    movhs r0, #30
    vmov s3, r0
    vcvt.f32.u32 s3, s3
    vadd.f32 s3, s3, s2
    {m32('r0', TICKMS)}    ldr r7, [r0]
    ldr r1, [r5, #{S_LAST}]
    str r7, [r5, #{S_LAST}]
    subs r1, r7, r1
    {m32('r2', p['GAP_MS'])}    cmp r1, r2
    bhi sh_init
    {m32('r0', DUTY50)}    ldr r0, [r0, r4, lsl #2]
    ldr r1, [r5, #{S_MINE}]
    cmp r0, r1
    beq sh_run
sh_init:
    vstr s0, [r5, #{S_PREV}]
    movs r0, #0
    str r0, [r5, #{S_DTF}]
    strb r0, [r5, #{S_INB}]
    {ldf('s4', p['ROOM'])}    vsub.f32 s4, s2, s4
    {ldf('s5', p['FFK'])}    vmul.f32 s4, s4, s5
    vstr s4, [r5, #{S_I}]
    {m32('r0', f(p['U0']))}    str r0, [r5, #{S_UI}]
sh_run:
    vldr s4, [r5, #{S_PREV}]
    vstr s0, [r5, #{S_PREV}]
    vsub.f32 s4, s0, s4
    {ldf('s5', 1.0 / p['DT'])}    vmul.f32 s4, s4, s5
    vldr s5, [r5, #{S_DTF}]
    vsub.f32 s4, s4, s5
    {ldf('s6', p['ALPHA'])}    vmla.f32 s5, s4, s6
    vstr s5, [r5, #{S_DTF}]
    vsub.f32 s6, s2, s0
    {ldf('s7', p['LEAD'])}    vmul.f32 s7, s7, s5
    vsub.f32 s7, s6, s7
    vldr s8, [r5, #{S_I}]
    {ldf('s12', p['KP'])}    vabs.f32 s9, s6
    {ldf('s10', p['BAND'])}    movs r1, #0
    vcmpe.f32 s9, s10
    vmrs APSR_nzcv, fpscr
    it lt
    movlt r1, #1
    ldrb r0, [r5, #{S_INB}]
    strb r1, [r5, #{S_INB}]
    cbz r1, sh_out_band
    cbnz r0, sh_in_band
    vmov.f32 s8, s1
    vcmpe.f32 s8, s3
    vmrs APSR_nzcv, fpscr
    it gt
    vmovgt.f32 s8, s3
    vsub.f32 s8, s8, s2
    vmls.f32 s8, s7, s12
sh_in_band:
    {ldf('s10', p['KI'] * p['DT'])}    vmla.f32 s8, s6, s10
    b sh_clampi
sh_out_band:
    vadd.f32 s9, s2, s8
    vmla.f32 s9, s7, s12
    vcmpe.f32 s9, s3
    vmrs APSR_nzcv, fpscr
    bge sh_clampi
    vcmpe.f32 s9, s0
    vmrs APSR_nzcv, fpscr
    ble sh_clampi
    {ldf('s10', p['KI2'] * p['DT'])}    vmla.f32 s8, s7, s10
sh_clampi:
    {ldf('s10', p['IMIN'])}    vcmpe.f32 s8, s10
    vmrs APSR_nzcv, fpscr
    it lt
    vmovlt.f32 s8, s10
    {ldf('s10', p['IMAX'])}    vcmpe.f32 s8, s10
    vmrs APSR_nzcv, fpscr
    it gt
    vmovgt.f32 s8, s10
    vstr s8, [r5, #{S_I}]
    vadd.f32 s9, s2, s8
    vmla.f32 s9, s7, s12
    vcmpe.f32 s9, s0
    vmrs APSR_nzcv, fpscr
    it lt
    vmovlt.f32 s9, s0
    vcmpe.f32 s9, s3
    vmrs APSR_nzcv, fpscr
    it gt
    vmovgt.f32 s9, s3
    vstr s9, [r5, #{S_SP}]
    vsub.f32 s10, s9, s1
    vldr s11, [r5, #{S_UI}]
    {ldf('s12', p['KPI'])}    vmov.f32 s13, s11
    vmla.f32 s13, s10, s12
    {ldf('s14', 1.0)}    {ldf('s4', 0.0)}    {ldf('s12', p['OVER'])}    vadd.f32 s12, s3, s12
    vsub.f32 s12, s12, s1
    {ldf('s15', p['HEADROOM'])}    vmul.f32 s12, s12, s15
    vcmpe.f32 s12, s14
    vmrs APSR_nzcv, fpscr
    it lt
    vmovlt.f32 s14, s12
    vcmpe.f32 s14, s4
    vmrs APSR_nzcv, fpscr
    it lt
    vmovlt.f32 s14, s4
    vcmpe.f32 s13, s14
    vmrs APSR_nzcv, fpscr
    blt sh_nhi
    vcmpe.f32 s10, #0
    vmrs APSR_nzcv, fpscr
    bgt sh_noii
sh_nhi:
    vcmpe.f32 s13, #0
    vmrs APSR_nzcv, fpscr
    bgt sh_ii
    vcmpe.f32 s10, #0
    vmrs APSR_nzcv, fpscr
    blt sh_noii
sh_ii:
    {ldf('s12', p['KII'] * p['DT'])}    vmla.f32 s11, s10, s12
sh_noii:
    vcmpe.f32 s11, #0
    vmrs APSR_nzcv, fpscr
    it lt
    vmovlt.f32 s11, s4
    vcmpe.f32 s11, s14
    vmrs APSR_nzcv, fpscr
    it gt
    vmovgt.f32 s11, s14
    vstr s11, [r5, #{S_UI}]
    {ldf('s12', p['KPI'])}    vmla.f32 s11, s10, s12
    {ldf('s12', p['OVER'])}    vadd.f32 s12, s3, s12
    vcmpe.f32 s1, s12
    vmrs APSR_nzcv, fpscr
    it ge
    vmovge.f32 s11, s4
    vcmpe.f32 s11, #0
    vmrs APSR_nzcv, fpscr
    it lt
    vmovlt.f32 s11, s4
    vcmpe.f32 s11, s14
    vmrs APSR_nzcv, fpscr
    it gt
    vmovgt.f32 s11, s14
    vstr s11, [r5, #{S_U}]
    {ldf('s12', 800.0)}    vmul.f32 s11, s11, s12
    {ldf('s12', 0.5)}    vadd.f32 s11, s11, s12
    vcvt.u32.f32 s11, s11
    vmov r0, s11
    str r0, [r5, #{S_MINE}]
    cbnz r4, sh_setr
    pop {{r4, r5, r6, r7, lr}}
    b.w #0x{SETPWM[0]:08X}
sh_setr:
    pop {{r4, r5, r6, r7, lr}}
    b.w #0x{SETPWM[1]:08X}
sh_out:
    pop {{r4, r5, r6, r7, pc}}
"""

NAMES = ('sh_left', 'sh_right')
HOOKS = {   # file offset: (factory bytes hex, kind, label or patched bytes)
    0x00F24: ('10b5124c', 'b.w', 'sh_left'),
    0x00F74: ('10b500f0', 'b.w', 'sh_right'),
    0x016FE: ('0b65', 'raw', '00bf'),
    0x01926: ('4b65', 'raw', '00bf'),
}

def assemble():
    src = asm()
    ks = Ks(KS_ARCH_ARM, KS_MODE_THUMB)
    tail = "\n.align 2\nlabel_table:\n" + "".join(f".word {n}\n" for n in NAMES)
    full = bytes(ks.asm(src + tail, CODE)[0])
    tab = struct.unpack(f'<{len(NAMES)}I', full[-4 * len(NAMES):])
    labels = {n: (v & ~1) for n, v in zip(NAMES, tab)}
    code = ob.fix_abs_branches(bytes(ks.asm(src, CODE)[0]), CODE, src)
    assert CODE + len(code) <= CODE_END, f"Convection Cooking code too long: {len(code)} bytes"
    sites = {}
    for off, (orig, kind, x) in HOOKS.items():
        new = ob.enc_branch(0x08000000 + off, labels[x], False) if kind == 'b.w' else bytes.fromhex(x)
        sites[off] = (bytes.fromhex(orig), new)
    return code, sites, labels

if __name__ == '__main__':
    code, sites, labels = assemble()
    print(len(code), 'bytes', {k: hex(v) for k, v in labels.items()})
    for o, (a, b) in sites.items(): print(hex(o), a.hex(), '->', b.hex())
