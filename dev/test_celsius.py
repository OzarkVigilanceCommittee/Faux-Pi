# Faux Pi - Copyright (c) 2026 OzarkVigilanceCommittee - MIT license (see LICENSE.txt)
"""Emulation tests for Celsius only (dev): the C/F page is gone and a dryer saved in F
is switched to C by step 4.

python test_celsius.py            Needs DFK_FACTORY (see README.txt).
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
import mkimg, percal, setmax, check_backup as cb
from harness import Board

SCREEN = 0x20000534       # SET page: 0-5, 6 = normal screen; 5 was the C/F page
UNIT = 0x20000748         # 0 = C
SET_L, SET_R = UNIT + 3, UNIT + 8

def with_settings(img, unit, left, right):
    """img with a valid saved-settings record (other bytes as in the factory dump)."""
    img = bytearray(img); o = cb.SETTINGS_REC
    rec = bytearray(mkimg.FAC[o:o + 12]) if mkimg.FAC[o] != 0xFF else bytearray(12)
    rec[0] = unit; rec[3] = left; rec[8] = right
    img[o:o + 16] = bytes(rec) + struct.pack('<I', cb.settings_crc(bytes(rec)))
    return bytes(img)

def builds():
    yield 'per-chamber', bytearray(mkimg.kit_percal())
    yield 'on-screen', bytearray(mkimg.oscal(mkimg.base_from_percal(percal.read_values())))

def t_no_cf_page():
    out = []
    for name, img in builds():
        b = Board(bytes(img)); b.run(4000)
        pages = []
        for i in range(12):
            b.press('set', hold=100, gap=300); pages.append(b.d.u8(SCREEN))
            b.press('up', hold=100, gap=300); b.press('down', hold=100, gap=300)
            assert b.d.u8(UNIT) == 0, f"{name}: unit changed on page {pages[-1]}"
        assert 5 not in pages and set(pages) == {0, 1, 2, 3, 4}, (name, pages)
        out.append(name)
    return "SET cycles pages 0-4 only (no C/F page); UP/DOWN on every page keep C (" + ", ".join(out) + ")"

def t_step4_converts_f():
    fac = with_settings(mkimg.FAC, 1, 167, 212)             # saved in F: 75 C and 100 C
    r = cb.build_mod_from(fac)
    assert r is not None
    mod, factory = r[2], r[1]
    o = cb.SETTINGS_REC
    assert factory[o:o + 16] == fac[o:o + 16], "factory image must keep the saved settings"
    rec = mod[o:o + 16]
    assert rec[0] == 0 and rec[3] == 75 and rec[8] == setmax.BASE_C, rec.hex()
    assert struct.unpack('<I', rec[12:16])[0] == cb.settings_crc(rec[:12])
    assert rec[1:3] + rec[4:8] + rec[9:12] == fac[o + 1:o + 3] + fac[o + 4:o + 8] + fac[o + 9:o + 12]
    b = Board(mod); b.run(4000)
    assert b.d.u8(UNIT) == 0 and b.d.u8(SET_L) == 75 and b.d.u8(SET_R) == 90, (b.d.u8(UNIT), b.d.u8(SET_L), b.d.u8(SET_R))
    again = cb.build_mod_from(mod)
    assert again is not None and again[2] == mod, "step 3/4 on the converted image changes nothing more"
    return "saved in F (167 F / 212 F) -> MY_MOD saved in C (75 / 90 C, CRC good), boots in C; factory copy untouched"

def t_c_untouched():
    fac = with_settings(mkimg.FAC, 0, 65, 100)
    r = cb.build_mod_from(fac); o = cb.SETTINGS_REC
    assert r[2][o:o + 16] == fac[o:o + 16]
    bad = bytearray(with_settings(mkimg.FAC, 1, 167, 167)); bad[o + 12] ^= 1   # damaged CRC
    r = cb.build_mod_from(bytes(bad))
    assert r[2][o:o + 16] == bytes(bad[o:o + 16])
    return "saved in C: settings unchanged; damaged record: left alone"

def t_recognized():
    base = cb.build_mod_from(mkimg.FAC)
    for m in setmax.CHOICES:
        img = bytearray(base[2]); setmax.apply(img, m)
        r = cb.build_mod_from(bytes(img))
        assert r is not None and r[2] == base[2], m
    old = bytearray(base[2]); old[0x4AEA] = 0x06                    # an earlier kit's image (C/F page)
    r = cb.build_mod_from(bytes(old))
    assert r is not None and r[2] == base[2]
    return "step 3 recognizes every level and earlier kits' images (with the C/F page)"

TESTS = [t_recognized, t_step4_converts_f, t_c_untouched, t_no_cf_page]

if __name__ == '__main__':
    want = sys.argv[1:]
    for t in TESTS:
        if want and t.__name__ not in want: continue
        print("PASS ", t.__name__, '->', t())
    print("ALL PASSED")
