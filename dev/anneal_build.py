# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Faux Pi - Faux Pi menu + Annealing Mode (development build, on-screen calibration build only).

Assembled at ANN (right after the on-screen calibration constants) and called from oscal_build.py:
  ann_init   from cal_init        zero the annealing RAM
  ann_tick   from ui_hook         every 100 ms: run each chamber's program
  ann_keys   from ui_hook         keys while setup is open or the selected chamber is annealing
  ann_armed  from ui_hook         the Faux Pi menu (UP + DOWN held 2 s): CAL / AnnEAL, SET twice opens
  ann_disp   from disp_hook       draws setup and run screens over the LCD frame
  ta_hook    hook 0x08005504      Always On time adjust (moved here from oscal_build.py, unchanged)

How a program heats: it moves the running chamber's target with the firmware's own call, the
one UP/DOWN make during a run: target byte at 0x20000550 + chamber, then 0x08001118(0x81,
0x2000054C). The firmware clamps it to 40 C .. the flashed heat level and regulates to it.
Nothing is written to flash. RAM state at AN.

Fan: the factory counts 5 s down after a stop (0x20000562 + chamber) and then turns that fan off,
even if the chamber was started again meanwhile: heater on, fan off. ann_tick clears the count
while a chamber has a target, for every run, and sets it to FAN_RUNON when a program ends.
"""
import struct
from keystone import Ks, KS_ARCH_ARM, KS_MODE_THUMB
import oscal_build as ob
from oscal_build import m32

ANN      = 0x08007880        # code (DATA of oscal_build ends here)
ANN_DATA = 0x08008280        # presets, words, masks (ANN + 0xA00)
ANN_END  = ANN_DATA + 0x100
AN       = 0x20001A00        # RAM state, 0x80 bytes
MAXC     = 0x080010AC        # flashed heat level: the setting clamp byte setmax.py writes
FONT     = ob.FONT
TGT      = 0x20000550        # running target per chamber (0 = chamber off)
POST_BLK = 0x2000054C
CNT      = ob.AO_CNT
SCREEN   = 0x20000534        # 6 = normal screen
KEYS     = 0x20000553        # new-press bits (1 chamber, 2 UP, 4 DOWN, 8 SET); held flags +1..+4
FANCNT   = 0x20000562        # factory fan-off countdown per chamber, seconds (5 after a stop); fan off at 0
FAN_RUNON = 120              # fan run-on after an annealing program ends (s, one byte)
MINT     = 40                # firmware's lowest setting

# global setup state
G_FIELD, G_CH, G_PRE, G_TEMP, G_HH, G_IDLE, G_TICK, G_FRAME = 0, 1, 2, 3, 4, 6, 8, 0x0C
P0, PSTRIDE = 0x20, 0x20     # per-chamber program state at AN + P0 + 0x20 * chamber
P_PH, P_TGT, P_GOAL, P_SOAKT, P_PRE, P_INFO, P_SUB, P_STEP, P_RAMPI, P_COOLI, P_HOLD, P_SOAKS = \
    0, 1, 2, 3, 4, 5, 6, 8, 0x0A, 0x0C, 0x10, 0x14
PH_OFF, PH_RAMP, PH_SOAK, PH_COOL, PH_DONE, PH_ENDING = 0, 2, 3, 4, 5, 6
SETUP_IDLE = 150             # 15 s with no key leaves setup
INFO_TICKS = 30              # SET while running shows the program for 3 s
MAX_HH = 48                  # soak time up to 24 h, in half-hours

# 7-segment glyphs (a80 b40 c20 d10 f08 g04 e02), same packing as the firmware font
GL = {'P': 0xCE, 'L': 0x1A, 'A': 0xEE, 'H': 0x6E, 't': 0x1E, '-': 0x04, 'E': 0x9E, 'G': 0xBA, 'b': 0x3E,
      'S': 0xBC, 'C': 0x9A, 'n': 0x26, 'y': 0x7C, 'o': 0x36, 'F': 0x8E, 'd': 0x76, ' ': 0x00}
def word(s): return bytes(GL[c] for c in s.ljust(6))[:6]

# name, soak C, soak half-hours, ramp s per 1 C, cooldown s per 1 C, pre-soak C, pre-soak half-hours
PRESETS = [
    ('PLA',    55, 12, 60, 120, 0, 0),
    ('Ht-PLA', 90,  2, 30,  60, 0, 0),
    ('AbS',    85,  8, 60, 120, 0, 0),
    ('ASA',    90,  8, 60, 120, 0, 0),
    ('PC',     90,  4, 30, 200, 0, 0),
    ('nyLon',  90, 16, 60, 120, 0, 0),
    ('PA-CF', 100, 16, 60, 120, 0, 0),
    ('PAHt',  100, 20, 60, 120, 0, 0),
    ('PEt-CF', 100, 28, 60, 120, 80, 2),
]
NPRE = len(PRESETS)
STAGES = ['HEAt', 'HoLd', 'CooL', 'donE', 'CooL']      # by phase 2..6
D_PRESETS, D_STAGES, D_BLANK, D_MASKS = 0x00, 0xA0, 0xC8, 0xD0

def data_bytes():
    b = bytearray(ANN_END - ANN_DATA)
    for i, (n, t, hh, r, c, pt, ph) in enumerate(PRESETS):
        b[D_PRESETS + 16 * i:D_PRESETS + 16 * i + 16] = word(n) + struct.pack('<BBHHBBH', t, hh, r * 10, c * 10, pt, ph, 0)
    for i, s in enumerate(STAGES):
        b[D_STAGES + 8 * i:D_STAGES + 8 * i + 6] = word(s)
    b[D_MASKS:D_MASKS + 7] = ob.AO_MASK
    return bytes(b)

PRE_A, STG_A, BLANK_A, MASK_A = (ANN_DATA + o for o in (D_PRESETS, D_STAGES, D_BLANK, D_MASKS))
CS = ob.CS
S_TNOK, S_AO, S_LOCK, S_ITEM, S_TIMER, S_SETCNT = ob.S_TNOK, ob.S_AO, ob.S_LOCK, ob.S_ITEM, ob.S_TIMER, ob.S_SETCNT

def _sel(r):
    return f"""{m32(r, ob.AO_SEL)}    ldrb {r}, [{r}]
    cmp {r}, #0
    it ne
    movne {r}, #1
"""

ASM_MAIN = f"""
ann_init:
    {m32('r0', AN)}    movs r1, #0
    movs r2, #0
ai_l:
    str r1, [r0, r2]
    adds r2, r2, #4
    cmp r2, #0x80
    blt ai_l
    bx lr

set_target:
    push {{r4, lr}}
    {m32('r2', TGT)}    strb r1, [r2, r0]
    movs r0, #0x81
    {m32('r1', POST_BLK)}    bl #0x08001118
    pop {{r4, pc}}

near_tgt:
    {m32('r2', CS + S_TNOK)}    add r2, r2, r0, lsl #2
    vldr s0, [r2]
    subs r1, r1, #4
    vmov s1, r1
    vcvt.f32.s32 s1, s1
    vcmpe.f32 s0, s1
    vmrs APSR_nzcv, fpscr
    ite ge
    movge r0, #1
    movlt r0, #0
    bx lr

read_c:
    {m32('r2', CS + S_TNOK)}    add r2, r2, r0, lsl #2
    vldr s0, [r2]
    vmov.f32 s1, #2.0
    vadd.f32 s0, s0, s1
    vcvt.s32.f32 s0, s0
    vmov r0, s0
    bx lr

load_preset:
    {m32('r0', AN)}    ldrb r1, [r0, #{G_PRE}]
    {m32('r2', PRE_A)}    add r2, r2, r1, lsl #4
    ldrb r1, [r2, #6]
    {m32('r3', MAXC)}    ldrb r3, [r3]
    cmp r1, r3
    it hi
    movhi r1, r3
    strb r1, [r0, #{G_TEMP}]
    ldrb r1, [r2, #7]
    strb r1, [r0, #{G_HH}]
    bx lr

ann_avail:
    {_sel('r0')}    {m32('r1', TGT)}    ldrb r1, [r1, r0]
    cmp r1, #0
    bne av_no
    {m32('r1', AN + P0)}    add r1, r1, r0, lsl #5
    ldrb r1, [r1, #{P_PH}]
    cmp r1, #{PH_OFF}
    beq av_yes
    cmp r1, #{PH_DONE}
    beq av_yes
av_no:
    movs r0, #0
    bx lr
av_yes:
    movs r0, #1
    bx lr

ann_enter:
    push {{r4, lr}}
    {m32('r4', AN)}    {_sel('r0')}    strb r0, [r4, #{G_CH}]
    movs r0, #1
    strb r0, [r4, #{G_FIELD}]
    movs r0, #0
    strh r0, [r4, #{G_IDLE}]
    bl load_preset
    pop {{r4, pc}}

ann_armed:
    push {{r4, r5, r6, lr}}
    {m32('r4', CS)}    {m32('r5', KEYS)}    ldrb r6, [r5]
    tst r6, #1
    bne aa_reset
    ldrb r0, [r4, #{S_LOCK}]
    cmp r0, #0
    beq aa_nolock
    ldrb r0, [r5, #2]
    ldrb r1, [r5, #3]
    orrs r0, r1
    bne aa_lk
    strb r0, [r4, #{S_LOCK}]
aa_lk:
    bic r6, r6, #6
aa_nolock:
    tst r6, #6
    beq aa_set
    bl ann_avail
    ldrb r1, [r4, #{S_ITEM}]
    eor r1, r1, #1
    cmp r0, #0
    it eq
    moveq r1, #0
    strb r1, [r4, #{S_ITEM}]
    movs r0, #0
    strh r0, [r4, #{S_TIMER}]
    strb r0, [r4, #{S_SETCNT}]
    b aa_stay
aa_set:
    tst r6, #8
    beq aa_wait
    ldrb r0, [r4, #{S_SETCNT}]
    adds r0, r0, #1
    strb r0, [r4, #{S_SETCNT}]
    cmp r0, #2
    blt aa_wait
    ldrb r0, [r4, #{S_ITEM}]
    movs r1, #0
    strb r1, [r4, #{S_ITEM}]
    cmp r0, #0
    beq aa_cal
    bl ann_avail
    cmp r0, #0
    beq aa_reset
    bl ann_enter
    b aa_reset
aa_cal:
    movs r0, #2
    pop {{r4, r5, r6, pc}}
aa_wait:
    ldrh r0, [r4, #{S_TIMER}]
    adds r0, r0, #1
    strh r0, [r4, #{S_TIMER}]
    cmp r0, #{ob.ARMED_TICKS}
    bge aa_reset
aa_stay:
    cmp r6, #0
    beq aa_s1
    {m32('r0', ob.AO_IDLE)}    movs r1, #0
    str r1, [r0]
aa_s1:
    movs r0, #0
    pop {{r4, r5, r6, pc}}
aa_reset:
    movs r0, #0
    strb r0, [r4, #{S_ITEM}]
    movs r0, #1
    pop {{r4, r5, r6, pc}}

ann_start:
    push {{r4, r5, r6, r7, r8, lr}}
    {m32('r8', AN)}    ldrb r5, [r8, #{G_CH}]
    {m32('r0', TGT)}    ldrb r0, [r0, r5]
    cmp r0, #0
    bne as_out
    add r4, r8, #{P0}
    add r4, r4, r5, lsl #5
    {m32('r0', CS + S_AO)}    movs r1, #0
    strb r1, [r0, r5]
    ldrb r0, [r8, #{G_PRE}]
    strb r0, [r4, #{P_PRE}]
    {m32('r6', PRE_A)}    add r6, r6, r0, lsl #4
    ldrb r1, [r8, #{G_TEMP}]
    strb r1, [r4, #{P_SOAKT}]
    strb r1, [r4, #{P_GOAL}]
    ldrb r0, [r8, #{G_HH}]
    movw r2, #1800
    mul r0, r0, r2
    str r0, [r4, #{P_SOAKS}]
    str r0, [r4, #{P_HOLD}]
    ldrb r0, [r6, #12]
    cmp r0, #0
    beq as_np
    cmp r0, r1
    bhs as_np
    strb r0, [r4, #{P_GOAL}]
    ldrb r0, [r6, #13]
    mul r0, r0, r2
    str r0, [r4, #{P_HOLD}]
as_np:
    ldrh r0, [r6, #8]
    strh r0, [r4, #{P_RAMPI}]
    strh r0, [r4, #{P_STEP}]
    ldrh r0, [r6, #10]
    strh r0, [r4, #{P_COOLI}]
    movs r0, #0
    strb r0, [r4, #{P_SUB}]
    strb r0, [r4, #{P_INFO}]
    mov r0, r5
    bl read_c
    cmp r0, #{MINT}
    it lt
    movlt r0, #{MINT}
    ldrb r1, [r4, #{P_GOAL}]
    cmp r0, r1
    it gt
    movgt r0, r1
    strb r0, [r4, #{P_TGT}]
    {m32('r1', 0x200004AE)}    movs r2, #1
    strb r2, [r1, r5]
    {m32('r1', 0x20000010)}    movs r2, #0
    str r2, [r1]
    {m32('r1', CNT)}    {m32('r2', ob.AO_MAX)}    str r2, [r1, r5, lsl #2]
    movs r2, #{PH_RAMP}
    strb r2, [r4, #{P_PH}]
    mov r1, r0
    mov r0, r5
    bl set_target
as_out:
    pop {{r4, r5, r6, r7, r8, pc}}

ann_tick:
    push {{r4, r5, r6, r7, r8, lr}}
    {m32('r8', AN)}    ldrb r0, [r8, #{G_TICK}]
    adds r0, r0, #1
    strb r0, [r8, #{G_TICK}]
    ldrb r0, [r8, #{G_FIELD}]
    cmp r0, #0
    beq at_ch
    ldrh r0, [r8, #{G_IDLE}]
    adds r0, r0, #1
    strh r0, [r8, #{G_IDLE}]
    cmp r0, #{SETUP_IDLE}
    blo at_ch
    movs r0, #0
    strb r0, [r8, #{G_FIELD}]
at_ch:
    movs r5, #0
at_loop:
    add r4, r8, #{P0}
    add r4, r4, r5, lsl #5
    ldrb r6, [r4, #{P_PH}]
    {m32('r0', TGT)}    ldrb r0, [r0, r5]
    cmp r0, #0
    beq at_fan
    {m32('r1', FANCNT)}    movs r2, #0
    strb r2, [r1, r5]
at_fan:
    cmp r6, #{PH_ENDING}
    bne at_nd
    cmp r0, #0
    bne at_next
    movs r6, #{PH_DONE}
    strb r6, [r4, #{P_PH}]
    {m32('r1', FANCNT)}    movs r2, #{FAN_RUNON}
    strb r2, [r1, r5]
    b at_next
at_nd:
    cmp r6, #{PH_DONE}
    bne at_nd2
    cmp r0, #0
    beq at_next
    movs r6, #{PH_OFF}
    strb r6, [r4, #{P_PH}]
    b at_next
at_nd2:
    cmp r6, #{PH_RAMP}
    blo at_next
    cmp r6, #{PH_COOL}
    bhi at_next
    cmp r0, #0
    bne at_run
    strb r0, [r4, #{P_PH}]
    b at_next
at_run:
    {m32('r0', CNT)}    {m32('r1', ob.AO_MAX)}    str r1, [r0, r5, lsl #2]
    ldrb r0, [r4, #{P_INFO}]
    cmp r0, #0
    beq at_ni
    subs r0, r0, #1
    strb r0, [r4, #{P_INFO}]
at_ni:
    movs r7, #0
    ldrb r0, [r4, #{P_SUB}]
    adds r0, r0, #1
    cmp r0, #10
    blo at_sub
    movs r0, #0
    movs r7, #1
at_sub:
    strb r0, [r4, #{P_SUB}]
    cmp r6, #{PH_SOAK}
    beq at_soak
    ldrh r0, [r4, #{P_STEP}]
    subs r0, r0, #1
    strh r0, [r4, #{P_STEP}]
    cmp r6, #{PH_COOL}
    beq at_cool
    ldrb r1, [r4, #{P_TGT}]
    ldrb r2, [r4, #{P_GOAL}]
    cmp r1, r2
    bhs at_tosoak
    cmp r0, #0
    bne at_next
    ldrh r0, [r4, #{P_RAMPI}]
    strh r0, [r4, #{P_STEP}]
    adds r1, r1, #1
    strb r1, [r4, #{P_TGT}]
    mov r0, r5
    bl set_target
    b at_next
at_tosoak:
    movs r0, #{PH_SOAK}
    strb r0, [r4, #{P_PH}]
    b at_next
at_soak:
    cmp r7, #0
    beq at_next
    mov r0, r5
    ldrb r1, [r4, #{P_TGT}]
    bl near_tgt
    cmp r0, #0
    beq at_next
    ldr r0, [r4, #{P_HOLD}]
    cmp r0, #0
    beq at_hold_done
    subs r0, r0, #1
    str r0, [r4, #{P_HOLD}]
    cmp r0, #0
    bne at_next
at_hold_done:
    ldrb r1, [r4, #{P_GOAL}]
    ldrb r2, [r4, #{P_SOAKT}]
    cmp r1, r2
    beq at_tocool
    strb r2, [r4, #{P_GOAL}]
    ldr r0, [r4, #{P_SOAKS}]
    str r0, [r4, #{P_HOLD}]
    ldrh r0, [r4, #{P_RAMPI}]
    strh r0, [r4, #{P_STEP}]
    movs r0, #{PH_RAMP}
    strb r0, [r4, #{P_PH}]
    b at_next
at_tocool:
    ldrh r0, [r4, #{P_COOLI}]
    strh r0, [r4, #{P_STEP}]
    movs r0, #{PH_COOL}
    strb r0, [r4, #{P_PH}]
    b at_next
at_cool:
    ldrb r1, [r4, #{P_TGT}]
    cmp r1, #{MINT}
    bls at_end
    cmp r0, #0
    bne at_next
    ldrh r0, [r4, #{P_COOLI}]
    strh r0, [r4, #{P_STEP}]
    subs r1, r1, #1
    strb r1, [r4, #{P_TGT}]
    mov r0, r5
    bl set_target
    b at_next
at_end:
    {m32('r0', CNT)}    movs r1, #1
    str r1, [r0, r5, lsl #2]
    movs r0, #{PH_ENDING}
    strb r0, [r4, #{P_PH}]
at_next:
    adds r5, r5, #1
    cmp r5, #2
    blt at_loop
    pop {{r4, r5, r6, r7, r8, pc}}

ann_keys:
    push {{r4, r5, r6, lr}}
    {m32('r4', AN)}    {m32('r5', KEYS)}    ldrb r6, [r5]
    ldrb r0, [r4, #{G_FIELD}]
    cmp r0, #0
    beq ak_run
    tst r6, #1
    beq ak_s1
    movs r0, #0
    strb r0, [r4, #{G_FIELD}]
    b ak_yes
ak_s1:
    tst r6, #14
    beq ak_yes
    movs r1, #0
    strh r1, [r4, #{G_IDLE}]
    tst r6, #8
    bne ak_set
    cmp r0, #1
    beq ak_pre
    cmp r0, #2
    beq ak_temp
    ldrb r1, [r4, #{G_HH}]
    tst r6, #2
    beq ak_td
    cmp r1, #{MAX_HH}
    bhs ak_yes
    adds r1, r1, #1
    strb r1, [r4, #{G_HH}]
    b ak_yes
ak_td:
    cmp r1, #1
    bls ak_yes
    subs r1, r1, #1
    strb r1, [r4, #{G_HH}]
    b ak_yes
ak_temp:
    ldrb r1, [r4, #{G_TEMP}]
    tst r6, #2
    beq ak_tmd
    {m32('r2', MAXC)}    ldrb r2, [r2]
    cmp r1, r2
    bhs ak_yes
    adds r1, r1, #1
    strb r1, [r4, #{G_TEMP}]
    b ak_yes
ak_tmd:
    cmp r1, #{MINT}
    bls ak_yes
    subs r1, r1, #1
    strb r1, [r4, #{G_TEMP}]
    b ak_yes
ak_pre:
    ldrb r1, [r4, #{G_PRE}]
    tst r6, #2
    beq ak_pd
    adds r1, r1, #1
    cmp r1, #{NPRE}
    it hs
    movhs r1, #0
    b ak_pset
ak_pd:
    cmp r1, #0
    ite eq
    moveq r1, #{NPRE - 1}
    subne r1, r1, #1
ak_pset:
    strb r1, [r4, #{G_PRE}]
    bl load_preset
    b ak_yes
ak_set:
    adds r0, r0, #1
    strb r0, [r4, #{G_FIELD}]
    cmp r0, #4
    blo ak_yes
    movs r0, #0
    strb r0, [r4, #{G_FIELD}]
    bl ann_start
    b ak_yes
ak_run:
    {m32('r0', SCREEN)}    ldrb r0, [r0]
    cmp r0, #6
    bne ak_no
    {_sel('r0')}    add r1, r4, #{P0}
    add r1, r1, r0, lsl #5
    ldrb r2, [r1, #{P_PH}]
    cmp r2, #0
    beq ak_no
    ldrb r3, [r5, #2]
    ldrb r0, [r5, #3]
    cmp r3, #0
    beq ak_r1
    cmp r0, #0
    bne ak_no
ak_r1:
    cmp r2, #{PH_DONE}
    bne ak_r2
    tst r6, #15
    beq ak_no
    movs r0, #0
    strb r0, [r1, #{P_PH}]
    b ak_yes
ak_r2:
    tst r6, #8
    beq ak_r3
    movs r0, #{INFO_TICKS}
    strb r0, [r1, #{P_INFO}]
    b ak_yes
ak_r3:
    tst r6, #6
    bne ak_yes
ak_no:
    movs r0, #0
    pop {{r4, r5, r6, pc}}
ak_yes:
    cmp r6, #0
    beq ak_y1
    {m32('r0', ob.AO_IDLE)}    movs r1, #0
    str r1, [r0]
ak_y1:
    movs r0, #1
    pop {{r4, r5, r6, pc}}

ann_disp:
    push {{r4, r5, r6, r7, r8, lr}}
    mov r5, r0
    {m32('r8', AN)}    {_sel('r6')}    ldrb r7, [r8, #{G_TICK}]
    and r7, r7, #8
    ldrb r0, [r8, #{G_FIELD}]
    cmp r0, #0
    beq ad_run
    ldrb r1, [r8, #{G_CH}]
    cmp r1, r6
    bne ad_run
    bl ad_copy
    ldrb r0, [r8, #{G_PRE}]
    {m32('r1', PRE_A)}    add r0, r1, r0, lsl #4
    bl ad_name
    ldrb r0, [r8, #{G_TEMP}]
    movs r1, #0
    ldrb r2, [r8, #{G_FIELD}]
    cmp r2, #2
    it eq
    moveq r1, r7
    bl ad_set
    ldrb r0, [r8, #{G_HH}]
    movw r1, #1800
    mul r0, r0, r1
    movs r1, #0
    ldrb r2, [r8, #{G_FIELD}]
    cmp r2, #3
    it eq
    moveq r1, r7
    bl ad_time
    b ad_out
ad_run:
    add r6, r8, r6, lsl #5
    adds r6, r6, #{P0}
    ldrb r0, [r6, #{P_PH}]
    cmp r0, #{PH_RAMP}
    blo ad_none
    bl ad_copy
    ldrb r0, [r6, #{P_INFO}]
    cmp r0, #0
    beq ad_stage
    ldrb r0, [r6, #{P_PRE}]
    {m32('r1', PRE_A)}    add r0, r1, r0, lsl #4
    bl ad_name
    ldrb r0, [r6, #{P_SOAKT}]
    movs r1, #0
    bl ad_set
    ldr r0, [r6, #{P_SOAKS}]
    movs r1, #0
    bl ad_time
    b ad_out
ad_stage:
    ldrb r2, [r6, #{P_PH}]
    {m32('r1', STG_A)}    subs r0, r2, #2
    add r0, r1, r0, lsl #3
    cmp r2, #{PH_DONE}
    bne ad_sn
    cmp r7, #0
    beq ad_sn
    {m32('r0', BLANK_A)}ad_sn:
    bl ad_name
    ldrb r0, [r6, #{P_TGT}]
    movs r1, #0
    bl ad_set
    ldrb r2, [r6, #{P_PH}]
    movs r0, #0
    cmp r2, #{PH_SOAK}
    bne ad_t1
    ldr r0, [r6, #{P_HOLD}]
    b ad_t9
ad_t1:
    cmp r2, #{PH_RAMP}
    bne ad_t2
    ldrb r0, [r6, #{P_GOAL}]
    ldrb r1, [r6, #{P_TGT}]
    subs r0, r0, r1
    it mi
    movmi r0, #0
    ldrh r1, [r6, #{P_RAMPI}]
    b ad_tm
ad_t2:
    cmp r2, #{PH_COOL}
    bne ad_t9
    ldrb r0, [r6, #{P_TGT}]
    subs r0, r0, #{MINT}
    it mi
    movmi r0, #0
    ldrh r1, [r6, #{P_COOLI}]
ad_tm:
    mul r0, r0, r1
    movs r1, #10
    udiv r0, r0, r1
ad_t9:
    movs r1, #0
    bl ad_time
ad_out:
    mov r0, r4
    pop {{r4, r5, r6, r7, r8, pc}}
ad_none:
    mov r0, r5
    pop {{r4, r5, r6, r7, r8, pc}}

ad_copy:
    add r4, r8, #{G_FRAME}
    movs r1, #0
ac_l:
    ldrb r2, [r5, r1]
    strb r2, [r4, r1]
    adds r1, r1, #1
    cmp r1, #20
    blt ac_l
    bx lr

ad_name:
    add r12, r4, #14
    movs r1, #0
an_l:
    ldrb r2, [r0, r1]
    ldrb r3, [r12, r1]
    and r3, r3, #1
    bic r2, r2, #1
    orr r2, r2, r3
    strb r2, [r12, r1]
    adds r1, r1, #1
    cmp r1, #6
    blt an_l
    bx lr

ad_set:
    cmp r1, #0
    bne as_blank
    movs r12, #0
    cmp r0, #100
    blo as_lo
    movs r12, #1
    subs r0, r0, #100
as_lo:
    movs r2, #10
    udiv r1, r0, r2
    mls r2, r1, r2, r0
    {m32('r3', FONT)}    ldrb r1, [r3, r1]
    ldrb r2, [r3, r2]
    bic r1, r1, #1
    orr r1, r1, r12
    strb r1, [r4]
    ldrb r3, [r4, #1]
    and r3, r3, #1
    bic r2, r2, #1
    orr r2, r2, r3
    strb r2, [r4, #1]
    bx lr
as_blank:
    movs r1, #0
    strb r1, [r4]
    ldrb r3, [r4, #1]
    and r3, r3, #1
    strb r3, [r4, #1]
    bx lr

ad_time:
    push {{r5, r6, r7, lr}}
    sub sp, sp, #8
    mov r7, r1
    movw r1, #3600
    udiv r2, r0, r1
    mls r0, r2, r1, r0
    cmp r2, #99
    it hi
    movhi r2, #99
    movs r1, #60
    udiv r3, r0, r1
    mls r0, r3, r1, r0
    movs r5, #10
    {m32('r6', FONT)}    udiv r1, r2, r5
    mls r2, r1, r5, r2
    ldrb r1, [r6, r1]
    strb r1, [sp]
    ldrb r2, [r6, r2]
    strb r2, [sp, #1]
    udiv r1, r3, r5
    mls r3, r1, r5, r3
    ldrb r1, [r6, r1]
    strb r1, [sp, #2]
    ldrb r3, [r6, r3]
    strb r3, [sp, #3]
    udiv r1, r0, r5
    mls r0, r1, r5, r0
    ldrb r1, [r6, r1]
    strb r1, [sp, #4]
    ldrb r0, [r6, r0]
    strb r0, [sp, #5]
    cmp r7, #0
    beq tp_go
    movs r0, #0
    str r0, [sp]
    strh r0, [sp, #4]
tp_go:
    movs r1, #0
    movs r2, #0
    {m32('r6', MASK_A)}tp_l:
    movs r3, #0
    cmp r1, #6
    bge tp_g
    add r0, sp, r1
    ldrb r3, [r0]
    bic r3, r3, #1
tp_g:
    lsrs r0, r2, #4
    orr r0, r0, r3, lsl #4
    and r0, r0, #0xFF
    mov r2, r3
    ldrb r5, [r6, r1]
    and r0, r0, r5
    add r12, r4, #2
    ldrb r3, [r12, r1]
    bic r3, r3, r5
    bic r3, r3, #0x10
    cmp r7, #0
    bne tp_nc
    cmp r1, #2
    it eq
    orreq r3, r3, #0x10
    cmp r1, #4
    it eq
    orreq r3, r3, #0x10
tp_nc:
    cmp r1, #2
    beq tp_w
    cmp r1, #4
    beq tp_w
    ldrb r5, [r12, r1]
    and r5, r5, #0x10
    orr r3, r3, r5
tp_w:
    orrs r3, r0
    strb r3, [r12, r1]
    adds r1, r1, #1
    cmp r1, #7
    blt tp_l
    add sp, sp, #8
    pop {{r5, r6, r7, pc}}
"""

AO_SEL, AO_CNT, AO_SET, AO_UNIT, AO_CAP, AO_CAP_F, AO_MAX, AO_TBYTE, AO_IDLE = (
    ob.AO_SEL, ob.AO_CNT, ob.AO_SET, ob.AO_UNIT, ob.AO_CAP, ob.AO_CAP_F, ob.AO_MAX, ob.AO_TBYTE, ob.AO_IDLE)

# Always On time adjust, moved here unchanged from oscal_build.py (the on-screen code area was full)
ASM_TA = f"""
ta_hook:
    push {{r4, r5, r6, r7, lr}}
    bl #0x08005B94
    mov r5, r0
    {m32('r4', CS)}    {m32('r0', AO_SEL)}    ldrb r6, [r0]
    cmp r6, #0
    it ne
    movne r6, #1
    add r7, r4, #{S_AO}
    ldrb r1, [r7, r6]
    {m32('r2', AO_CNT)}    add r2, r2, r6, lsl #2
    {m32('r3', AO_SET)}    add r3, r3, r6
    add r3, r3, r6, lsl #2
    ldrb r3, [r3]
    {m32('r0', AO_UNIT)}    ldrb r0, [r0]
    cmp r0, #0
    ite eq
    moveq r0, #{AO_CAP}
    movne r0, #{AO_CAP_F}
    cmp r3, r0
    ite hi
    movhi r3, #1
    movls r3, #0
    cmp r5, #2
    beq ta_up
    cmp r5, #4
    beq ta_dn
    b ta_orig
ta_up:
    cmp r1, #0
    beq ta_up2
    movs r0, #0
    strb r0, [r7, r6]
    {m32('r0', AO_MAX)}    str r0, [r2]
    b ta_orig
ta_up2:
    ldr r0, [r2]
    {m32('r1', AO_MAX)}    cmp r0, r1
    blo ta_orig
    cmp r3, #0
    bne ta_orig
    movs r0, #1
    strb r0, [r7, r6]
    b ta_done
ta_dn:
    cmp r1, #0
    beq ta_dn2
    movs r0, #0
    strb r0, [r7, r6]
    {m32('r0', AO_MAX)}    str r0, [r2]
    b ta_done
ta_dn2:
    ldr r0, [r2]
    cmp r0, #0
    bne ta_orig
    cmp r3, #0
    bne ta_orig
    movs r0, #1
    strb r0, [r7, r6]
    {m32('r0', AO_MAX)}    str r0, [r2]
    {m32('r0', AO_TBYTE)}    add r0, r0, r6
    add r0, r0, r6, lsl #2
    movs r1, #96
    strb r1, [r0]
ta_done:
    {m32('r0', 0x20000536)}    movs r1, #1
    strb r1, [r0]
    {m32('r0', AO_IDLE)}    movs r1, #0
    str r1, [r0]
    pop {{r4, r5, r6, r7, pc}}
ta_orig:
    pop {{r4, r5, r6, r7, lr}}
    push.w {{r4, r5, r6, r7, r8, r9, r10, r11, r12, lr}}
    b.w #0x08005508
"""

NAMES = ('ann_init', 'ann_tick', 'ann_keys', 'ann_armed', 'ann_disp', 'ta_hook', 'ann_start', 'set_target')

def _udiv(m):
    """keystone has no UDIV: emit the Thumb-2 encoding (T1) as bytes, one source line = one instruction."""
    rd, rn, rm = (int(x) for x in m.groups())
    hw1, hw2 = 0xFBB0 | rn, 0xF0F0 | (rd << 8) | rm
    return '.byte ' + ', '.join(f'0x{b:02x}' for b in struct.pack('<HH', hw1, hw2))

def asm_text():
    import re
    return re.sub(r'udiv r(\d+), r(\d+), r(\d+)', _udiv, ASM_MAIN + ASM_TA)

def assemble():
    asm = asm_text()
    ks = Ks(KS_ARCH_ARM, KS_MODE_THUMB)
    tail = "\n.align 2\nlabel_table:\n" + "".join(f".word {n}\n" for n in NAMES)
    full = bytes(ks.asm(asm + tail, ANN)[0])
    tab = struct.unpack(f'<{len(NAMES)}I', full[-4 * len(NAMES):])
    labels = {n: (v & ~1) for n, v in zip(NAMES, tab)}
    code = ob.fix_abs_branches(bytes(ks.asm(asm, ANN)[0]), ANN, asm)
    assert ANN + len(code) <= ANN_DATA, f"annealing code too long: {len(code)} bytes"
    blob = code + b'\xff' * (ANN_DATA - ANN - len(code)) + data_bytes()
    return blob, labels, len(code)

if __name__ == '__main__':
    blob, labels, n = assemble()
    print(n, 'bytes of code', {k: hex(v) for k, v in labels.items()})
