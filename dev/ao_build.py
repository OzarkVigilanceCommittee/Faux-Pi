# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Faux Pi - Always On drying timer as a stand-alone patch (development build).

For the per-chamber build (step 4 option 1). The on-screen calibration build (option 2)
carries the same feature inside oscal_build.py. Same behavior, same hook sites:
  0x08004608  main init           bl 0x08005fd0   -> bl ao_init
  0x08004752  100 ms UI tick      bl 0x08004ad4   -> bl ao_ui
  0x08002218  LCD frame send      b.w 0x08002f6e  -> b.w ao_disp
  0x08005504  drying-time adjust  push.w {r4-r12,lr} -> b.w ta_hook
Code at 0x08007400 (the per-chamber routine sits at 0x08007000), RAM state at 0x20001900
(the firmware's stack starts at 0x20000FB8 and grows down; nothing uses this RAM).
"""
import struct
from keystone import Ks, KS_ARCH_ARM, KS_MODE_THUMB
import oscal_build as ob
from oscal_build import m32, enc_branch, fix_abs_branches

CODE = 0x08007400
AS = 0x20001900                     # +0,+1 Always On flags (left, right), +2 tick
A_AO, A_TICK = 0, 2

HOOKS = {   # address: (original bytes, kind, target label)
    0x08004608: ('01f0e2fc', 'bl',  'ao_init'),
    0x08004752: ('00f0bff9', 'bl',  'ao_ui'),
    0x08002218: ('00f0a9be', 'b.w', 'ao_disp'),
    0x08005504: ('2de9f05f', 'b.w', 'ta_hook'),
}

CAP = f'''    {m32('r0', ob.AO_UNIT)}    ldrb r0, [r0]
    cmp r0, #0
    ite eq
    moveq r0, #{ob.AO_CAP}
    movne r0, #{ob.AO_CAP_F}
'''

ASM_T = f"""
ao_init:
    push {{r4, lr}}
    bl #0x08005FD0
    {m32('r4', AS)}    movs r0, #0
    str r0, [r4]
    pop {{r4, pc}}

ao_ui:
    push {{r4, lr}}
    {m32('r4', AS)}    ldrb r0, [r4, #{A_TICK}]
    adds r0, r0, #1
    strb r0, [r4, #{A_TICK}]
    movs r1, #0
ao_u:
    add r2, r4, #{A_AO}
    ldrb r0, [r2, r1]
    cmp r0, #0
    beq ao_un
    {m32('r3', ob.AO_SET)}    add r3, r3, r1
    add r3, r3, r1, lsl #2
    ldrb r3, [r3]
{CAP}    cmp r3, r0
    bls ao_keep
    movs r0, #0
    strb r0, [r2, r1]
    b ao_un
ao_keep:
    {m32('r3', ob.AO_CNT)}    {m32('r0', ob.AO_MAX)}    str r0, [r3, r1, lsl #2]
ao_un:
    adds r1, r1, #1
    cmp r1, #2
    blt ao_u
    pop {{r4, lr}}
    b.w #0x08004AD4

ao_disp:
    {m32('r12', AS)}    {m32('r1', ob.AO_SEL)}    ldrb r1, [r1]
    cmp r1, #0
    it ne
    movne r1, #1
    add r2, r12, #{A_AO}
    ldrb r2, [r2, r1]
    cmp r2, #0
    beq ad_go
    push {{r4, r5, r6}}
    {m32('r3', ob.AO_SEGA)}    @@GLYPH@@
    ldrb r6, [r12, #{A_TICK}]
    and r6, r6, #8
    movs r1, #0
ad_l:
    ldrb r2, [r3, r1]
    add r4, r5, #8
    ldrb r4, [r4, r1]
    bic r2, r2, r4
    cmp r1, #2
    it eq
    biceq r2, r2, #0x10
    cmp r1, #4
    it eq
    biceq r2, r2, #0x10
    cmp r6, #0
    bne ad_s
    ldrb r4, [r5, r1]
    orrs r2, r4
ad_s:
    add r4, r1, #2
    strb r2, [r0, r4]
    adds r1, r1, #1
    cmp r1, #7
    blt ad_l
    pop {{r4, r5, r6}}
ad_go:
    b.w #0x08002F6E

ta_hook:
    push {{r4, r5, r6, r7, lr}}
    bl #0x08005B94
    mov r5, r0
    {m32('r4', AS)}    {m32('r0', ob.AO_SEL)}    ldrb r6, [r0]
    cmp r6, #0
    it ne
    movne r6, #1
    add r7, r4, #{A_AO}
    ldrb r1, [r7, r6]
    {m32('r2', ob.AO_CNT)}    add r2, r2, r6, lsl #2
    {m32('r3', ob.AO_SET)}    add r3, r3, r6
    add r3, r3, r6, lsl #2
    ldrb r3, [r3]
{CAP}    cmp r3, r0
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
    {m32('r0', ob.AO_MAX)}    str r0, [r2]
    b ta_orig
ta_up2:
    ldr r0, [r2]
    {m32('r1', ob.AO_MAX)}    cmp r0, r1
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
    {m32('r0', ob.AO_MAX)}    str r0, [r2]
    b ta_done
ta_dn2:
    ldr r0, [r2]
    cmp r0, #0
    bne ta_orig
    cmp r3, #0
    bne ta_orig
    movs r0, #1
    strb r0, [r7, r6]
    {m32('r0', ob.AO_MAX)}    str r0, [r2]
    {m32('r0', ob.AO_TBYTE)}    add r0, r0, r6
    add r0, r0, r6, lsl #2
    movs r1, #96
    strb r1, [r0]
ta_done:
    {m32('r0', 0x20000536)}    movs r1, #1
    strb r1, [r0]
    {m32('r0', ob.AO_IDLE)}    movs r1, #0
    str r1, [r0]
    pop {{r4, r5, r6, r7, pc}}
ta_orig:
    pop {{r4, r5, r6, r7, lr}}
    push.w {{r4, r5, r6, r7, r8, r9, r10, r11, r12, lr}}
    b.w #0x08005508
"""
NAMES = ('ao_init', 'ao_ui', 'ao_disp', 'ta_hook')

def _asm(glyph_addr):
    return ASM_T.replace('@@GLYPH@@', m32('r5', glyph_addr).rstrip('\n'))

ASM = _asm(0x08007FF0)          # layout pass (m32 is fixed size)

def _pass(asm):
    ks = Ks(KS_ARCH_ARM, KS_MODE_THUMB)
    tail = "\n.align 2\nlabel_table:\n" + "".join(f".word {n}\n" for n in NAMES)
    full = bytes(ks.asm(asm + tail, CODE)[0])
    tab = struct.unpack(f'<{len(NAMES)}I', full[-4 * len(NAMES):])
    labels = {n: (v & ~1) for n, v in zip(NAMES, tab)}
    code = fix_abs_branches(bytes(ks.asm(asm, CODE)[0]), CODE, asm)
    return code, labels

def assemble():
    global ASM
    code, _ = _pass(ASM)
    glyph = (CODE + len(code) + 3) & ~3
    ASM = _asm(glyph)
    code, labels = _pass(ASM)
    assert (CODE + len(code) + 3) & ~3 == glyph
    code = code + b'\x00' * (glyph - CODE - len(code)) + ob.ao_glyph_bytes() + b'\x00' + ob.AO_MASK + b'\x00'
    labels['ao_glyph'] = glyph
    return code, labels

def build(image):
    img = bytearray(image)
    code, labels = assemble()
    o = CODE - 0x08000000
    assert all(x == 0xFF for x in img[o:o + len(code)]), "cave not blank"
    img[o:o + len(code)] = code
    for addr, (orig, kind, lab) in HOOKS.items():
        a = addr - 0x08000000
        assert img[a:a + 4].hex() == orig, (hex(addr), img[a:a + 4].hex())
        img[a:a + 4] = enc_branch(addr, labels[lab], kind == 'bl')
    return bytes(img)

def check_branches():
    """Every branch in the body lands on the label the source names."""
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_MCLASS
    import verify_asm
    assemble()
    errs, _ = verify_asm.check(ASM, CODE)
    return errs

if __name__ == '__main__':
    code, labels = assemble()
    print(len(code), {k: hex(v) for k, v in labels.items()}, 'branch errors:', check_branches())
