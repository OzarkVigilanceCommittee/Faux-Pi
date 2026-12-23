# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Check every branch in the assembled patch lands where the source says (keystone has had branch bugs)."""
import re, struct
import oscal_build as ob
from keystone import Ks, KS_ARCH_ARM, KS_MODE_THUMB
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_MCLASS

def check(asm=None, base=None):
    asm = asm or ob.asm_text()[0]; base = base or ob.CODE
    ks = Ks(KS_ARCH_ARM, KS_MODE_THUMB)
    lines = [l.strip() for l in asm.split('\n')]
    labs = [l[:-1] for l in lines if l.endswith(':')]
    tail = "\n.align 2\n" + "".join(f".word {n}\n" for n in labs)
    full = bytes(ks.asm(asm + tail, base)[0])
    tab = struct.unpack(f'<{len(labs)}I', full[-4 * len(labs):])
    addr = {n: v & ~1 for n, v in zip(labs, tab)}
    code = ob.fix_abs_branches(bytes(ks.asm(asm, base)[0]), base, asm)
    insns = [l for l in lines if l and not l.endswith(':')]
    dis = list(Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS).disasm(code, base))
    assert len(dis) == len(insns), (len(dis), len(insns))
    errs = []
    for src, i in zip(insns, dis):
        m = src.split()[0]
        if not (m.startswith('b') or m.startswith('cb')) or m in ('bic', 'bics', 'bx'): continue
        op = src.split(None, 1)[1].split(',')[-1].strip()
        want = int(op[1:], 16) if op.startswith('#') else addr[op]
        got = int(i.op_str.split('#')[-1], 16)
        if want != got: errs.append((hex(i.address), src, hex(want), hex(got)))
    return errs, addr

if __name__ == '__main__':
    import anneal_build as an
    errs, addr = check()
    print('branch errors, on-screen code:', errs)
    errs, addr = check(an.asm_text(), an.ANN)
    print('branch errors, menu + annealing code:', errs)
