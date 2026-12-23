# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Build test images from the factory dump: kit mod, kit mod + per-chamber, and on-screen-cal builds."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import check_backup as cb, percal
import oscal_build as ob
# A factory dump of your own dryer (never shipped): set DFK_FACTORY, or pass it in the environment.
_fac = os.environ.get('DFK_FACTORY')
if not _fac or not os.path.isfile(_fac):
    raise SystemExit("Set DFK_FACTORY to a factory dump, e.g. backups\\<board id>\\MY_FACTORY_BACKUP.bin")
FAC = open(_fac, 'rb').read()

def kit_mod():
    r = cb.build_mod_from(FAC)
    assert r is not None
    return bytes(r[2])

def kit_percal(vals=None):
    img = bytearray(kit_mod()); percal.apply(img, vals or percal.read_values()); return bytes(img)

def base_from_percal(vals):
    """percal values (scale, offset per chamber) -> (C1_L, k_L, C1_R, k_R) for the on-screen build."""
    return (vals['left_offset'], vals['left_scale'], vals['right_offset'], vals['right_scale'])

def oscal(base=ob.IDENTITY):
    img, labels, n = ob.build(kit_mod(), base); return img

def step4(kind='oscal', maxc=100, stops=True):
    """The whole image as step 4 makes it. kind: 'oscal' (every flash) or 'percal' (the plain per-chamber fallback)."""
    import aotimer, j26cmd, safetystops, setmax, steadyheat, uartstat
    if kind == 'oscal':
        img = bytearray(oscal(base_from_percal(percal.read_values()))); uartstat.apply(img); j26cmd.apply(img)
    else:
        img = bytearray(kit_percal()); aotimer.apply(img)
    steadyheat.apply(img)
    if stops: safetystops.apply(img)
    if maxc != 90: setmax.apply(img, maxc)
    return img

if __name__ == '__main__':
    k = kit_mod(); p = kit_percal(); o = oscal(base_from_percal(percal.read_values()))
    print(len(k), len(p), len(o), sum(a != b for a, b in zip(k, o)), 'bytes differ kit->oscal')
