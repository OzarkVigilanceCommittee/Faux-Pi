# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Faux Pi commands on the J26 serial port (DEV, emulation-tested). Source for tools/j26cmd.py.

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
    -- test controls (command set 2) --
    Q  query: replies $FPA,<seq>,0,<set>,<heat level C>,<faults>,<panel page>,<cal menu state>,<left points>,<right points>,
       <left safety stop>,<right safety stop>,<left limit test C>,<right limit test C> (last four: set 4)
    C  calibrate the chamber at its current reading: <temp C> = the probe reading in TENTHS of a
       degree (744 = 74.4 C, 200..1100). Same result as the on-screen CAL menu (one point at the
       current sensor reading, so the screen then shows the probe reading) and the same flash write
       (record page 0x0801F000, crc checked at start-up). Refused (8) while the panel or the
       CAL/Faux Pi menu is open; refused (14) if the change is outside the on-screen limits
       (-8..+15 C at this point). Exact to 0.1 C, where the screen rounds to 1 C.
    K  list a chamber's calibration points: one line per point
       $FPK,<seq>,<chamber>,<n>,<sensor C x10>,<correction C x10>, then $FPA,<seq>,0,<points>
    Z  clear a chamber's calibration points (same as the on-screen UP+DOWN hold in CAL);
       <minutes> must be 4321 (confirm number), else 13
    B  restart the dryer (same as unplugging it: clears E3 and every other latched fault; any
       running chamber stops); <minutes> must be 4321. Replies OK first, then restarts.
    E  heater limit test (command set 4; needs the safety stops, guard_build.py): <temp C> = heater element
       limit for this run, 130..136 C, 0 = back to normal. Only for a running chamber set to 90 C or more.
       Gone when the chamber stops, when its setting goes under 90 C and after a restart. Never saved.
       At 137 C the dryer stops the chamber.
    W  heater limit map (command set 5): <temp C> = fixed power in %, 15..100, 0 = back to normal control. Same
       conditions as E. Ends by itself 60 s after the last W, at 135 C, and near the setting. Never saved.
    H  heater watch and heater test (command set 5): <temp C> = 0 ask, 1 start the heater test on an idle, cool
       chamber (<minutes> must be 4321), 2 stop it, 3 practice cutout (heat off for 40 s on a running chamber, as if
       the heater had switched itself off), 4 forget the learned limits (<minutes> must be 4321). Replies
       $FPA,<seq>,<code>,<limit heating hard C>,<limit holding C>,<test: 0 not done, 1 passed, 2 holds less>,
       <held C>,<1 = test running>,<cutouts this run>.
  S is refused (15) while a safety stop is showing; X clears it (so does any key press on the dryer).
  Unused fields are 0. chamber 0 = left, 1 = right.
  P replies $FPA,<seq>,0,<set>: set = command set (2 = with the test controls, 3 = remote panel, 4 = heater limit test, 5 = fixed power, heater watch and test; set 1 sends no number).
Reply (always, one per command line):
  $FPA,<seq>,<code>\r\n
    0 OK, 1 bad line or checksum, 2 bad chamber, 3 temp out of range (45..flashed heat level),
    4 minutes out of range (1..2880), 5 chamber already running, 6 chamber not running,
    7 dryer reports a fault, 8 someone is using the panel menu, 9 unknown command, 10 annealing,
    12 saving to flash failed, 13 confirm number missing, 14 calibration change too big.
    15 a safety stop is showing (stop the chamber first), 16 limit test needs a setting of 90 C or more,
    17 chamber too warm to start the heater test (it must be under 50 C).
    (11 is used only by the laptop logger, for its own 48-hour remote limit.)

What a command does is what the panel does: START = the anneal module's proven start (Always On
off, chamber-changed flag, idle counter reset, time left, target via the firmware's own
0x08001118 call, which clamps 40..heat level). STOP = the factory long-press stop (time left back
to the saved setting, target 0, same call). Nothing is written to flash. Settings are not changed.
Every remote run has a time limit, so losing Wi-Fi never leaves a chamber heating forever.
Only C and Z write flash, and only the on-screen calibration's own record page, with its own
routine (erase + write with interrupts off, as the CAL menu does). Power lost during that write
leaves a record whose crc fails: the dryer then starts with no points, as if cleared.

Hook: the status line's call site in the on-screen calibration code (BL -> st_tick) is pointed
at cmd_tick, which calls st_tick and then reads commands.
Code 0x0800B000-0x0800CFFF (commands), 0x0800D000-0x0800DFFF (remote panel); 0x0800A000-0x0800AFFF
is kept free for heat control, 0x08009000-0x080097FF (the old place) for the status line. RAM: RX ring 0x20001D00-0x20001DFF, state 0x20001E00-0x20001E8F.
"""
import re, struct, os, sys

J        = 0x0800B000          # 8 KB for commands (V8.11.dev / V8.12.dev: 2 KB at 0x08009000)
J_END    = 0x0800D000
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
# test controls (command set 2): the on-screen calibration's own state, record and routines
CMDVER   = 5
CS       = 0x20001800          # on-screen calibration RAM state (oscal_build.CS)
CS_MAGIC = 0xCA1B0001
CS_STATE, CS_SLAST, CS_TNOK, REC_OFF = 0x04, 0x18, 0x20, 0x40
STRIDE   = 12 * 8              # points per chamber in the record
DATA     = 0x08007800          # on-screen calibration constants
D_C50, D_DMIN, D_DMAX, D_KMIN, D_KMAX = 0x18, 0x28, 0x2C, 0x30, 0x34
CAL_LO, CAL_HI = 200, 1100     # probe reading in tenths of a degree C: 20.0 .. 110.0
GUARD    = 0x20002000 + 16    # safety stops: per-chamber state (guard_build.RAM + C0), 84 bytes each
G_STRIDE, G_STOP, G_LIM, G_FIX = 88, 16, 17, 19
FIX_LEFT = 0x20002000 + 12     # 2 x 16 bit: ticks of fixed power left
FIX_LO, FIX_TICKS = 15, 600
HEAT_CMD = 0x0800A000 + 20     # heater watch and heater test: entry in the safety stops' code (guard_build.HEAT_CMD) ...
HEAT_ANS = 0x20002200 + 604    # ... and its six answer bytes (heat.h)
LIM_LO, LIM_HI, LIM_SET = 130, 136, 90
CONFIRM  = 4321                # minutes field for Z (clear points) and B (restart)

def m32(r, v): return f"movw {r}, #{v & 0xffff}\n    movt {r}, #{v >> 16}\n"

def asm(s_ao, L_INTERP=0x08007000, L_ADD=0x08007000, L_SAVE=0x08007000):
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
    bl #0x{EXT + 4:08X}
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
    usat r0, #16, r0
    strh r0, [r4, #{S_TEMP}]
    bl num
    cmp r1, #0
    beq p_reply
    cmp r2, #0x2A
    bne p_reply
    usat r0, #16, r0
    strh r0, [r4, #{S_MIN}]
    movs r10, #2
    cmp r11, #1
    bhi p_reply
    movs r10, #0
    cmp r5, #0x50
    beq op_ping
    cmp r5, #0x51
    beq op_query
    cmp r5, #0x43
    beq op_cal
    cmp r5, #0x4B
    beq op_table
    cmp r5, #0x5A
    beq op_clear
    cmp r5, #0x42
    beq op_boot
    cmp r5, #0x58
    beq op_stop
    cmp r5, #0x53
    beq op_start
    cmp r5, #0x54
    beq op_temp
    cmp r5, #0x4D
    beq op_min
    cmp r5, #0x45
    beq op_elem
    cmp r5, #0x57
    beq op_power
    cmp r5, #0x48
    beq op_heat
    bl #0x{EXT:08X}
    b p_reply

op_elem:
    bl chk_run
    cmp r10, #0
    bne p_reply
    ldrh r7, [r4, #{S_TEMP}]
    cmp r7, #0
    beq oe_set
    movs r10, #3
    cmp r7, #{LIM_LO}
    blo p_reply
    cmp r7, #{LIM_HI}
    bhi p_reply
    movs r10, #16
    {m32('r0', TGT)}    ldrb r0, [r0, r11]
    cmp r0, #{LIM_SET}
    blo p_reply
oe_set:
    movs r10, #0
    bl guard_at
    strb r7, [r0, #{G_LIM}]
    b p_reply

op_power:
    bl chk_run
    cmp r10, #0
    bne p_reply
    ldrh r7, [r4, #{S_TEMP}]
    cmp r7, #0
    beq ow_set
    movs r10, #3
    cmp r7, #{FIX_LO}
    blo p_reply
    cmp r7, #100
    bhi p_reply
    movs r10, #16
    {m32('r0', TGT)}    ldrb r0, [r0, r11]
    cmp r0, #{LIM_SET}
    blo p_reply
ow_set:
    movs r10, #0
    {m32('r0', FIX_LEFT)}    mov.w r1, #{FIX_TICKS}
    strh r1, [r0, r11, lsl #1]
    bl guard_at
    strb r7, [r0, #{G_FIX}]
    b p_reply

op_heat:
    mov r0, r11
    ldrh r1, [r4, #{S_TEMP}]
    ldrh r2, [r4, #{S_MIN}]
    bl #0x{HEAT_CMD:08X}
    mov r10, r0
    movs r0, #0x41
    bl hdr
    mov r0, r10
    bl put_cdec
    movs r7, #0
oh_next:
    {m32('r0', HEAT_ANS)}    ldrb r0, [r0, r7]
    bl put_cdec
    adds r7, r7, #1
    cmp r7, #6
    blo oh_next
    b p_send

guard_at:
    {m32('r0', GUARD)}    movs r1, #{G_STRIDE}
    mla r0, r1, r11, r0
    bx lr

op_stop:
    bl guard_at
    movs r1, #0
    strb r1, [r0, #{G_STOP}]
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
    movs r10, #15
    bl guard_at
    ldrb r0, [r0, #{G_STOP}]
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
    movs r0, #0x41
    bl hdr
    mov r0, r10
    bl put_cdec
p_send:
    bl send_line
    cmp r10, #0
    ite eq
    moveq r1, #{S_OK}
    movne r1, #{S_ERR}
    ldr r0, [r4, r1]
    adds r0, r0, #1
    str r0, [r4, r1]
    pop {{r5, r6, r7, r8, r9, r10, r11, pc}}

op_ping:
    movs r0, #0x41
    bl hdr
    mov r0, r10
    bl put_cdec
    movs r0, #{CMDVER}
    bl put_cdec
    b p_send

op_query:
    movs r0, #0x41
    bl hdr
    mov r0, r10
    bl put_cdec
    movs r0, #{CMDVER}
    bl put_cdec
    {m32('r0', MAXC)}    ldrb r0, [r0]
    bl put_cdec
    {m32('r0', FAULT)}    ldrh r0, [r0]
    bl put_cdec
    {m32('r0', PAGE)}    ldrb r0, [r0]
    bl put_cdec
    {m32('r7', CS)}    ldrb r0, [r7, #{CS_STATE}]
    bl put_cdec
    ldrb r0, [r7, #{REC_OFF + 4}]
    bl put_cdec
    ldrb r0, [r7, #{REC_OFF + 5}]
    bl put_cdec
    {m32('r7', GUARD)}    ldrb r0, [r7, #{G_STOP}]
    bl put_cdec
    ldrb r0, [r7, #{G_STOP + G_STRIDE}]
    bl put_cdec
    ldrb r0, [r7, #{G_LIM}]
    bl put_cdec
    ldrb r0, [r7, #{G_LIM + G_STRIDE}]
    bl put_cdec
    b p_send

op_cal:
    bl busy_chk
    cmp r10, #0
    bne p_reply
    movs r10, #3
    ldrh r0, [r4, #{S_TEMP}]
    cmp r0, #{CAL_LO}
    blo p_reply
    movw r1, #{CAL_HI}
    cmp r0, r1
    bhi p_reply
    movs r10, #14
    vmov s0, r0
    vcvt.f32.u32 s0, s0
    vmov.f32 s1, #10.0
    vdiv.f32 s6, s0, s1
    vmov.f32 s1, #2.0
    vsub.f32 s6, s6, s1
    {m32('r7', CS)}    add r1, r7, #{CS_TNOK}
    add r1, r1, r11, lsl #2
    vldr s1, [r1]
    vsub.f32 s6, s6, s1
    {m32('r8', DATA)}    vldr s1, [r8, #{D_KMIN}]
    vcmpe.f32 s6, s1
    vmrs APSR_nzcv, fpscr
    blt p_reply
    vldr s1, [r8, #{D_KMAX}]
    vcmpe.f32 s6, s1
    vmrs APSR_nzcv, fpscr
    bgt p_reply
    add r1, r7, #{CS_SLAST}
    add r1, r1, r11, lsl #2
    vldr s7, [r1]
    mov r0, r11
    vmov.f32 s0, s7
    bl #0x{L_INTERP:08X}
    vmov.f32 s8, s6
    vadd.f32 s6, s0, s6
    vldr s1, [r8, #{D_DMIN}]
    vcmpe.f32 s6, s1
    vmrs APSR_nzcv, fpscr
    blt p_reply
    vldr s1, [r8, #{D_DMAX}]
    vcmpe.f32 s6, s1
    vmrs APSR_nzcv, fpscr
    bgt p_reply
    mov r0, r11
    vmov.f32 s0, s7
    vmov.f32 s1, s6
    bl #0x{L_ADD:08X}
    add r1, r7, #{CS_TNOK}
    add r1, r1, r11, lsl #2
    vldr s1, [r1]
    vadd.f32 s1, s1, s8
    vstr s1, [r1]
    b save_reply

op_clear:
    bl busy_chk
    cmp r10, #0
    bne p_reply
    bl confirm
    cmp r10, #0
    bne p_reply
    {m32('r7', CS + REC_OFF + 4)}    movs r0, #0
    strb r0, [r7, r11]
save_reply:
    bl #0x{L_SAVE:08X}
    movs r10, #0
    cmp r0, #0
    it ne
    movne r10, #12
    b p_reply

op_table:
    {m32('r8', CS + REC_OFF)}    add r1, r8, #4
    ldrb r5, [r1, r11]
    add r8, r8, #8
    cmp r11, #0
    it ne
    addne r8, r8, #{STRIDE}
    movs r7, #0
tb_loop:
    cmp r7, r5
    bhs tb_done
    movs r0, #0x4B
    bl hdr
    mov r0, r11
    bl put_cdec
    mov r0, r7
    bl put_cdec
    add r1, r8, r7, lsl #3
    vldr s0, [r1]
    bl put_ften
    add r1, r8, r7, lsl #3
    vldr s0, [r1, #4]
    bl put_ften
    bl send_line
    adds r7, r7, #1
    b tb_loop
tb_done:
    movs r0, #0x41
    bl hdr
    mov r0, r10
    bl put_cdec
    mov r0, r5
    bl put_cdec
    b p_send

op_boot:
    bl confirm
    cmp r10, #0
    bne p_reply
    movs r0, #0x41
    bl hdr
    mov r0, r10
    bl put_cdec
    bl send_line
    {m32('r3', USART)}    {m32('r1', WAIT)}bt_wait:
    ldr r0, [r3]
    tst r0, #0x40
    bne bt_go
    subs r1, r1, #1
    bne bt_wait
bt_go:
    dsb sy
    {m32('r0', 0xE000ED0C)}    {m32('r1', 0x05FA0004)}    str r1, [r0]
    dsb sy
bt_spin:
    b bt_spin

busy_chk:
    movs r10, #8
    {m32('r0', PAGE)}    ldrb r0, [r0]
    cmp r0, #6
    bne bk_out
    {m32('r1', CS)}    ldr r0, [r1]
    {m32('r2', CS_MAGIC)}    cmp r0, r2
    bne bk_out
    ldrb r0, [r1, #{CS_STATE}]
    cmp r0, #0
    bne bk_out
    {m32('r0', AN)}    ldrb r0, [r0]
    cmp r0, #0
    bne bk_out
    movs r10, #0
bk_out:
    bx lr

confirm:
    movs r10, #13
    ldrh r0, [r4, #{S_MIN}]
    movw r1, #{CONFIRM}
    cmp r0, r1
    bne cf_out
    movs r10, #0
cf_out:
    bx lr

hdr:
    push {{lr}}
    add r6, r4, #{S_ACK}
    movs r1, #0x24
    strb r1, [r6], #1
    movs r1, #0x46
    strb r1, [r6], #1
    movs r1, #0x50
    strb r1, [r6], #1
    strb r0, [r6], #1
    mov r0, r9
    bl put_cdec
    pop {{pc}}

put_ften:
    vmov.f32 s1, #10.0
    vmul.f32 s0, s0, s1
    vcvtr.s32.f32 s0, s0
    vmov r0, s0
put_cdec:
    push {{lr}}
    movs r1, #0x2C
    strb r1, [r6], #1
    cmp r0, #0
    bge pc_pos
    movs r1, #0x2D
    strb r1, [r6], #1
    rsbs r0, r0, #0
pc_pos:
    bl put_udec
    pop {{pc}}

send_line:
    movs r0, #13
    strb r0, [r6], #1
    movs r0, #10
    strb r0, [r6], #1
    add r2, r4, #{S_ACK}
    {m32('r3', USART)}sl_next:
    cmp r2, r6
    bhs sl_done
    {m32('r1', WAIT)}sl_wait:
    ldr r0, [r3]
    tst r0, #0x80
    bne sl_put
    subs r1, r1, #1
    bne sl_wait
    b sl_done
sl_put:
    ldrb r0, [r2], #1
    str r0, [r3, #4]
    b sl_next
sl_done:
    bx lr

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
    assert (ob.CS, ob.CS_MAGIC, ob.DATA, ob.STRIDE, ob.REC - ob.CS) == (CS, CS_MAGIC, DATA, STRIDE, REC_OFF)
    assert (ob.S_STATE, ob.S_SLAST, ob.S_TNOK, ob.ST_IDLE) == (CS_STATE, CS_SLAST, CS_TNOK, 0)
    assert (ob.D_C50, ob.D_DMIN, ob.D_DMAX, ob.D_KMIN, ob.D_KMAX) == (D_C50, D_DMIN, D_DMAX, D_KMIN, D_KMAX)
    assert ob.DISP_ADD == 2.0
    import guard_build as gb
    assert (HEAT_CMD, HEAT_ANS) == (gb.CODE + gb.HEAT_CMD, gb.HEAT + gb.H_ANS)
    assert (gb.RAM + gb.C0, gb.STRIDE, gb.C_STOP, gb.C_LIM, gb.LIM_LO, gb.LIM_HI, gb.LIM_SET) == (GUARD, G_STRIDE, G_STOP, G_LIM, LIM_LO, LIM_HI, LIM_SET)
    _, lab = ob.assemble()
    src = re.sub(r'udiv r(\d+), r(\d+), r(\d+)', _udiv,
                 asm(ob.CS + ob.S_AO, lab['interp'], lab['add_point'], lab['save_flash']))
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
         7: 'dryer reports a fault', 8: 'panel menu in use', 9: 'unknown command', 10: 'annealing',
         12: 'saving to flash failed', 13: 'needs the confirm number', 14: 'calibration change too big',
         15: 'safety stop showing: stop the chamber first', 16: 'limit test needs a setting of 90 C or more',
         17: 'chamber too warm for the heater test'}

def line(seq, op, ch=0, temp=0, minutes=0):
    body = f"FPC,{seq},{op},{ch},{temp},{minutes}"
    cs = 0
    for c in body.encode(): cs ^= c
    return f"${body}*{cs:02X}\n".encode()


# ---- command set 3: remote panel (second code block, 0x0800D000) ----
# Y  keys: <temp C> field = key mask (1 L/R, 2 DOWN, 4 UP, 8 SET; 0 = let go of all),
#          <minutes> field = auto let-go in 100 ms ticks (0 = 30 = 3 s; at least 2, at most 50).
#          The change reaches the keys 50 ms after the tick that read the command, mid-way between
#          two 100 ms panel ticks like a finger (a change right at the tick is eaten by the factory). The dryer reads
#          the mask OR'd onto its own touch-key pins in its one pin-read routine (0x0800410C), so a
#          remote press, hold or UP+DOWN chord is exactly a finger on the panel. Sending Y again
#          before the time runs out keeps the keys held (the laptop repeats it every second).
# L  screen: <minutes> field = how long to send the screen (0 = stop, 1..60 min, else 4). While on,
#          the dryer sends $FPL,<40 hex digits> = the 20 bytes it last sent to its LCD driver chip,
#          whenever they change and at least once a second.
# Nothing is written to flash. With no Y and no L the dryer behaves exactly as command set 2.
EXT      = 0x0800D000          # 4 KB for the remote panel
EXT_END  = 0x0800E000
RP       = 0x20001F00          # +0 magic, +4 keys, +5 key ticks, +6 screen ticks (u16), +8 age,
RP_MAGIC = 0x4C4E5052          # +0x0C last sent frame, +0x20 frame, +0x34 line
RP_KEYS, RP_KT, RP_ST, RP_AGE, RP_LAST, RP_FRAME, RP_LINE = 4, 5, 6, 8, 0x0C, 0x20, 0x34
RP_PMS, RP_PM, RP_PF = 0x70, 0x74, 0x75   # pending key change: due time (ms), mask, flag
MS       = 0x20000020          # factory SysTick millisecond counter
KEY_DELAY = 50                 # ms: key changes land mid-way between two 100 ms panel ticks, like a
                               # finger would (a change made right at the tick is eaten by the factory)
KEY_TICKS_DEF, KEY_TICKS_MAX, SCREEN_MAX_MIN = 30, 50, 60
GPIO_GET = 0x0800410C          # factory gpio_input_bit_get: ldr r0,[r0,#8]; ands r0,r1; it ne; movne r0,#1; bx lr
GPIOA    = 0x40010800
LCD_SEND = 0x08002F6E          # factory LCD frame send: push {r4,r5,r6,lr}; mov r5,r0; ...
SITE_GPIO = (GPIO_GET - 0x08000000, bytes.fromhex('80680840'))
SITE_LCD  = (LCD_SEND - 0x08000000, bytes.fromhex('70b50546'))

def ext_asm():
    return f"""
    b.w rp_op
    b.w rp_tick
    b.w rp_gpio
    b.w rp_lcd

rp_op:
    movs r10, #9
    cmp r5, #0x59
    beq rp_keys
    cmp r5, #0x4C
    beq rp_screen
    bx lr
rp_keys:
    push {{lr}}
    bl rp_base
    movs r10, #3
    ldrh r0, [r4, #{S_TEMP}]
    cmp r0, #15
    bhi rk_out
    and r1, r0, #9                       // L/R + SET: the factory shows its version and stands still for 1 s
    cmp r1, #9                           // a pass, so the let-go timer would take 36 s instead of 3: refused
    beq rk_out
    ldrh r1, [r4, #{S_MIN}]
    cmp r1, #0
    it eq
    moveq r1, #{KEY_TICKS_DEF}
    cmp r1, #2
    it lo
    movlo r1, #2
    cmp r1, #{KEY_TICKS_MAX}
    it hi
    movhi r1, #{KEY_TICKS_MAX}
    strb r1, [r2, #{RP_KT}]
    bl rp_pend
    movs r10, #0
rk_out:
    pop {{pc}}
rp_screen:
    push {{lr}}
    bl rp_base
    movs r10, #4
    ldrh r1, [r4, #{S_MIN}]
    cmp r1, #{SCREEN_MAX_MIN}
    bhi rs_out
    movw r0, #600
    mul r1, r1, r0
    strh r1, [r2, #{RP_ST}]
    movs r0, #0xFF
    strb r0, [r2, #{RP_AGE}]
    movs r10, #0
rs_out:
    pop {{pc}}

rp_base:
    {m32('r2', RP)}    ldr r0, [r2]
    {m32('r1', RP_MAGIC)}    cmp r0, r1
    beq rb_ok
    str r1, [r2]
    movs r0, #0
    str r0, [r2, #4]
    str r0, [r2, #8]
    str r0, [r2, #{RP_PM}]
rb_ok:
    bx lr

rp_pend:
    {m32('r3', MS)}    ldr r3, [r3]
    adds r3, r3, #{KEY_DELAY}
    str r3, [r2, #{RP_PMS}]
    strb r0, [r2, #{RP_PM}]
    movs r3, #1
    strb r3, [r2, #{RP_PF}]
    bx lr

rp_tick:
    push {{r4, r5, r6, lr}}
    bl rp_base
    mov r4, r2
    ldrb r0, [r4, #{RP_KT}]
    cmp r0, #0
    beq rt_st
    subs r0, r0, #1
    strb r0, [r4, #{RP_KT}]
    cmp r0, #0
    bne rt_st
    mov r2, r4
    bl rp_pend
rt_st:
    ldrh r0, [r4, #{RP_ST}]
    cmp r0, #0
    beq rt_out
    subs r0, r0, #1
    strh r0, [r4, #{RP_ST}]
    ldrb r5, [r4, #{RP_AGE}]
    cmp r5, #9
    bhs rt_send
    movs r1, #0
rt_cmp:
    adds r2, r4, r1
    ldrb r3, [r2, #{RP_LAST}]
    ldrb r2, [r2, #{RP_FRAME}]
    cmp r2, r3
    bne rt_send
    adds r1, r1, #1
    cmp r1, #20
    blt rt_cmp
    adds r5, r5, #1
    strb r5, [r4, #{RP_AGE}]
    b rt_out
rt_send:
    movs r0, #0
    strb r0, [r4, #{RP_AGE}]
    add r6, r4, #{RP_LINE}
    mov r5, r6
    movs r0, #0x24
    strb r0, [r6], #1
    movs r0, #0x46
    strb r0, [r6], #1
    movs r0, #0x50
    strb r0, [r6], #1
    movs r0, #0x4C
    strb r0, [r6], #1
    movs r0, #0x2C
    strb r0, [r6], #1
    movs r1, #0
rt_hex:
    adds r2, r4, r1
    ldrb r0, [r2, #{RP_FRAME}]
    strb r0, [r2, #{RP_LAST}]
    lsrs r3, r0, #4
    bl hexd
    and r3, r0, #15
    bl hexd
    adds r1, r1, #1
    cmp r1, #20
    blt rt_hex
    movs r0, #13
    strb r0, [r6], #1
    movs r0, #10
    strb r0, [r6], #1
    {m32('r3', USART)}rt_next:
    cmp r5, r6
    bhs rt_out
    {m32('r1', WAIT)}rt_wait:
    ldr r0, [r3]
    tst r0, #0x80
    bne rt_put
    subs r1, r1, #1
    bne rt_wait
    b rt_out
rt_put:
    ldrb r0, [r5], #1
    str r0, [r3, #4]
    b rt_next
rt_out:
    pop {{r4, r5, r6, pc}}

hexd:
    cmp r3, #10
    ite lo
    addlo r3, r3, #0x30
    addhs r3, r3, #0x37
    strb r3, [r6], #1
    bx lr

rp_gpio:
    push {{r2, r3, r12}}
    ldr r2, [r0, #8]
    {m32('r3', GPIOA)}    cmp r0, r3
    bne rg_go
    {m32('r3', RP)}    ldr r0, [r3]
    {m32('r12', RP_MAGIC)}    cmp r0, r12
    bne rg_go
    ldrb r0, [r3, #{RP_PF}]
    cmp r0, #0
    beq rg_keys
    {m32('r12', MS)}    ldr r12, [r12]
    ldr r0, [r3, #{RP_PMS}]
    subs r12, r12, r0
    bmi rg_keys
    ldrb r0, [r3, #{RP_PM}]
    strb r0, [r3, #{RP_KEYS}]
    movs r0, #0
    strb r0, [r3, #{RP_PF}]
rg_keys:
    ldrb r0, [r3, #{RP_KEYS}]
    and r0, r0, #15
    orr r2, r2, r0, lsl #2
rg_go:
    ands r0, r2, r1
    pop {{r2, r3, r12}}
    b.w #0x{GPIO_GET + 4:08X}

rp_lcd:
    push {{r1, r2, r3}}
    {m32('r2', RP + RP_FRAME)}    movs r1, #0
rl_l:
    ldrb r3, [r0, r1]
    strb r3, [r2, r1]
    adds r1, r1, #1
    cmp r1, #20
    blt rl_l
    pop {{r1, r2, r3}}
    push {{r4, r5, r6, lr}}
    mov r5, r0
    b.w #0x{LCD_SEND + 4:08X}
"""

def assemble_ext():
    from keystone import Ks, KS_ARCH_ARM, KS_MODE_THUMB
    import oscal_build as ob
    src = ext_asm()
    code = bytes(Ks(KS_ARCH_ARM, KS_MODE_THUMB).asm(src, EXT)[0])
    code = ob.fix_abs_branches(code, EXT, src)
    assert EXT + len(code) <= EXT_END, hex(len(code))
    return code

def ext_sites():
    """{file offset: (factory bytes, patched bytes)} for the two hooks the remote panel needs."""
    import oscal_build as ob
    tab = {GPIO_GET: EXT + 8, LCD_SEND: EXT + 12}
    out = {}
    for (off, old), site in ((SITE_GPIO, GPIO_GET), (SITE_LCD, LCD_SEND)):
        out[off] = (old, ob.enc_branch(site, tab[site], False))
    return out
