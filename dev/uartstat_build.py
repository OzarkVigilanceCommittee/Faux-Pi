# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Faux Pi status lines on the J26 serial port, FULL edition (DEV, emulation-tested). Source for tools/uartstat.py.

Roadmap Stage 2 ("Faux Pi talks on J26"). Every 100 ms screen tick the dryer may send one text line
on its serial port (USART0 remapped to PB6 TX / PB7 RX, chip pins 42/43, the factory's own setup:
115200 baud, 8N1). Ten ticks make one cycle (about 1.05 s). Send-only; nothing is read, nothing is
written to flash, heater control is untouched. Each byte waits for the transmitter with a time
limit, so a dead port can't hang the dryer; no line is longer than about 130 bytes (11 ms).

Lines (comma separated; temperatures in tenths of a degree C unless named otherwise):
  tick 0  $FP1  the original summary, same 16 fields as before (uptime is now the dryer's real
                seconds since power-up, from its millisecond clock):
          $FP1,<uptime s>,<faults>, then per chamber (L then R): <air>,<heater>,<target C>,
                <heater power %>,<RH %>,<time left s>,<anneal phase>
  tick 2  $FP2,0  left chamber detail     tick 5  $FP2,1  right chamber detail
          $FP2,<ch>,<ms>,<air>,<air factory>,<rh x10>,<aht status>,<heater>,<heater filtered>,
                <ntc adc>,<ntc ohms>,<setting C>,<target C>,<regulate to C>,<warm-up>,<trend>,
                <factory power 0-800>,<heater output 0-800>,<fan>,<running>,<time left s>
            air          = the calibrated chamber reading the firmware regulates on
            air factory  = the same sensor through the factory formula (no Faux Pi calibration)
            rh x10, aht status = the AHT30's own humidity and status byte
            heater / heater filtered = heater element NTC; ntc adc = its raw ADC count (0-4095);
            ntc ohms = its resistance as the firmware computed it
            target C = setting after the firmware's 40..heat-level clamp; regulate to = target - 2
            warm-up = 1 during the factory's full-power start; trend = the factory's rise/sideway/
            decline code (the "BOXn: ... now!!" words); factory power = the factory PID's own
            answer; heater output = what actually drives the heater (PWM compare, 800 = 100 %);
            fan = fan output pin; running = factory chamber-running flag
  tick 3  $FP3,0  left control detail     tick 6  $FP3,1  right control detail
          $FP3,<ch>,<ms>,<cc element C>,<cc air C>,<cc sensor C>,<cc room C>,
                <cc peak ahead C>,<cc power x1000>,<cc mode>,<anneal phase>,<anneal target C>,
                <anneal goal C>,<anneal soak half-hours>,<anneal step ticks>,<anneal hold s>,
                <anneal soak s>
            cc = Convection Cooking 2's model of the chamber (element, air, sensor), the room
            temperature it has learned, the highest reading it predicts for the next 4 min,
            its power and mode (1 start, 2 drive, 3 coast, 4 element limit, 5 over limit)
  tick 8  $FP4  system
          $FP4,<ms>,<faults>,<selected chamber>,<screen page>,<keys hex>,<settings hex>,
                <port B outputs hex>,<j26 commands state hex>
  ticks 7 and 9  $FPR  raw memory, 32 bytes a line, going round every firmware state area that
          matters (factory sensors/control/timers/settings, calibration, annealing, Convection
          Cooking, J26 commands) about every 25 s:   $FPR,<address hex>,<64 hex digits>

How it hooks in: the on-screen calibration code's 100 ms UI hook calls ann_tick; that call is
pointed at st_tick (via the J26 commands' cmd_tick when that is in), which calls ann_tick first
and then sends this tick's line. A table in flash says what each line holds; a small reader walks
it, so the code stays small.

Code at 0x08008400, table at 0x08008680 (free flash, 2 KB in all, 0x08008400-0x08008BFF), RAM at 0x20001B00
(+0 tick, +1 raw-line position, +8 line buffer).
"""
import re
import struct
import sys
import os

HERE = os.path.dirname(os.path.abspath(__file__))

ST       = 0x08008400
TBL      = 0x08008680          # data: slot table, line programs, strings, raw chunk list (right after the code)
ST_END   = 0x08008C00
U        = 0x20001B00
U_TICK, U_RAW, U_BUF = 0, 1, 8
BUF_MAX  = 0xF0
USART    = 0x40013800          # STAT +0 (bit 7 = TBE), DATA +4
TIMER0   = 0x40012C00          # CAR +0x2C, CH1CV +0x38 (left), CH2CV +0x3C (right)
GPIOB_OCTL = 0x40010C0C
FAULT    = 0x20000168          # factory fault flags (halfword)
MS       = 0x20000020          # factory SysTick millisecond counter
WAIT     = 40000               # transmitter wait limit per byte (~1 ms at 120 MHz)

# field operations
TEXT, U8, S16, U16, U32, S32, F10, F1000, MSEC, AHT_T, AHT_RH, PWMPCT, BIT, HEX, RAW = range(15)
TEXT = 0x0F; U8, S16, U16, U32, S32, F10, F1000, MSEC, AHT_T, AHT_RH, PWMPCT, BIT, HEX, RAW = range(1, 15)

SENS = (0x2000002C, 0x200000B4)      # factory AHT30 sensor blocks (left, right)
CC = 0x20001C00                      # Convection Cooking 2 state, 0x40 per chamber
AN = 0x20001A20                      # annealing program state, 0x20 per chamber

def fp1():
    f = [(TEXT, '$FP1'), (MSEC, MS), (U16, FAULT)]
    for ch in (0, 1):
        f += [(S16, 0x200001C0 + 2 * ch), (S16, 0x200001CE + 2 * ch), (U8, 0x20000550 + ch),
              (PWMPCT, TIMER0 + 0x38 + 4 * ch), (U8, (0x200000AC, 0x2000012C)[ch]),
              (U32, 0x20000540 + 4 * ch), (U8, AN + 0x20 * ch)]
    return f

FP2_NAMES = ['ms', 'air', 'air factory', 'rh x10', 'aht status', 'heater', 'heater filtered', 'ntc adc',
             'ntc ohms', 'setting C', 'target C', 'regulate to C', 'warm-up', 'trend', 'factory power /800',
             'heater output /800', 'fan', 'running', 'time left s']
def fp2(ch):
    s = SENS[ch]
    return [(TEXT, '$FP2,%d' % ch), (U32, MS), (S16, s + 0x60), (AHT_T, s + 0x1A), (AHT_RH, s + 0x18),
            (U8, s + 0x17), (S16, 0x200001CE + 2 * ch), (S16, 0x200001D2 + 2 * ch), (U16, 0x200001FC + 4 * ch),
            (U32, 0x200001EC + 4 * ch), (U8, 0x20000550 + ch), (U8, 0x200001C6 + ch), (U8, 0x200001C4 + ch),
            (U8, 0x200001AE + ch), (U8, 0x2000017C + ch), (U32, 0x200005BC + 4 * ch),
            (U32, TIMER0 + 0x38 + 4 * ch), (BIT, GPIOB_OCTL, ch), (U8, 0x200004B0 + ch), (U32, 0x20000540 + 4 * ch)]

FP3_NAMES = ['ms', 'cc element C', 'cc air C', 'cc sensor C', 'cc room C', 'cc peak ahead C',
             'cc power x1000', 'cc mode', 'anneal phase', 'anneal target C', 'anneal goal C',
             'anneal soak half-hours', 'anneal step ticks', 'anneal hold s', 'anneal soak s']
def fp3(ch):
    c, a = CC + 0x40 * ch, AN + 0x20 * ch
    return [(TEXT, '$FP3,%d' % ch), (U32, MS), (F10, c + 0), (F10, c + 4), (F10, c + 8), (F10, c + 44),
            (F10, c + 24), (F1000, c + 20), (U8, c + 36), (U8, a + 0), (U8, a + 1), (U8, a + 2), (U8, a + 3),
            (U16, a + 8), (U32, a + 0x10), (U32, a + 0x14)]

FP4_NAMES = ['ms', 'faults', 'selected chamber', 'screen page', 'keys', 'settings', 'port B', 'j26 commands']
def fp4():
    return [(TEXT, '$FP4'), (U32, MS), (U16, FAULT), (U8, 0x200004CC), (U8, 0x20000534), (HEX, 0x20000553, 5),
            (HEX, 0x20000748, 12), (U32, GPIOB_OCTL), (HEX, 0x20001E00, 16)]

DETAIL_NAMES = {'FP2': FP2_NAMES, 'FP3': FP3_NAMES, 'FP4': FP4_NAMES}

RAW_AREAS = [(0x20000010, 0x200001F0),   # factory clock, sensor blocks, faults, trend, readings, targets, NTC
             (0x20000490, 0x20000600),   # factory keys/screen/timers/run state/PID
             (0x20000740, 0x20000760),   # settings record
             (0x20001800, 0x20001840),   # on-screen calibration state
             (0x20001A00, 0x20001A80),   # annealing
             (0x20001C00, 0x20001C80),   # Convection Cooking
             (0x20001E00, 0x20001E20)]   # J26 commands
RAW_CHUNKS = [a for lo, hi in RAW_AREAS for a in range(lo, hi, 32)]

SLOTS = {0: fp1(), 2: fp2(0), 3: fp3(0), 5: fp2(1), 6: fp3(1), 7: [(TEXT, '$FPR'), (RAW, 0)],
         8: fp4(), 9: [(TEXT, '$FPR'), (RAW, 0)]}

def table():
    """Flash data at TBL: 10 slot pointers, then 8-byte ops {op, arg, 0, 0, addr}, strings, raw list."""
    out = bytearray(40)
    strings = bytearray(); progs = bytearray()
    raw_list = TBL  # filled below
    prog_at = {}
    # layout: slots(40) | programs | raw chunk list | strings
    progs_base = TBL + 40
    plist = []
    for slot in sorted(SLOTS):
        plist.append((slot, SLOTS[slot]))
    size_progs = sum(8 * (len(p) + 1) for _, p in plist)
    raw_base = progs_base + size_progs
    str_base = raw_base + 4 * len(RAW_CHUNKS)
    off = 0
    for slot, prog in plist:
        prog_at[slot] = progs_base + off
        for item in prog:
            op = item[0]
            if op == TEXT:
                s = item[1].encode(); addr = str_base + len(strings); strings += s; arg = len(s)
            elif op == RAW:
                addr, arg = raw_base, len(RAW_CHUNKS)
            else:
                addr = item[1]; arg = item[2] if len(item) > 2 else 0
            progs += struct.pack('<BBHI', op, arg, 0, addr)
        progs += bytes(8); off += 8 * (len(prog) + 1)
    for slot, at in prog_at.items(): struct.pack_into('<I', out, 4 * slot, at)
    data = out + progs + b''.join(struct.pack('<I', a) for a in RAW_CHUNKS) + strings
    assert TBL + len(data) <= ST_END, hex(len(data))
    return bytes(data)

def m32(r, v): return f"movw {r}, #{v & 0xffff}\n    movt {r}, #{v >> 16}\n"

def _udiv(m):
    rd, rn, rm = (int(x) for x in m.groups())
    hw1, hw2 = 0xFBB0 | rn, 0xF0F0 | (rd << 8) | rm
    return '.byte ' + ', '.join(f'0x{b:02x}' for b in struct.pack('<HH', hw1, hw2))

def asm(ann_tick):
    return f"""
st_tick:
    push {{r4, r5, r6, r7, r8, lr}}
    bl #0x{ann_tick:08X}
    {m32('r5', U)}    ldrb r0, [r5, #{U_TICK}]
    adds r0, r0, #1
    cmp r0, #10
    blo st_keep
    movs r0, #0
st_keep:
    strb r0, [r5, #{U_TICK}]
    {m32('r1', TBL)}    ldr r6, [r1, r0, lsl #2]
    cmp r6, #0
    beq st_out
    add r4, r5, #{U_BUF}
st_next:
    ldrb r0, [r6]
    cmp r0, #0
    beq st_end
    ldrb r7, [r6, #1]
    ldr r8, [r6, #4]
    adds r6, r6, #8
    cmp r0, #{TEXT}
    bne st_field
st_text:
    cmp r7, #0
    beq st_next
    ldrb r1, [r8], #1
    strb r1, [r4], #1
    subs r7, r7, #1
    b st_text
st_field:
    push {{r0}}
    bl comma
    pop {{r0}}
    cmp r0, #{U8}
    bne f_s16
    ldrb r0, [r8]
    b f_udec
f_s16:
    cmp r0, #{S16}
    bne f_u16
    ldrsh r0, [r8]
    b f_dec
f_u16:
    cmp r0, #{U16}
    bne f_u32
    ldrh r0, [r8]
    b f_udec
f_u32:
    cmp r0, #{U32}
    bne f_s32
    ldr r0, [r8]
    b f_udec
f_s32:
    cmp r0, #{S32}
    bne f_f10
    ldr r0, [r8]
    b f_dec
f_f10:
    cmp r0, #{F10}
    bne f_f1000
    {m32('r1', 0x41200000)}    b f_float
f_f1000:
    cmp r0, #{F1000}
    bne f_ms
    {m32('r1', 0x447A0000)}f_float:
    vldr s0, [r8]
    vmov s1, r1
    vmul.f32 s0, s0, s1
    vcvt.s32.f32 s0, s0
    vmov r0, s0
    b f_dec
f_ms:
    cmp r0, #{MSEC}
    bne f_ahtt
    ldr r0, [r8]
    movw r1, #1000
    udiv r0, r0, r1
    b f_udec
f_ahtt:
    cmp r0, #{AHT_T}
    bne f_ahth
    ldrb r0, [r8]
    and r0, r0, #15
    ldrb r1, [r8, #1]
    ldrb r2, [r8, #2]
    lsls r0, r0, #16
    orr r0, r0, r1, lsl #8
    orrs r0, r0, r2
    movw r1, #2000
    mul r0, r0, r1
    lsrs r0, r0, #20
    subs r0, r0, #500
    b f_dec
f_ahth:
    cmp r0, #{AHT_RH}
    bne f_pwm
    ldrb r0, [r8]
    ldrb r1, [r8, #1]
    ldrb r2, [r8, #2]
    lsls r0, r0, #12
    orr r0, r0, r1, lsl #4
    orr r0, r0, r2, lsr #4
    movw r1, #1000
    mul r0, r0, r1
    lsrs r0, r0, #20
    b f_udec
f_pwm:
    cmp r0, #{PWMPCT}
    bne f_bit
    ldr r2, [r8]
    {m32('r1', TIMER0)}    ldr r3, [r1, #0x2C]
    adds r3, r3, #1
    movs r0, #100
    mul r0, r2, r0
    udiv r0, r0, r3
    cmp r0, #100
    it hi
    movhi r0, #100
    b f_udec
f_bit:
    cmp r0, #{BIT}
    bne f_hex
    ldr r0, [r8]
    lsrs r0, r0, r7
    and r0, r0, #1
    b f_udec
f_hex:
    cmp r0, #{HEX}
    bne f_raw
f_hexl:
    cmp r7, #0
    beq st_next
    ldrb r0, [r8], #1
    bl put_hex
    subs r7, r7, #1
    b f_hexl
f_raw:
    cmp r0, #{RAW}
    bne st_next
    ldrb r0, [r5, #{U_RAW}]
    cmp r0, r7
    it hs
    movhs r0, #0
    adds r1, r0, #1
    strb r1, [r5, #{U_RAW}]
    ldr r8, [r8, r0, lsl #2]
    lsrs r0, r8, #24
    bl put_hex
    lsrs r0, r8, #16
    bl put_hex
    lsrs r0, r8, #8
    bl put_hex
    mov r0, r8
    bl put_hex
    bl comma
    movs r7, #32
    b f_hexl
f_dec:
    bl put_dec
    b st_next
f_udec:
    bl put_udec
    b st_next
st_end:
    movs r0, #13
    strb r0, [r4], #1
    movs r0, #10
    strb r0, [r4], #1
    add r6, r5, #{U_BUF}
    {m32('r7', USART)}st_send:
    cmp r6, r4
    bhs st_out
    {m32('r1', WAIT)}st_wait:
    ldr r0, [r7]
    tst r0, #0x80
    bne st_put
    subs r1, r1, #1
    bne st_wait
    b st_out
st_put:
    ldrb r0, [r6], #1
    str r0, [r7, #4]
    b st_send
st_out:
    pop {{r4, r5, r6, r7, r8, pc}}

comma:
    movs r0, #0x2C
    strb r0, [r4], #1
    bx lr

put_hex:
    and r0, r0, #0xFF
    lsrs r1, r0, #4
    cmp r1, #10
    ite lo
    addlo r1, r1, #0x30
    addhs r1, r1, #0x37
    strb r1, [r4], #1
    and r1, r0, #15
    cmp r1, #10
    ite lo
    addlo r1, r1, #0x30
    addhs r1, r1, #0x37
    strb r1, [r4], #1
    bx lr

put_dec:
    cmp r0, #0
    bge put_udec
    movs r1, #0x2D
    strb r1, [r4], #1
    rsbs r0, r0, #0
put_udec:
    push {{r5, r6, lr}}
    sub sp, sp, #12
    mov r6, sp
    movs r5, #10
pd_loop:
    udiv r1, r0, r5
    mls r2, r1, r5, r0
    adds r2, r2, #0x30
    strb r2, [r6], #1
    movs r0, r1
    cmp r0, #0
    bne pd_loop
pd_out:
    ldrb r2, [r6, #-1]!
    strb r2, [r4], #1
    cmp r6, sp
    bne pd_out
    add sp, sp, #12
    pop {{r5, r6, pc}}
"""

def assemble(ann_tick):
    from keystone import Ks, KS_ARCH_ARM, KS_MODE_THUMB
    import oscal_build as ob
    src = re.sub(r'udiv r(\d+), r(\d+), r(\d+)', _udiv, asm(ann_tick))
    ks = Ks(KS_ARCH_ARM, KS_MODE_THUMB)
    code = bytes(ks.asm(src, ST)[0])
    code = ob.fix_abs_branches(code, ST, src)
    assert ST + len(code) <= TBL, len(code)
    return code

def build():
    """(code, sites): code = the whole 2 KB area image (code, FF up to the table, table), for an
    on-screen calibration (Faux Pi menu + Annealing) image of this kit: sites = {file offset:
    (factory-kit bytes, patched bytes)}: the one BL in the on-screen calibration code that calls
    ann_tick is pointed at st_tick."""
    import anneal_build as an
    import oscal_build as ob
    import mkimg
    _, labels, _ = an.assemble()
    code = assemble(labels['ann_tick'])
    area = code + b'\xff' * (TBL - ST - len(code)) + table()
    img = mkimg.oscal()
    hits = [a for a in range(ob.CODE, ob.DATA, 2)
            if img[a - 0x08000000:a - 0x08000000 + 4] == ob.enc_branch(a, labels['ann_tick'], True)]
    assert len(hits) == 1, [hex(h) for h in hits]
    site = hits[0]
    return area, {site - 0x08000000: (ob.enc_branch(site, labels['ann_tick'], True), ob.enc_branch(site, ST, True))}


def parse(line):
    """Pi side: '$FP1,...' -> dict (temperatures in C)."""
    p = line.strip().split(',')
    assert p[0] == '$FP1' and len(p) == 17, line
    v = [int(x) for x in p[1:]]
    out = {'uptime_s': v[0], 'faults': v[1]}
    for i, side in enumerate(('left', 'right')):
        t, h, s, d, rh, left, ph = v[2 + 7 * i: 9 + 7 * i]
        out[side] = dict(temp=t / 10, heater=h / 10, target=s, power=d, rh=rh, time_left_s=left, anneal_phase=ph)
    return out


def parse_detail(line):
    """Pi side: '$FP2,ch,...' / '$FP3,ch,...' / '$FP4,...' -> (kind, chamber or None, {name: value}).
    Numbers stay as sent (x10 / x1000 / raw steps, see the names); hex fields stay text."""
    p = line.strip().split(',')
    kind = p[0][1:]
    names = DETAIL_NAMES[kind]
    ch = None
    if kind in ('FP2', 'FP3'):
        ch, p = int(p[1]), p[1:]
    vals = p[1:]
    assert len(vals) == len(names), line
    out = {}
    for n, v in zip(names, vals):
        out[n] = v if n in ('keys', 'settings', 'j26 commands') else int(v)
    return kind, ch, out
