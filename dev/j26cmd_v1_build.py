# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""COMMAND SET 1 as flashed in V8.11.dev and V8.12.dev, kept unchanged so the kit can recognize and replace it.
(Current source: j26cmd_build.py.) Faux Pi commands on the J26 serial port (DEV, emulation-tested). Source for tools/j26cmd.py.

Roadmap Stage 3 ("Faux Pi takes commands on J26"). Needs the status line (uartstat.py) applied first.

Receiving: the factory already turns on the receiver and its DMA request (USART0 CTL0 REN,
CTL2 DENR) but never sets up the DMA channel. We point DMA0 channel 4 (USART0 RX) at a 256-byte
ring in RAM, circular, no interrupts. Every 100 ms the tick reads what arrived. No vector table
or NVIC change. If anything turns the channel off, the next tick sets it up again.

Command line (from the bridge), checksum = XOR of every byte between '$' and '*', two hex digits:
  $FPC,<seq>,<op>,<chamber>,<temp C>,<minutes>*HH\n
    op P  ping (does this firmware take commands?)
       S  start chamber at temp for minutes (idle chamber only)
       X  stop chamber (always allowed; idle chamber = OK, nothing done)
       T  change the running target (not while annealing)
       M  set the minutes left of a running chamber (not while annealing)
  Unused fields are 0. chamber 0 = left, 1 = right.
Reply (always, one per command line):
  $FPA,<seq>,<code>\r\n
    0 OK, 1 bad line or checksum, 2 bad chamber, 3 temp out of range (45..flashed heat level),
    4 minutes out of range (1..2880), 5 chamber already running, 6 chamber not running,
    7 dryer reports a fault, 8 someone is using the panel menu, 9 unknown command, 10 annealing.

What a command does is what the panel does: START = the anneal module's proven start (Always On
off, chamber-changed flag, idle counter reset, time left, target via the firmware's own
0x08001118 call, which clamps 40..heat level). STOP = the factory long-press stop (time left back
to the saved setting, target 0, same call). Nothing is written to flash. Settings are not changed.
Every remote run has a time limit, so losing Wi-Fi never leaves a chamber heating forever.

Hook: the status line's call site in the on-screen calibration code (BL -> st_tick) is pointed
at cmd_tick, which calls st_tick and then reads commands.
Code 0x08009000-0x080097FF. RAM: RX ring 0x20001D00-0x20001DFF, state 0x20001E00-0x20001E7F.
"""
import re, struct, os, sys

J        = 0x08009000
J_END    = 0x08009800
RXB      = 0x20001D00          # DMA ring, 256 bytes
S        = 0x20001E00          # +0 rd, +1 len, +2 active, +4 ok count, +8 err count,
S_RD, S_LEN, S_ACT, S_OK, S_ERR, S_TEMP, S_MIN, S_LINE, S_ACK = 0, 1, 2, 4, 8, 0x0C, 0x0E, 0x10, 0x50
LINE_MAX = 63
USART    = 0x40013800
DMA_CH4  = 0x40020058          # CTL; CNT +4, PADDR +8, MADDR +0xC
RCU_AHB  = 0x40021014
TGT      = 0x20000550
POST_BLK = 0x2000054C
CNT      = 0x20000540          # time left s, 4 bytes per chamber
SETTINGS = 0x20000748          # saved half-hours at +5 (left) / +0xA (right)
CHFLAG   = 0x200004AE
IDLECNT  = 0x20000010
FAULT    = 0x20000168
PAGE     = 0x20000534          # 6 = normal screen (no SET page open)
MAXC     = 0x080010AC          # flashed heat level (setmax.py)
AN       = 0x20001A00          # anneal state: +0 setup field open, +0x20+0x20*ch phase
ST_TICK  = 0x08008400
WAIT     = 40000
MIN_T, MAX_MIN = 45, 2880

def m32(r, v): return f"movw {r}, #{v & 0xffff}\n    movt {r}, #{v >> 16}\n"

def asm(s_ao):
    return f"""
cmd_tick:
    push {{r3, r4, r5, r6, r7, r8, r9, r10, r11, lr}}
    bl #0x{ST_TICK:08X}
    {m32('r4', S)}    bl rx_check
    mov.w r5, #300
ct_loop:
    subs r5, r5, #1
    beq ct_out
    {m32('r0', DMA_CH4 + 4)}    ldr r0, [r0]
    rsb r0, r0, #256
    uxtb r0, r0
    ldrb r1, [r4, #{S_RD}]
    cmp r0, r1
    beq ct_out
    {m32('r2', RXB)}    ldrb r0, [r2, r1]
    adds r1, r1, #1
    strb r1, [r4, #{S_RD}]
    bl feed
    b ct_loop
ct_out:
    pop {{r3, r4, r5, r6, r7, r8, r9, r10, r11, pc}}

rx_check:
    {m32('r0', DMA_CH4)}    ldr r1, [r0]
    tst r1, #1
    beq rx_init
    {m32('r2', USART)}    ldr r1, [r2, #0x14]
    tst r1, #0x40
    beq rx_init
    ldr r1, [r2, #0x0C]
    tst r1, #4
    beq rx_init
    bx lr
rx_init:
    {m32('r2', USART)}    ldr r1, [r2, #0x0C]
    orr r1, r1, #4
    str r1, [r2, #0x0C]
    ldr r1, [r2, #0x14]
    orr r1, r1, #0x40
    str r1, [r2, #0x14]
    {m32('r3', RCU_AHB)}    ldr r1, [r3]
    orr r1, r1, #1
    str r1, [r3]
    movs r1, #0
    str r1, [r0]
    adds r1, r2, #4
    str r1, [r0, #8]
    {m32('r1', RXB)}    str r1, [r0, #0xC]
    mov.w r1, #256
    str r1, [r0, #4]
    movs r1, #0xA1
    str r1, [r0]
    movs r1, #0
    strb r1, [r4, #{S_RD}]
    strb r1, [r4, #{S_ACT}]
    bx lr

feed:
    cmp r0, #0x24
    bne f_1
    movs r1, #0
    strb r1, [r4, #{S_LEN}]
    movs r1, #1
    strb r1, [r4, #{S_ACT}]
    bx lr
f_1:
    ldrb r1, [r4, #{S_ACT}]
    cmp r1, #0
    beq f_ret
    cmp r0, #10
    beq f_end
    cmp r0, #13
    beq f_end
    ldrb r1, [r4, #{S_LEN}]
    cmp r1, #{LINE_MAX}
    bhs f_drop
    add r2, r4, #{S_LINE}
    strb r0, [r2, r1]
    adds r1, r1, #1
    strb r1, [r4, #{S_LEN}]
    bx lr
f_drop:
    movs r1, #0
    strb r1, [r4, #{S_ACT}]
    bx lr
f_end:
    movs r1, #0
    strb r1, [r4, #{S_ACT}]
    b process
f_ret:
    bx lr

process:
    push {{r5, r6, r7, r8, r9, r10, r11, lr}}
    movs r9, #0
    movs r10, #1
    ldrb r7, [r4, #{S_LEN}]
    cmp r7, #12
    blo p_reply
    add r6, r4, #{S_LINE}
    add r7, r7, r6
    ldrb r0, [r7, #-3]
    cmp r0, #0x2A
    bne p_reply
    sub r8, r7, #3
    movs r0, #0
    mov r1, r6
cs_l:
    cmp r1, r8
    bhs cs_d
    ldrb r2, [r1], #1
    eors r0, r0, r2
    b cs_l
cs_d:
    mov r11, r0
    ldrb r0, [r7, #-2]
    bl hexv
    mov r5, r0
    ldrb r0, [r7, #-1]
    bl hexv
    cmp r5, #15
    bhi p_reply
    cmp r0, #15
    bhi p_reply
    orr r0, r0, r5, lsl #4
    cmp r0, r11
    bne p_reply
    ldr r0, [r6]
    {m32('r1', 0x2C435046)}    cmp r0, r1
    bne p_reply
    adds r6, r6, #4
    bl num
    cmp r1, #0
    beq p_reply
    cmp r2, #0x2C
    bne p_reply
    mov r9, r0
    ldrb r5, [r6], #1
    ldrb r0, [r6], #1
    cmp r0, #0x2C
    bne p_reply
    bl num
    cmp r1, #0
    beq p_reply
    cmp r2, #0x2C
    bne p_reply
    mov r11, r0
    bl num
    cmp r1, #0
    beq p_reply
    cmp r2, #0x2C
    bne p_reply
    strh r0, [r4, #{S_TEMP}]
    bl num
    cmp r1, #0
    beq p_reply
    cmp r2, #0x2A
    bne p_reply
    strh r0, [r4, #{S_MIN}]
    movs r10, #2
    cmp r11, #1
    bhi p_reply
    movs r10, #0
    cmp r5, #0x50
    beq p_reply
    cmp r5, #0x58
    beq op_stop
    cmp r5, #0x53
    beq op_start
    cmp r5, #0x54
    beq op_temp
    cmp r5, #0x4D
    beq op_min
    movs r10, #9
    b p_reply

op_stop:
    {m32('r0', TGT)}    ldrb r0, [r0, r11]
    cmp r0, #0
    beq p_reply
    {m32('r0', SETTINGS)}    movs r1, #5
    mla r1, r11, r1, r1
    ldrb r0, [r0, r1]
    movw r1, #1800
    mul r0, r0, r1
    {m32('r1', CNT)}    str r0, [r1, r11, lsl #2]
    bl ao_off
    movs r1, #0
    bl set_tgt
    b p_reply

op_start:
    movs r10, #7
    {m32('r0', FAULT)}    ldrh r0, [r0]
    cmp r0, #0
    bne p_reply
    movs r10, #8
    {m32('r0', PAGE)}    ldrb r0, [r0]
    cmp r0, #6
    bne p_reply
    {m32('r0', AN)}    ldrb r0, [r0]
    cmp r0, #0
    bne p_reply
    movs r10, #5
    {m32('r0', TGT)}    ldrb r0, [r0, r11]
    cmp r0, #0
    bne p_reply
    bl chk_temp
    cmp r10, #0
    bne p_reply
    bl chk_min
    cmp r10, #0
    bne p_reply
    bl ao_off
    {m32('r0', IDLECNT)}    movs r1, #0
    str r1, [r0]
    bl set_cnt
    ldrh r1, [r4, #{S_TEMP}]
    bl set_tgt
    b p_reply

op_temp:
    bl chk_run
    cmp r10, #0
    bne p_reply
    bl chk_temp
    cmp r10, #0
    bne p_reply
    ldrh r1, [r4, #{S_TEMP}]
    bl set_tgt
    b p_reply

op_min:
    bl chk_run
    cmp r10, #0
    bne p_reply
    bl chk_min
    cmp r10, #0
    bne p_reply
    bl ao_off
    bl set_cnt
    b p_reply

p_reply:
    add r6, r4, #{S_ACK}
    movs r0, #0x24
    strb r0, [r6], #1
    movs r0, #0x46
    strb r0, [r6], #1
    movs r0, #0x50
    strb r0, [r6], #1
    movs r0, #0x41
    strb r0, [r6], #1
    movs r0, #0x2C
    strb r0, [r6], #1
    mov r0, r9
    bl put_udec
    movs r0, #0x2C
    strb r0, [r6], #1
    mov r0, r10
    bl put_udec
    movs r0, #13
    strb r0, [r6], #1
    movs r0, #10
    strb r0, [r6], #1
    add r7, r4, #{S_ACK}
    {m32('r8', USART)}pr_send:
    cmp r7, r6
    bhs pr_done
    {m32('r1', WAIT)}pr_wait:
    ldr r0, [r8]
    tst r0, #0x80
    bne pr_put
    subs r1, r1, #1
    bne pr_wait
    b pr_done
pr_put:
    ldrb r0, [r7], #1
    str r0, [r8, #4]
    b pr_send
pr_done:
    cmp r10, #0
    ite eq
    moveq r1, #{S_OK}
    movne r1, #{S_ERR}
    ldr r0, [r4, r1]
    adds r0, r0, #1
    str r0, [r4, r1]
    pop {{r5, r6, r7, r8, r9, r10, r11, pc}}

chk_run:
    movs r10, #6
    {m32('r0', TGT)}    ldrb r0, [r0, r11]
    cmp r0, #0
    beq cr_out
    movs r10, #10
    {m32('r0', AN + 0x20)}    add r0, r0, r11, lsl #5
    ldrb r0, [r0]
    cmp r0, #5
    beq cr_ok
    cmp r0, #2
    bhs cr_out
cr_ok:
    movs r10, #0
cr_out:
    bx lr

chk_temp:
    movs r10, #3
    ldrh r0, [r4, #{S_TEMP}]
    cmp r0, #{MIN_T}
    blo ck_out
    {m32('r1', MAXC)}    ldrb r1, [r1]
    cmp r0, r1
    bhi ck_out
    movs r10, #0
ck_out:
    bx lr

chk_min:
    movs r10, #4
    ldrh r0, [r4, #{S_MIN}]
    cmp r0, #1
    blo cm_out
    movw r1, #{MAX_MIN}
    cmp r0, r1
    bhi cm_out
    movs r10, #0
cm_out:
    bx lr

ao_off:
    {m32('r0', s_ao)}    movs r1, #0
    strb r1, [r0, r11]
    {m32('r0', CHFLAG)}    movs r1, #1
    strb r1, [r0, r11]
    bx lr

set_cnt:
    ldrh r0, [r4, #{S_MIN}]
    movs r1, #60
    mul r0, r0, r1
    {m32('r1', CNT)}    str r0, [r1, r11, lsl #2]
    bx lr

set_tgt:
    push {{r4, lr}}
    {m32('r2', TGT)}    strb r1, [r2, r11]
    movs r0, #0x81
    {m32('r1', POST_BLK)}    bl #0x08001118
    pop {{r4, pc}}

num:
    movs r0, #0
    movs r1, #0
n_l:
    cmp r6, r8
    bhi n_bad
    ldrb r2, [r6], #1
    cmp r2, #0x2C
    beq n_end
    cmp r2, #0x2A
    beq n_end
    subs r3, r2, #0x30
    cmp r3, #9
    bhi n_bad
    cmp r1, #5
    bhs n_bad
    adds r1, r1, #1
    movs r2, #10
    mla r0, r0, r2, r3
    b n_l
n_end:
    cmp r1, #0
    beq n_bad
    movs r1, #1
    bx lr
n_bad:
    movs r1, #0
    bx lr

hexv:
    subs r1, r0, #0x30
    cmp r1, #9
    bls hv_ok
    orr r0, r0, #0x20
    subs r1, r0, #0x61
    cmp r1, #5
    bhi hv_bad
    adds r1, r1, #10
hv_ok:
    mov r0, r1
    bx lr
hv_bad:
    movs r0, #0xFF
    bx lr

put_udec:
    push {{r4, r5, lr}}
    sub sp, sp, #12
    mov r4, sp
    movs r5, #10
pd_loop:
    udiv r1, r0, r5
    mls r2, r1, r5, r0
    adds r2, r2, #0x30
    strb r2, [r4], #1
    movs r0, r1
    cmp r0, #0
    bne pd_loop
pd_out:
    ldrb r2, [r4, #-1]!
    strb r2, [r6], #1
    cmp r4, sp
    bne pd_out
    add sp, sp, #12
    pop {{r4, r5, pc}}
"""

def _udiv(m):
    rd, rn, rm = (int(x) for x in m.groups())
    hw1, hw2 = 0xFBB0 | rn, 0xF0F0 | (rd << 8) | rm
    return '.byte ' + ', '.join(f'0x{b:02x}' for b in struct.pack('<HH', hw1, hw2))

def assemble():
    from keystone import Ks, KS_ARCH_ARM, KS_MODE_THUMB
    import oscal_build as ob
    src = re.sub(r'udiv r(\d+), r(\d+), r(\d+)', _udiv, asm(ob.CS + ob.S_AO))
    ks = Ks(KS_ARCH_ARM, KS_MODE_THUMB)
    code = bytes(ks.asm(src, J)[0])
    code = ob.fix_abs_branches(code, J, src)
    assert J + len(code) <= J_END, hex(len(code))
    return code

def build():
    """(code, sites) for an on-screen calibration image of this kit that has the status line:
    sites = {file offset: (status-line bytes, patched bytes)}: the one BL in the on-screen
    calibration code that calls st_tick is pointed at cmd_tick (which calls st_tick first)."""
    import oscal_build as ob
    import mkimg
    import uartstat_build as ub
    assert ub.ST == ST_TICK
    code = assemble()
    img = bytearray(mkimg.oscal())
    ucode, usites = ub.build()
    (off, (old, new)), = usites.items()
    site = off + 0x08000000
    assert ob.enc_branch(site, ST_TICK, True) == new
    return code, {off: (new, ob.enc_branch(site, J, True))}


# ---- host side (bridge / Pi) ----
CODES = {0: 'OK', 1: 'bad line or checksum', 2: 'bad chamber', 3: 'temperature out of range',
         4: 'minutes out of range', 5: 'chamber already running', 6: 'chamber not running',
         7: 'dryer reports a fault', 8: 'panel menu in use', 9: 'unknown command', 10: 'annealing'}

def line(seq, op, ch=0, temp=0, minutes=0):
    body = f"FPC,{seq},{op},{ch},{temp},{minutes}"
    cs = 0
    for c in body.encode(): cs ^= c
    return f"${body}*{cs:02X}\n".encode()
